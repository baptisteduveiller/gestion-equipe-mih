from sqlalchemy.orm import Session

from app.config import DEFAULT_ADMIN_PASSWORD, INITIAL_ORGANIZERS, PROTECTED_ACCOUNT_EMAIL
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


def ensure_protected_account(db: Session) -> None:
    """Garantit, à chaque démarrage, que le compte protégé reste
    administrateur (idempotent : ne fait rien s'il l'est déjà). Sert de
    filet de sécurité en plus du garde-fou applicatif "au moins un admin"."""
    user = db.query(User).filter(User.email == PROTECTED_ACCOUNT_EMAIL).first()
    if user and (not user.is_admin or not user.is_protected):
        user.is_admin = True
        user.is_protected = True
        db.commit()
