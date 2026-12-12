"""Signalements libres des bénévoles (photo + description) et leur traitement
par les organisateurs. Les photos sont stockées dans data/uploads/reports/ et
servies uniquement à travers une route protégée (organisateurs + auteur)."""

import logging
import secrets
import time
from collections import defaultdict
from datetime import date, datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models.project import Project
from app.models.report import Report
from app.models.task import TaskAssignment
from app.models.user import User
from app.routers.volunteer_space import _page
from app.services.auth import require_member, require_user, require_volunteer
from app.services.current_project import get_current_project
from app.services.mailer import MailError, mail_enabled, send_report_alert
from app.services.push import send_push_many, send_push_to_user
from app.services.report_files import UPLOAD_DIR, delete_report_files
from app.templating import templates

router = APIRouter()
log = logging.getLogger("reports")

MAX_PHOTO_BYTES = 8 * 1024 * 1024
MAX_DESCRIPTION = 2000
MAX_REPORTS_PER_HOUR = 10
_hits: dict[int, list[float]] = defaultdict(list)


def _detect_image(data: bytes) -> tuple[str, str] | None:
    """(extension, type MIME) d'après les premiers octets, jamais d'après le nom."""
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp", "image/webp"
    return None


def _report_project_id(db: Session, user: User) -> int | None:
    """Édition du festival concernée : celle de la prochaine tâche du bénévole
    (ou de sa dernière tâche), sinon le projet le plus récent."""
    tasks = [a.task for a in db.query(TaskAssignment).filter(TaskAssignment.volunteer_id == user.volunteer_id).all()]
    today = date.today()
    def end(t): return t.end_date or t.start_date or date.min
    upcoming = [t for t in tasks if end(t) >= today]
    if upcoming:
        return min(upcoming, key=lambda t: t.start_date or date.max).project_id
    if tasks:
        return max(tasks, key=end).project_id
    latest = db.query(Project).order_by(Project.created_at.desc()).first()
    return latest.id if latest else None


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _notify_organizers(report_id: int) -> None:
    """Push + e-mail (si activé) à tous les organisateurs."""
    db = SessionLocal()
    try:
        report = db.get(Report, report_id)
        if not report:
            return
        author = report.author.name
        organizers = db.query(User).filter(User.role == "organizer").all()
        body = (report.description or "Photo reçue")[:100]
        for o in organizers:
            try:
                send_push_to_user(db, o.id, title=f"Signalement de {author}", body=body, url="/m/signalements")
            except Exception:
                log.warning("Push non envoyé")
        if mail_enabled():
            for o in organizers:
                if o.email.endswith("@example.com"):
                    continue
                try:
                    send_report_alert(o.email, author, report.description, bool(report.photo_file))
                except MailError:
                    log.warning("Alerte e-mail non envoyée")
    finally:
        db.close()


# ---------------------------------------------------------------- bénévole

STATUS_LABELS = {"new": "Reçu", "seen": "Vu", "done": "Traité"}
# Messages d'erreur fixes (jamais de texte venant de l'adresse elle-même).
ERRORS = {
    "toomany": "Trop de signalements en peu de temps. Réessaie dans un moment.",
    "toobig": "La photo est trop lourde (8 Mo maximum).",
    "format": "Format de photo non pris en charge (JPEG, PNG ou WebP).",
    "empty": "Ajoute une photo ou une description.",
}


@router.get("/v/signaler", response_class=HTMLResponse)
def report_page(request: Request, sent: int = 0, error: str | None = None,
                db: Session = Depends(get_db), user: User = Depends(require_volunteer)):
    mine = db.query(Report).filter(Report.user_id == user.id).order_by(Report.created_at.desc()).limit(10).all()
    return _page(request, "volunteer/report.html", user, sent=bool(sent), error=ERRORS.get(error or ""), mine=mine,
                 labels=STATUS_LABELS, active="report")


@router.post("/v/signaler")
async def report_submit(
    request: Request,
    background: BackgroundTasks,
    description: str = Form(""),
    photo: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_volunteer),
):
    now = time.time()
    _hits[user.id] = [t for t in _hits[user.id] if now - t < 3600]
    if len(_hits[user.id]) >= MAX_REPORTS_PER_HOUR:
        return RedirectResponse("/v/signaler?error=toomany", status_code=303)

    description = (description or "").strip()[:MAX_DESCRIPTION]
    photo_name = None
    if photo is not None and photo.filename:
        data = await photo.read(MAX_PHOTO_BYTES + 1)
        if len(data) > MAX_PHOTO_BYTES:
            return RedirectResponse("/v/signaler?error=toobig", status_code=303)
        if data:
            kind = _detect_image(data)
            if not kind:
                return RedirectResponse("/v/signaler?error=format", status_code=303)
            photo_name = secrets.token_hex(16) + kind[0]
            (UPLOAD_DIR / photo_name).write_bytes(data)
    if not description and not photo_name:
        return RedirectResponse("/v/signaler?error=empty", status_code=303)

    _hits[user.id].append(now)
    report = Report(user_id=user.id, project_id=_report_project_id(db, user), description=description or None, photo_file=photo_name)
    db.add(report)
    db.commit()
    background.add_task(_notify_organizers, report.id)
    return RedirectResponse("/v/signaler?sent=1", status_code=303)


# ------------------------------------------------------------ organisateurs

@router.get("/signalements", response_class=HTMLResponse)
def reports_page(request: Request, user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    return templates.TemplateResponse(
        "workspace/signalements.html",
        {"request": request, "user": user, "current_project": project, "active_tab": "signalements"},
    )


def _serialize(r: Report) -> dict:
    return {
        "id": r.id, "author": r.author.name, "phone": r.author.phone, "description": r.description,
        "has_photo": bool(r.photo_file), "status": r.status,
        "reply": r.reply, "replied_by": r.replier.name if r.replier else None,
        "replied_at": r.replied_at.isoformat() if r.replied_at else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@router.get("/api/reports")
def list_reports(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    rows = db.query(Report).filter(Report.project_id == project.id).order_by(Report.created_at.desc()).all()
    return [_serialize(r) for r in rows]


@router.get("/api/reports/count")
def count_reports(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    return {"new": db.query(Report).filter(Report.project_id == project.id, Report.status == "new").count()}


class StatusPayload(BaseModel):
    status: str


@router.post("/api/reports/{report_id}/status")
def set_status(report_id: int, payload: StatusPayload, db: Session = Depends(get_db), user: User = Depends(require_user)):
    if payload.status not in ("new", "seen", "done"):
        raise HTTPException(400, "Statut invalide")
    r = db.get(Report, report_id)
    if not r:
        raise HTTPException(404)
    r.status = payload.status
    r.handled_by = user.id if payload.status != "new" else None
    r.handled_at = _utcnow() if payload.status != "new" else None
    db.commit()
    return _serialize(r)


class ReplyPayload(BaseModel):
    message: str


@router.post("/api/reports/{report_id}/reply")
def reply_to_report(report_id: int, payload: ReplyPayload, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(require_user)):
    """Réponse personnalisée à un bénévole : visible dans « Mes signalements » et envoyée en notification."""
    message = (payload.message or "").strip()[:MAX_DESCRIPTION]
    if not message:
        raise HTTPException(400, "Écris d'abord ta réponse.")
    r = db.get(Report, report_id)
    if not r:
        raise HTTPException(404)
    r.reply = message
    r.replied_by = user.id
    r.replied_at = _utcnow()
    if r.status == "new":
        r.status = "seen"
        r.handled_by = user.id
        r.handled_at = r.replied_at
    db.commit()
    first = (user.name or "L'organisation").split(" ")[0]
    background.add_task(send_push_many, [(r.user_id, f"{first} t'a répondu", message[:120], "/v/signaler")])
    return _serialize(r)


@router.delete("/api/reports/{report_id}")
def delete_report(report_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    r = db.get(Report, report_id)
    if r:
        delete_report_files([r])
        db.delete(r)
        db.commit()
    return {"ok": True}


@router.get("/reports/photo/{report_id}")
def report_photo(report_id: int, db: Session = Depends(get_db), user: User = Depends(require_member)):
    r = db.get(Report, report_id)
    if not r or not r.photo_file or (user.role == "volunteer" and r.user_id != user.id):
        raise HTTPException(404)
    path = UPLOAD_DIR / r.photo_file
    if not path.is_file():
        raise HTTPException(404)
    media = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}.get(path.suffix, "application/octet-stream")
    return FileResponse(
        str(path), media_type=media,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"},
    )
