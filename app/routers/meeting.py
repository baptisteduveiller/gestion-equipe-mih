from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import HIDDEN_TABS
from app.database import get_db
from app.templating import templates
from app.models.activity_log import ActivityLogEntry
from app.models.chat import ChatMessage
from app.models.meeting import MeetingNote, MeetingPeriod
from app.models.project import Project
from app.models.task import AvailabilityStatus, Task
from app.models.user import User
from app.services.auth import require_user
from app.services.current_project import get_current_project

router = APIRouter()

UPCOMING_HORIZON_DAYS = 14


class NoteCreate(BaseModel):
    section: str  # "agenda" | "report"
    content: str


class NoteUpdate(BaseModel):
    content: str


def _serialize_notes(period: MeetingPeriod, section: str) -> list[dict]:
    return [
        {"id": n.id, "content": n.content, "created_at": n.created_at.isoformat()}
        for n in period.notes if n.section == section
    ]


def _get_or_create_current_period(db: Session, project: Project) -> MeetingPeriod:
    current = (
        db.query(MeetingPeriod)
        .filter(MeetingPeriod.project_id == project.id, MeetingPeriod.ended_at.is_(None))
        .order_by(MeetingPeriod.started_at.desc())
        .first()
    )
    if current:
        return current
    current = MeetingPeriod(project_id=project.id, started_at=datetime.now(timezone.utc))
    db.add(current)
    db.commit()
    db.refresh(current)
    return current


def _last_closed_period_end(db: Session, project: Project) -> datetime | None:
    last_closed = (
        db.query(MeetingPeriod)
        .filter(MeetingPeriod.project_id == project.id, MeetingPeriod.ended_at.isnot(None))
        .order_by(MeetingPeriod.ended_at.desc())
        .first()
    )
    return last_closed.ended_at if last_closed else None


@router.get("/reunion", response_class=HTMLResponse)
def meeting_page(
    request: Request,
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    if "reunion" in HIDDEN_TABS:
        return RedirectResponse(url="/app", status_code=303)
    return templates.TemplateResponse(
        "workspace/reunion.html",
        {"request": request, "user": user, "current_project": project, "active_tab": "reunion"},
    )


@router.get("/api/meeting/agenda")
def get_agenda(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    today = date.today()
    horizon = today + timedelta(days=UPCOMING_HORIZON_DAYS)
    period = _get_or_create_current_period(db, project)

    late_tasks = []
    upcoming_tasks = []
    unassigned_tasks = []
    to_confirm = []

    for t in project.tasks:
        if t.end_date and t.end_date < today and t.status.value != "done":
            late_tasks.append({"id": t.id, "name": t.name, "end_date": t.end_date.isoformat()})
        if t.start_date and today <= t.start_date <= horizon and t.status.value == "todo":
            upcoming_tasks.append({"id": t.id, "name": t.name, "start_date": t.start_date.isoformat()})
        if not t.responsibles and not t.is_milestone:
            unassigned_tasks.append({"id": t.id, "name": t.name})
        for a in t.assignments:
            if a.availability_status == AvailabilityStatus.to_confirm:
                name = a.user.name if a.user else a.volunteer.name
                to_confirm.append({"task_id": t.id, "task_name": t.name, "person": name})

    from app.routers.finance import finance_summary
    budget_alerts = finance_summary(db=db, user=user, project=project)["alerts"]

    return {
        "period_started_at": period.started_at.isoformat(),
        "notes": _serialize_notes(period, "agenda"),
        "late_tasks": late_tasks,
        "upcoming_tasks": upcoming_tasks,
        "unassigned_tasks": unassigned_tasks,
        "to_confirm": to_confirm,
        "budget_alerts": budget_alerts,
    }


@router.get("/api/meeting/report")
def get_report(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    """Compte-rendu basé sur le journal d'activité (voir /journal) : toutes
    les entrées depuis la dernière réunion, disponibles en vue
    chronologique brute ou regroupée (par organisateur), au choix du
    frontend. Aucune IA/reformulation : un simple regroupement structuré."""
    period = _get_or_create_current_period(db, project)
    since = _last_closed_period_end(db, project) or period.started_at
    since_naive = since.replace(tzinfo=None) if since.tzinfo else since

    entries = (
        db.query(ActivityLogEntry)
        .filter(ActivityLogEntry.project_id == project.id, ActivityLogEntry.created_at >= since_naive)
        .order_by(ActivityLogEntry.created_at.asc())
        .all()
    )
    messages_count = (
        db.query(ChatMessage)
        .filter(ChatMessage.project_id == project.id, ChatMessage.created_at >= since_naive)
        .count()
    )

    return {
        "since": since.isoformat(),
        "notes": _serialize_notes(period, "report"),
        "entries": [
            {
                "id": e.id,
                "created_at": e.created_at.isoformat(),
                "user_name": e.user.name if e.user else "Système",
                "action": e.action,
                "description": e.description,
                "link_type": e.link_type,
                "link_id": e.link_id,
            }
            for e in entries
        ],
        "messages_count": messages_count,
    }


@router.post("/api/meeting/notes")
def add_note(payload: NoteCreate, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    if payload.section not in ("agenda", "report"):
        raise HTTPException(400, "section invalide")
    period = _get_or_create_current_period(db, project)
    note = MeetingNote(meeting_period_id=period.id, section=payload.section, content=payload.content)
    db.add(note)
    db.commit()
    db.refresh(note)
    return {"id": note.id, "content": note.content, "created_at": note.created_at.isoformat()}


@router.patch("/api/meeting/notes/{note_id}")
def update_note(note_id: int, payload: NoteUpdate, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    note = db.get(MeetingNote, note_id)
    if not note or note.period.project_id != project.id:
        raise HTTPException(404)
    note.content = payload.content
    db.commit()
    return {"ok": True}


@router.delete("/api/meeting/notes/{note_id}")
def delete_note(note_id: int, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    note = db.get(MeetingNote, note_id)
    if not note or note.period.project_id != project.id:
        raise HTTPException(404)
    db.delete(note)
    db.commit()
    return {"ok": True}


@router.post("/api/meeting/close")
def close_meeting(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    period = _get_or_create_current_period(db, project)
    period.ended_at = datetime.now(timezone.utc)
    db.commit()
    new_period = MeetingPeriod(project_id=project.id, started_at=datetime.now(timezone.utc))
    db.add(new_period)
    db.commit()
    return {"ok": True}


@router.get("/reunion/export.pdf")
def export_meeting_pdf(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    if "reunion" in HIDDEN_TABS:
        return RedirectResponse(url="/app", status_code=303)
    import io
    from fastapi.responses import StreamingResponse
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

    agenda = get_agenda(db=db, user=user, project=project)
    report = get_report(db=db, user=user, project=project)

    styles = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4)
    export_label = datetime.now().strftime("Exporté le %d/%m/%Y à %Hh%M")
    elements = [
        Paragraph(f"Réunion — {project.name}", styles["Title"]),
        Paragraph(export_label, styles["Normal"]),
        Spacer(1, 0.4 * cm),
    ]

    def bullet_list(items):
        if not items:
            return Paragraph("<i>Rien à signaler.</i>", styles["Normal"])
        return ListFlowable([ListItem(Paragraph(str(i), styles["Normal"])) for i in items], bulletType="bullet")

    elements.append(Paragraph("Ordre du jour", styles["Heading1"]))
    elements.append(Paragraph("Tâches en retard", styles["Heading3"]))
    elements.append(bullet_list([t["name"] for t in agenda["late_tasks"]]))
    elements.append(Paragraph("Tâches à venir (14 jours)", styles["Heading3"]))
    elements.append(bullet_list([t["name"] for t in agenda["upcoming_tasks"]]))
    elements.append(Paragraph("Tâches sans responsable", styles["Heading3"]))
    elements.append(bullet_list([t["name"] for t in agenda["unassigned_tasks"]]))
    elements.append(Paragraph("Disponibilités à confirmer", styles["Heading3"]))
    elements.append(bullet_list([f"{t['person']} — {t['task_name']}" for t in agenda["to_confirm"]]))
    elements.append(Paragraph("Alertes budgétaires", styles["Heading3"]))
    elements.append(bullet_list([f"{a['category']} : écart de {a['deviation_percent']}%" for a in agenda["budget_alerts"]]))
    if agenda["notes"]:
        elements.append(Paragraph("Notes personnelles", styles["Heading3"]))
        elements.append(bullet_list([n["content"] for n in agenda["notes"]]))

    elements.append(Spacer(1, 0.6 * cm))
    elements.append(Paragraph("Compte-rendu", styles["Heading1"]))
    elements.append(Paragraph(f"Depuis le {report['since'][:16].replace('T', ' ')}", styles["Normal"]))
    elements.append(bullet_list([e["description"] for e in report["entries"]]))
    elements.append(Paragraph(f"{report['messages_count']} message(s) dans le chat", styles["Normal"]))
    if report["notes"]:
        elements.append(Paragraph("Notes personnelles", styles["Heading3"]))
        elements.append(bullet_list([n["content"] for n in report["notes"]]))

    doc.build(elements)
    buf.seek(0)
    filename = f"reunion_{project.name.replace(' ', '_')}.pdf"
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})
