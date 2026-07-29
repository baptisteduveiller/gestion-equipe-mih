from sqlalchemy.orm import Session

from app.models.activity_log import ActivityLogEntry


def log_activity(
    db: Session,
    project_id: int,
    user_id: int | None,
    action: str,
    description: str,
    link_type: str | None = None,
    link_id: int | None = None,
) -> None:
    entry = ActivityLogEntry(
        project_id=project_id,
        user_id=user_id,
        action=action,
        description=description,
        link_type=link_type,
        link_id=link_id,
    )
    db.add(entry)
