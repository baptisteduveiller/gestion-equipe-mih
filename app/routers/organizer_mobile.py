"""Accueil mobile des organisateurs (/m) : un tableau de bord doux et simple.

Ton volontairement chaleureux (décision de Baptiste) : pas de « retard », pas
d'alerte rouge, on met en avant ce qu'il y a de nouveau et de positif.
"""

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.chat import ChatMessage, Mention
from app.models.project import Project
from app.models.report import Report
from app.models.task import Task
from app.models.user import User
from app.models.volunteer import VolunteerApplication
from app.services.auth import require_user
from app.services.current_project import get_current_project
from app.templating import templates

router = APIRouter()


def _last_sunday(year: int, month: int) -> date:
    d = date(year, month + 1, 1) - timedelta(days=1) if month < 12 else date(year, 12, 31)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def _brussels_hour() -> int:
    """Heure à Bruxelles sans base de fuseaux horaires (UTC+1, UTC+2 du dernier
    dimanche de mars au dernier dimanche d'octobre)."""
    now = datetime.now(timezone.utc)
    summer_start = datetime.combine(_last_sunday(now.year, 3), datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=1)
    summer_end = datetime.combine(_last_sunday(now.year, 10), datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=1)
    offset = 2 if summer_start <= now < summer_end else 1
    return (now + timedelta(hours=offset)).hour


def _greeting() -> str:
    hour = _brussels_hour()
    if hour < 5 or hour >= 19:
        return "Bonsoir"
    if hour < 12:
        return "Bonjour"
    return "Bon après-midi"


def _countdown(jour_j: date) -> str:
    days = (jour_j - date.today()).days
    if days > 1:
        return f"Plus que {days} jours avant le festival"
    if days == 1:
        return "Le festival, c'est demain !"
    if days == 0:
        return "C'est le grand jour !"
    return "Merci pour cette belle édition !"


@router.get("/m", response_class=HTMLResponse)
def organizer_home(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user),
                   project: Project = Depends(get_current_project)):
    new_reports = db.query(Report).filter(Report.project_id == project.id, Report.status == "new").count()
    new_applications = db.query(VolunteerApplication).filter(VolunteerApplication.status == "new").count()
    new_mentions = (
        db.query(Mention).join(ChatMessage)
        .filter(Mention.mentioned_user_id == user.id, Mention.is_read == False, ChatMessage.project_id == project.id)  # noqa: E712
        .count()
    )
    first_name = (user.name or "").split(" ")[0] if user.name else ""
    return templates.TemplateResponse("organizer/home.html", {
        "request": request, "user": user, "first_name": first_name, "project": project,
        "greeting": _greeting(), "countdown": _countdown(project.jour_j_date),
        "new_reports": new_reports, "new_applications": new_applications, "new_mentions": new_mentions,
        "has_news": bool(new_reports or new_applications or new_mentions), "active": "home",
    })


@router.get("/m/taches", response_class=HTMLResponse)
def organizer_tasks(request: Request, user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    """Suivi des tâches sur téléphone (le Gantt reste réservé à l'ordinateur)."""
    return templates.TemplateResponse("organizer/tasks.html", {
        "request": request, "user": user, "project": project, "active": "tasks",
    })


@router.get("/m/signalements", response_class=HTMLResponse)
def organizer_reports(request: Request, user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    """Messages et photos des bénévoles, version téléphone."""
    return templates.TemplateResponse("organizer/reports.html", {
        "request": request, "user": user, "project": project, "active": "reports",
    })


@router.get("/m/chat", response_class=HTMLResponse)
def organizer_chat(
    request: Request,
    task_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    """Chat de l'équipe sur téléphone (canal Général + un canal par tâche)."""
    task = db.get(Task, task_id) if task_id else None
    valid = bool(task and task.project_id == project.id)
    users = db.query(User).filter(User.role != "volunteer").order_by(User.name).all()
    return templates.TemplateResponse("organizer/chat.html", {
        "request": request, "user": user, "project": project, "active": "chat",
        "initial_task_id": task.id if valid else None,
        "initial_task_name": task.name if valid else None,
        "users": users,
    })


@router.get("/m/benevoles", response_class=HTMLResponse)
def organizer_volunteers(request: Request, user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    """Candidatures et fiches des bénévoles, version téléphone."""
    return templates.TemplateResponse("organizer/volunteers.html", {
        "request": request, "user": user, "project": project, "active": "volunteers",
    })
