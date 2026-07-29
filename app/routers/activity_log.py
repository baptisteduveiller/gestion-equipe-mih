from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config import BASE_DIR
from app.database import get_db
from app.models.activity_log import ActivityLogEntry
from app.models.project import Project
from app.models.user import User
from app.services.auth import require_user
from app.services.current_project import get_current_project

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


def serialize_log_entry(e: ActivityLogEntry) -> dict:
    return {
        "id": e.id,
        "created_at": e.created_at.isoformat(),
        "user_name": e.user.name if e.user else "Système",
        "action": e.action,
        "description": e.description,
        "link_type": e.link_type,
        "link_id": e.link_id,
    }


@router.get("/journal", response_class=HTMLResponse)
def journal_page(
    request: Request,
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    return templates.TemplateResponse(
        "workspace/journal.html",
        {"request": request, "user": user, "current_project": project, "active_tab": "journal"},
    )


@router.get("/api/activity-log")
def get_activity_log(
    offset: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    query = (
        db.query(ActivityLogEntry)
        .filter(ActivityLogEntry.project_id == project.id)
        .order_by(ActivityLogEntry.created_at.desc())
    )
    total = query.count()
    entries = query.offset(offset).limit(limit).all()
    return {
        "entries": [serialize_log_entry(e) for e in entries],
        "total": total,
        "offset": offset,
        "limit": limit,
    }
