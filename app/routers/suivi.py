from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config import BASE_DIR
from app.database import get_db
from app.models.project import Project
from app.models.user import User
from app.models.volunteer import Volunteer
from app.services.auth import require_user
from app.services.current_project import get_current_project

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


@router.get("/suivi", response_class=HTMLResponse)
def suivi_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    users = db.query(User).order_by(User.name).all()
    volunteers = db.query(Volunteer).order_by(Volunteer.name).all()
    return templates.TemplateResponse(
        "workspace/suivi.html",
        {
            "request": request,
            "user": user,
            "current_project": project,
            "active_tab": "suivi",
            "users": users,
            "volunteers": volunteers,
        },
    )
