"""Candidatures de bénévoles : réception depuis le formulaire public du site
et traitement (accepter / refuser) par les organisateurs."""

import json
import logging
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from urllib.parse import parse_qs

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.models.volunteer import Volunteer, VolunteerApplication
from app.services.auth import require_user
from app.services.mailer import (
    MailError, mail_enabled, send_application_accepted, send_application_ack, send_application_alert,
)

router = APIRouter()
log = logging.getLogger("applications")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_hits: dict[str, list[float]] = defaultdict(list)  # anti-abus en mémoire (un seul worker)
MAX_PER_IP_PER_HOUR = 5
MAX_PER_EMAIL_PER_DAY = 3


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "?"


def _rate_limited(key: str, limit: int, window: float) -> bool:
    now = time.time()
    _hits[key] = [t for t in _hits[key] if now - t < window]
    if len(_hits[key]) >= limit:
        return True
    _hits[key].append(now)
    return False


def _clean(value, max_len: int) -> str:
    return str(value or "").strip()[:max_len]


async def _read_payload(request: Request) -> dict:
    raw = await request.body()
    if len(raw) > 20_000:
        raise HTTPException(413, "Demande trop volumineuse.")
    ctype = request.headers.get("content-type", "")
    try:
        if "application/json" in ctype:
            data = json.loads(raw or b"{}")
            return data if isinstance(data, dict) else {}
        return {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace")).items()}
    except ValueError:
        raise HTTPException(400, "Format invalide.")


def _notify(applicant_name: str, applicant_email: str, organizer_emails: list[str]) -> None:
    """Accusé de réception au candidat + alerte aux organisateurs (si l'envoi
    de mails est activé ; sinon rien, sans erreur)."""
    if not mail_enabled():
        return
    try:
        send_application_ack(applicant_email, applicant_name)
    except MailError:
        log.warning("Accusé de réception non envoyé")
    for addr in organizer_emails:
        try:
            send_application_alert(addr, applicant_name)
        except MailError:
            log.warning("Alerte organisateur non envoyée")


def _notify_accepted(name: str, email: str) -> None:
    """Mail de bienvenue au candidat accepté (un échec ne bloque jamais l'acceptation)."""
    try:
        send_application_accepted(email, name)
    except MailError:
        log.warning("Mail d'acceptation non envoyé")


@router.post("/api/public/volunteer-applications")
async def receive_application(request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Point d'entrée public du formulaire « Devenir bénévole » du site.
    Champs : name (ou first_name + last_name), email, phone, availability,
    wishes, consent (obligatoire), website (piège anti-robots : doit rester vide)."""
    data = await _read_payload(request)
    ok = JSONResponse({"ok": True})

    if _clean(data.get("website"), 200):  # champ piège rempli : robot
        return ok
    if _rate_limited("ip:" + _client_ip(request), MAX_PER_IP_PER_HOUR, 3600):
        return JSONResponse({"ok": False, "error": "Trop de demandes, réessaie plus tard."}, status_code=429)

    name = _clean(data.get("name"), 200) or " ".join(
        p for p in (_clean(data.get("first_name"), 100), _clean(data.get("last_name"), 100)) if p
    )
    email = _clean(data.get("email"), 255).lower()
    consent = str(data.get("consent", "")).lower() in ("true", "1", "on", "yes", "oui")
    if not name or not EMAIL_RE.match(email):
        return JSONResponse({"ok": False, "error": "Nom et adresse e-mail valides requis."}, status_code=400)
    if not consent:
        return JSONResponse({"ok": False, "error": "Le consentement est obligatoire."}, status_code=400)
    if _rate_limited("mail:" + email, MAX_PER_EMAIL_PER_DAY, 86400):
        return ok

    # Doublon encore en attente : on répond OK sans créer de seconde candidature.
    exists = db.query(VolunteerApplication).filter(
        func.lower(VolunteerApplication.email) == email, VolunteerApplication.status == "new"
    ).first()
    if exists:
        return ok

    application = VolunteerApplication(
        name=name, email=email,
        phone=_clean(data.get("phone"), 50) or None,
        availability=_clean(data.get("availability"), 2000) or None,
        wishes=_clean(data.get("wishes"), 2000) or None,
        consent_at=_utcnow(),
    )
    db.add(application)
    db.commit()

    organizers = db.query(User).filter(User.role == "organizer").all()
    organizer_emails = [u.email for u in organizers if not u.email.endswith("@example.com")]
    background.add_task(_notify, name, email, organizer_emails)
    return ok


def _serialize(a: VolunteerApplication) -> dict:
    return {
        "id": a.id, "name": a.name, "email": a.email, "phone": a.phone,
        "availability": a.availability, "wishes": a.wishes, "status": a.status,
        "consent_at": a.consent_at.isoformat() if a.consent_at else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "volunteer_id": a.volunteer_id,
    }


@router.get("/api/volunteer-applications")
def list_applications(db: Session = Depends(get_db), user: User = Depends(require_user)):
    rows = db.query(VolunteerApplication).order_by(VolunteerApplication.created_at.desc()).all()
    return [_serialize(a) for a in rows]


@router.post("/api/volunteer-applications/{application_id}/accept")
def accept_application(
    application_id: int, background: BackgroundTasks,
    db: Session = Depends(get_db), user: User = Depends(require_user),
):
    a = db.get(VolunteerApplication, application_id)
    if not a or a.status != "new":
        raise HTTPException(404, "Candidature introuvable ou déjà traitée.")
    volunteer = db.query(Volunteer).filter(func.lower(Volunteer.email) == a.email.lower()).first()
    if not volunteer:
        notes = f"Disponibilités indiquées : {a.availability}" if a.availability else None
        volunteer = Volunteer(name=a.name, phone=a.phone, email=a.email, skills=a.wishes, notes=notes)
        db.add(volunteer)
        db.flush()
    a.status = "accepted"
    a.processed_at = _utcnow()
    a.volunteer_id = volunteer.id
    db.commit()
    if mail_enabled():
        background.add_task(_notify_accepted, a.name, a.email)
    return _serialize(a)


@router.post("/api/volunteer-applications/{application_id}/refuse")
def refuse_application(application_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    a = db.get(VolunteerApplication, application_id)
    if not a or a.status != "new":
        raise HTTPException(404, "Candidature introuvable ou déjà traitée.")
    a.status = "refused"
    a.processed_at = _utcnow()
    db.commit()
    return _serialize(a)


@router.delete("/api/volunteer-applications/{application_id}")
def delete_application(application_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    a = db.get(VolunteerApplication, application_id)
    if a and a.status != "new":
        db.delete(a)
        db.commit()
    return {"ok": True}
