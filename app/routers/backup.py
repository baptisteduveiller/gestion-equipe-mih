import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse

from app.config import DATABASE_PATH
from app.templating import templates
from app.models.project import Project
from app.models.user import User
from app.services.auth import require_user
from app.services.current_project import get_current_project
from app.services.report_files import UPLOAD_DIR

router = APIRouter()

README = """Sauvegarde de l'application de gestion Made in Hautrage

Contenu :
- app.db : la base de données complète (tous les projets/éditions, tâches,
  bénévoles, messages, signalements, etc.).
- uploads/reports/ : les photos des signalements des bénévoles.

Pour restaurer : arrêter l'application, remplacer data/app.db par app.db, et
copier le dossier uploads/ dans data/ (data/uploads/reports/).
"""


def _safe_filename_part(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "projet"


@router.get("/backup", response_class=HTMLResponse)
def backup_page(request: Request, user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    return templates.TemplateResponse(
        "backup.html", {"request": request, "user": user, "current_project": project, "active_tab": "backup"}
    )


def build_backup_zip(work_dir: Path) -> Path:
    """Crée le .zip de sauvegarde (base + photos) dans `work_dir` et le retourne."""
    db_copy = work_dir / "app.db"

    # Utilise l'API de backup SQLite pour obtenir une copie cohérente même
    # si l'application écrit dans la base au même moment.
    source = sqlite3.connect(str(DATABASE_PATH))
    dest = sqlite3.connect(str(db_copy))
    with dest:
        source.backup(dest)
    source.close()
    dest.close()

    zip_path = work_dir / "sauvegarde.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(db_copy, "app.db")
        if UPLOAD_DIR.is_dir():
            for photo in sorted(UPLOAD_DIR.iterdir()):
                if photo.is_file():
                    archive.write(photo, f"uploads/reports/{photo.name}")
        archive.writestr("LISEZ-MOI.txt", README)
    return zip_path


@router.get("/backup/download")
def download_backup(background: BackgroundTasks, user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    work_dir = Path(tempfile.mkdtemp(prefix="mih_backup_"))
    zip_path = build_backup_zip(work_dir)
    background.add_task(shutil.rmtree, work_dir, ignore_errors=True)  # nettoyage après l'envoi
    date_part = datetime.now().strftime("%Y-%m-%d")
    return FileResponse(
        str(zip_path),
        media_type="application/zip",
        filename=f"{_safe_filename_part(project.name)}_sauvegarde_{date_part}.zip",
    )
