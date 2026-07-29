from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.templating import templates
from app.models.project import Project
from app.models.user import User
from app.models.volunteer import Volunteer
from app.services.auth import require_user
from app.services.current_project import get_current_project

router = APIRouter()


@router.get("/app", response_class=HTMLResponse)
def gantt_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    users = db.query(User).order_by(User.name).all()
    volunteers = db.query(Volunteer).order_by(Volunteer.name).all()
    return templates.TemplateResponse(
        "workspace/gantt.html",
        {
            "request": request,
            "user": user,
            "current_project": project,
            "active_tab": "gantt",
            "users": users,
            "volunteers": volunteers,
        },
    )
