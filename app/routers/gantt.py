from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.templating import templates
from app.models.project import Project
from app.models.user import User
from app.models.volunteer import Volunteer
from app.services.auth import require_user
from app.services.current_project import get_current_project

router = APIRouter()

DESKTOP_COOKIE = "mih_desktop"


def is_phone(request: Request) -> bool:
    """Téléphone (les tablettes gardent la version ordinateur)."""
    return "mobi" in request.headers.get("user-agent", "").lower()


@router.get("/app", response_class=HTMLResponse)
def gantt_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    # Sur téléphone (par exemple depuis le raccourci installé), on arrive sur la version mobile,
    # sauf si l'organisateur a choisi « version ordinateur » (souvenir de 30 jours).
    wants_desktop = request.query_params.get("desktop") == "1"
    if is_phone(request) and not wants_desktop and not request.cookies.get(DESKTOP_COOKIE):
        return RedirectResponse(url="/m", status_code=303)
    users = db.query(User).order_by(User.name).all()
    volunteers = db.query(Volunteer).order_by(Volunteer.name).all()
    response = templates.TemplateResponse(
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
    if wants_desktop:
        response.set_cookie(DESKTOP_COOKIE, "1", max_age=30 * 86400, samesite="lax", httponly=True)
    return response
