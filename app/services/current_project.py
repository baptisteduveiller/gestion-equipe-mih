from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.project import Project


class NoProjectSelected(Exception):
    pass


def get_current_project(request: Request, db: Session = Depends(get_db)) -> Project:
    project_id = request.session.get("current_project_id")
    project = db.get(Project, project_id) if project_id else None
    if not project:
        # Sélectionne automatiquement s'il n'y a qu'un seul projet
        all_projects = db.query(Project).all()
        if len(all_projects) == 1:
            project = all_projects[0]
            request.session["current_project_id"] = project.id
        else:
            raise NoProjectSelected()
    return project
