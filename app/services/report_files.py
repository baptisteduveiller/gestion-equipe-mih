"""Stockage des photos de signalement (dossier data/uploads/reports/)."""

from app.config import DATA_DIR
from app.models.report import Report

UPLOAD_DIR = DATA_DIR / "uploads" / "reports"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def delete_report_files(reports: list[Report]) -> None:
    for r in reports:
        if r.photo_file:
            (UPLOAD_DIR / r.photo_file).unlink(missing_ok=True)
