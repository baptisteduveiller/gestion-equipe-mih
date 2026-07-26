from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import BASE_DIR
from app.database import get_db
from app.models.chat import ChatMessage
from app.models.meeting import MeetingPeriod
from app.models.project import Project
from app.models.task import AvailabilityStatus, Task
from app.models.user import User
from app.services.auth import require_user
from app.services.current_project import get_current_project

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))

UPCOMING_HORIZON_DAYS = 14


class NotesUpdate(BaseModel):
    agenda_notes: str | None = None
    report_notes: str | None = None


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
        "agenda_notes": period.agenda_notes or "",
        "late_tasks": late_tasks,
        "upcoming_tasks": upcoming_tasks,
        "unassigned_tasks": unassigned_tasks,
        "to_confirm": to_confirm,
        "budget_alerts": budget_alerts,
    }


@router.get("/api/meeting/report")
def get_report(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    period = _get_or_create_current_period(db, project)
    since = _last_closed_period_end(db, project) or period.started_at

    since_naive = since.replace(tzinfo=None) if since.tzinfo else since
    created_tasks = [t for t in project.tasks if t.created_at >= since_naive]
    modified_tasks = [
        t for t in project.tasks
        if t.updated_at >= since_naive and t not in created_tasks
    ]
    messages_count = (
        db.query(ChatMessage)
        .filter(ChatMessage.project_id == project.id, ChatMessage.created_at >= since_naive)
        .count()
    )
    done_since = [
        t for t in project.tasks
        if t.status.value == "done" and t.updated_at >= since_naive
    ]

    return {
        "since": since.isoformat(),
        "report_notes": period.report_notes or "",
        "created_tasks": [{"id": t.id, "name": t.name} for t in created_tasks],
        "modified_tasks": [{"id": t.id, "name": t.name} for t in modified_tasks],
        "done_tasks": [{"id": t.id, "name": t.name} for t in done_since],
        "messages_count": messages_count,
    }


@router.post("/api/meeting/notes")
def update_notes(payload: NotesUpdate, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    period = _get_or_create_current_period(db, project)
    if payload.agenda_notes is not None:
        period.agenda_notes = payload.agenda_notes
    if payload.report_notes is not None:
        period.report_notes = payload.report_notes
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
