"""Archives : tâches et catégories supprimées, restaurables ; effacement
définitif réservé aux administrateurs."""

import json

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.archive import ArchivedItem
from app.models.project import Project
from app.models.user import User
from app.services import archive as archive_service, drive
from app.services.activity_log import log_activity
from app.services.auth import require_admin, require_user
from app.services.current_project import get_current_project
from app.templating import templates

router = APIRouter()


@router.get("/archives", response_class=HTMLResponse)
def archives_page(request: Request, user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    return templates.TemplateResponse("archives.html", {
        "request": request, "user": user, "current_project": project, "active_tab": "archives",
    })


@router.get("/api/archives")
def list_archives(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    rows = db.query(ArchivedItem).filter(ArchivedItem.project_id == project.id).order_by(ArchivedItem.archived_at.desc()).all()
    return {
        "can_delete": bool(user.is_admin),
        "items": [{
            "id": r.id, "kind": r.kind, "name": r.name, "summary": r.summary,
            "archived_by": r.archived_by_name, "archived_at": r.archived_at.isoformat() if r.archived_at else None,
        } for r in rows],
    }


@router.post("/api/archives/{item_id}/restore")
def restore_archive(item_id: int, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    item = db.get(ArchivedItem, item_id)
    if not item or item.project_id != project.id:
        raise HTTPException(404, "Cet élément n'est plus dans les Archives.")
    kind, name = item.kind, item.name
    try:
        _, restored_cat, restored_tasks = archive_service.restore(db, item)
    except archive_service.RestoreError as e:
        db.rollback()
        raise HTTPException(409, str(e))
    log_activity(db, project.id, user.id, "archive_restored",
                 f"{user.name} a restauré {'la tâche' if kind == 'task' else 'la catégorie'} « {name} » depuis les Archives")
    db.commit()
    background.add_task(drive.sync_restored_bg, restored_cat, restored_tasks)
    return {"ok": True, "name": name}


@router.delete("/api/archives/{item_id}")
def delete_archive_forever(item_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin), project: Project = Depends(get_current_project)):
    """Effacement DÉFINITIF : réservé aux administrateurs."""
    item = db.get(ArchivedItem, item_id)
    if not item or item.project_id != project.id:
        raise HTTPException(404, "Cet élément n'est plus dans les Archives.")
    name, kind = item.name, item.kind
    db.delete(item)
    log_activity(db, project.id, user.id, "archive_deleted",
                 f"{user.name} a effacé définitivement {'la tâche' if kind == 'task' else 'la catégorie'} « {name} » des Archives")
    db.commit()
    return {"ok": True}
