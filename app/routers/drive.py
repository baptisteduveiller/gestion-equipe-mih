"""Liaison planning <-> Google Drive (voir app/services/drive.py)."""

import threading

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.project import Project
from app.models.task import Task
from app.models.user import User
from app.services import drive
from app.services.auth import require_user
from app.services.current_project import get_current_project

router = APIRouter()


@router.get("/api/drive/status")
def drive_status(user: User = Depends(require_user)):
    return {"enabled": drive.drive_enabled(), "sync": drive.sync_state}


@router.post("/api/drive/sync")
def drive_sync(user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    """Crée tous les dossiers manquants de l'édition, en tâche de fond."""
    if not drive.drive_enabled():
        raise HTTPException(400, "Le Drive n'est pas encore branché.")
    if drive.sync_state["state"] == "running":
        return {"started": False, "sync": drive.sync_state}
    threading.Thread(target=drive.sync_project_bg, args=(project.id,), daemon=True).start()
    drive.sync_state.update(state="running", done=0, total=0, error=None)
    return {"started": True, "sync": drive.sync_state}


@router.get("/api/tasks/{task_id}/drive")
def task_drive(task_id: int, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    if not drive.drive_enabled():
        return {"enabled": False}
    task = db.get(Task, task_id)
    if not task or task.project_id != project.id:
        raise HTTPException(404)
    try:
        return {"enabled": True, **drive.task_documents(db, task)}
    except Exception:
        db.rollback()
        return {"enabled": True, "error": "Le Drive ne répond pas pour le moment. Réessaie dans un instant."}
