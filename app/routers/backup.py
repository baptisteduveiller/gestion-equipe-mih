import shutil
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates

from app.config import BASE_DIR, DATABASE_PATH
from app.models.project import Project
from app.models.user import User
from app.services.auth import require_user
from app.services.current_project import get_current_project

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


@router.get("/backup", response_class=HTMLResponse)
def backup_page(request: Request, user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    return templates.TemplateResponse(
        "backup.html", {"request": request, "user": user, "current_project": project, "active_tab": "backup"}
    )


@router.get("/backup/download")
def download_backup(user: User = Depends(require_user)):
    tmp_dir = Path(tempfile.gettempdir())
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = tmp_dir / f"sauvegarde_{timestamp}.db"

    # Utilise l'API de backup SQLite pour obtenir une copie cohérente même
    # si l'application écrit dans la base au même moment.
    source = sqlite3.connect(str(DATABASE_PATH))
    dest = sqlite3.connect(str(backup_path))
    with dest:
        source.backup(dest)
    source.close()
    dest.close()

    return FileResponse(
        str(backup_path),
        media_type="application/octet-stream",
        filename=f"sauvegarde_{timestamp}.db",
    )
