"""Profil du bénévole (smartphone) : coordonnées, indisponibilités, mot de passe,
et page publique de confidentialité.

Un bénévole ne modifie que SA fiche. L'adresse e-mail ne se change pas ici (elle
sert à se connecter) : il faut passer par un organisateur.
"""

from datetime import date

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.config import PRIVACY_CONTACT_EMAIL
from app.database import get_db
from app.models.user import User
from app.models.volunteer import Volunteer, VolunteerUnavailability
from app.routers.auth import MIN_PASSWORD_LENGTH
from app.routers.volunteer_space import fmt_date
from app.services.auth import hash_password, require_volunteer, verify_password
from app.templating import templates

router = APIRouter()

MAX_UNAVAILABILITIES = 30

# Messages possibles : on ne reflète jamais un texte venant de l'URL.
MESSAGES = {
    "saved": ("ok", "C'est enregistré."),
    "indispo_added": ("ok", "Indisponibilité ajoutée."),
    "indispo_removed": ("ok", "Indisponibilité retirée."),
    "pwd_ok": ("ok", "Ton mot de passe a été changé."),
    "noname": ("error", "Ton nom ne peut pas être vide."),
    "baddate": ("error", "Dates invalides : la fin doit être le même jour ou après le début."),
    "toomany": ("error", "Tu as déjà beaucoup d'indisponibilités. Contacte un organisateur."),
    "pwd_wrong": ("error", "Ton mot de passe actuel est incorrect."),
    "pwd_mismatch": ("error", "Les deux nouveaux mots de passe ne sont pas identiques."),
    "pwd_short": ("error", f"Le nouveau mot de passe doit faire au moins {MIN_PASSWORD_LENGTH} caractères."),
}


def _my_volunteer(db: Session, user: User) -> Volunteer:
    v = db.get(Volunteer, user.volunteer_id)
    if not v:
        # Compte orphelin : on traite comme non connecté (cas déjà géré par require_volunteer).
        from app.services.auth import NotAuthenticated
        raise NotAuthenticated()
    return v


def _back(code: str) -> RedirectResponse:
    return RedirectResponse(url=f"/v/profil?m={code}#msg", status_code=303)


@router.get("/v/profil", response_class=HTMLResponse)
def profile_page(request: Request, m: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_volunteer)):
    v = _my_volunteer(db, user)
    today = date.today()
    indispos = sorted(v.unavailabilities, key=lambda u: u.start_date)
    rows = [
        {"id": u.id, "start": fmt_date(u.start_date, short=True), "end": fmt_date(u.end_date, short=True),
         "same_day": u.start_date == u.end_date, "reason": u.reason, "past": u.end_date < today}
        for u in indispos
    ]
    kind, text = MESSAGES.get(m or "", (None, None))
    first_name = (user.name or "").split(" ")[0] if user.name else ""
    return templates.TemplateResponse("volunteer/profile.html", {
        "request": request, "user": user, "first_name": first_name, "volunteer": v,
        "indispos": rows, "msg_kind": kind, "msg_text": text, "active": "profile",
    })


@router.post("/v/profil")
def profile_save(name: str = Form(""), phone: str = Form(""), db: Session = Depends(get_db), user: User = Depends(require_volunteer)):
    v = _my_volunteer(db, user)
    name = name.strip()[:150]
    if not name:
        return _back("noname")
    v.name = name
    v.phone = phone.strip()[:50] or None
    user.name = v.name
    user.phone = v.phone
    db.commit()
    return _back("saved")


@router.post("/v/profil/indisponibilites")
def add_unavailability(start_date: str = Form(""), end_date: str = Form(""), reason: str = Form(""),
                       db: Session = Depends(get_db), user: User = Depends(require_volunteer)):
    v = _my_volunteer(db, user)
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date or start_date)
    except ValueError:
        return _back("baddate")
    if end < start:
        return _back("baddate")
    if len(v.unavailabilities) >= MAX_UNAVAILABILITIES:
        return _back("toomany")
    db.add(VolunteerUnavailability(volunteer_id=v.id, start_date=start, end_date=end, reason=reason.strip()[:255] or None))
    db.commit()
    return _back("indispo_added")


@router.post("/v/profil/indisponibilites/{unavailability_id}/supprimer")
def remove_unavailability(unavailability_id: int, db: Session = Depends(get_db), user: User = Depends(require_volunteer)):
    v = _my_volunteer(db, user)
    u = db.get(VolunteerUnavailability, unavailability_id)
    if u and u.volunteer_id == v.id:  # uniquement les siennes
        db.delete(u)
        db.commit()
    return _back("indispo_removed")


@router.post("/v/profil/mot-de-passe")
def change_password(current_password: str = Form(""), new_password: str = Form(""), confirm_password: str = Form(""),
                    db: Session = Depends(get_db), user: User = Depends(require_volunteer)):
    if not verify_password(current_password, user.password_hash):
        return _back("pwd_wrong")
    if new_password != confirm_password:
        return _back("pwd_mismatch")
    if len(new_password) < MIN_PASSWORD_LENGTH:
        return _back("pwd_short")
    user.password_hash = hash_password(new_password)
    db.commit()
    return _back("pwd_ok")


@router.get("/confidentialite", response_class=HTMLResponse)
def privacy_page(request: Request):
    """Page publique (aussi utilisable comme lien depuis le formulaire du site)."""
    return templates.TemplateResponse("privacy.html", {"request": request, "contact_email": PRIVACY_CONTACT_EMAIL})
