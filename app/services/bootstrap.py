from sqlalchemy.orm import Session

from app.config import INITIAL_ORGANIZERS, DEFAULT_ADMIN_PASSWORD
from app.models.user import User
from app.services.auth import hash_password


def run_bootstrap(db: Session) -> None:
    """Préencode les organisateurs de départ s'ils n'existent pas encore."""
    if db.query(User).count() > 0:
        return
    for organizer in INITIAL_ORGANIZERS:
        user = User(
            name=organizer["name"],
            email=organizer["email"],
            password_hash=hash_password(DEFAULT_ADMIN_PASSWORD),
            is_admin=True,
        )
        db.add(user)
    db.commit()
