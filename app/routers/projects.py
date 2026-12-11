import json
import re
from datetime import date, datetime

from fastapi import APIRouter, Depends, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.templating import templates
from app.models.project import Project
from app.models.report import Report
from app.services.report_files import delete_report_files
from app.models.user import User
from app.models.archive import ArchivedItem
from app.services.auth import require_admin, require_user
from app.services.duplication import duplicate_project, export_project_to_dict, import_project_from_dict
from app.services.fixtures import load_festival_fixture

router = APIRouter()


def _safe_filename_part(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "projet"


@router.get("/projects", response_class=HTMLResponse)
def list_projects(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    projects = db.query(Project).order_by(Project.created_at).all()
    current_id = request.session.get("current_project_id")
    return templates.TemplateResponse(
        "projects.html",
        {"request": request, "projects": projects, "current_id": current_id, "user": user},
    )


@router.post("/projects/select/{project_id}")
def select_project(project_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    project = db.get(Project, project_id)
    if project:
        request.session["current_project_id"] = project.id
    return RedirectResponse(url="/app", status_code=303)


@router.post("/projects/create")
def create_project(
    request: Request,
    name: str = Form(...),
    jour_j_date: date = Form(...),
    load_fixture: bool = Form(False),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    project = Project(name=name.strip(), jour_j_date=jour_j_date)
    db.add(project)
    db.commit()
    db.refresh(project)
    if load_fixture:
        load_festival_fixture(db, project)
    request.session["current_project_id"] = project.id
    return RedirectResponse(url="/app", status_code=303)


@router.post("/projects/{project_id}/duplicate")
def duplicate_project_route(
    project_id: int,
    request: Request,
    new_name: str = Form(...),
    new_jour_j_date: date = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    source = db.get(Project, project_id)
    if source:
        new_project = duplicate_project(db, source, new_name.strip(), new_jour_j_date)
        request.session["current_project_id"] = new_project.id
    return RedirectResponse(url="/app", status_code=303)


@router.get("/projects/{project_id}/export.json")
def export_project_route(project_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    project = db.get(Project, project_id)
    if not project:
        return RedirectResponse(url="/projects", status_code=303)
    data = export_project_to_dict(project)
    date_part = datetime.now().strftime("%Y-%m-%d")
    filename = f"{_safe_filename_part(project.name)}_sauvegarde_{date_part}.json"
    return JSONResponse(
        content=data,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/projects/import")
def import_project_route(
    request: Request,
    file: UploadFile,
    new_name: str = Form(...),
    new_jour_j_date: date = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    projects = db.query(Project).order_by(Project.created_at).all()
    current_id = request.session.get("current_project_id")
    try:
        raw = file.file.read()
        data = json.loads(raw)
        if data.get("format") != "mih-project-export":
            raise ValueError("Ce fichier ne correspond pas à une sauvegarde de projet reconnue.")
    except (ValueError, json.JSONDecodeError):
        return templates.TemplateResponse(
            "projects.html",
            {
                "request": request, "projects": projects, "current_id": current_id, "user": user,
                "import_error": "Fichier de sauvegarde invalide ou illisible. Un nouveau projet n'a pas été créé.",
            },
            status_code=400,
        )

    new_project = import_project_from_dict(db, data, new_name.strip(), new_jour_j_date)
    request.session["current_project_id"] = new_project.id
    return RedirectResponse(url="/app", status_code=303)


@router.post("/projects/{project_id}/delete")
def delete_project(
    project_id: int,
    request: Request,
    confirm_name: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    project = db.get(Project, project_id)
    if not project:
        return RedirectResponse(url="/projects", status_code=303)
    if confirm_name.strip() != project.name:
        projects = db.query(Project).order_by(Project.created_at).all()
        current_id = request.session.get("current_project_id")
        return templates.TemplateResponse(
            "projects.html",
            {
                "request": request, "projects": projects, "current_id": current_id, "user": user,
                "delete_error": "Le nom saisi ne correspond pas au nom du projet. Rien n'a été supprimé.",
            },
            status_code=400,
        )
    if request.session.get("current_project_id") == project.id:
        request.session.pop("current_project_id", None)
    project_reports = db.query(Report).filter(Report.project_id == project.id).all()
    delete_report_files(project_reports)
    for r in project_reports:
        db.delete(r)
    db.query(ArchivedItem).filter(ArchivedItem.project_id == project.id).delete()
    db.delete(project)
    db.commit()
    return RedirectResponse(url="/projects", status_code=303)


@router.post("/projects/{project_id}/rename")
def rename_project(
    project_id: int,
    name: str = Form(...),
    jour_j_date: date = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    project = db.get(Project, project_id)
    if project:
        project.name = name.strip()
        project.jour_j_date = jour_j_date
        db.commit()
        from app.services.scheduler import apply_schedule
        apply_schedule(db, project.id)
    return RedirectResponse(url="/projects", status_code=303)
