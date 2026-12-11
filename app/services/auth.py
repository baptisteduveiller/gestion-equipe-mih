import bcrypt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User


class NotAuthenticated(Exception):
    pass


class VolunteerOnly(Exception):
    """Un compte bénévole tente d'accéder à une partie réservée aux
    organisateurs : redirigé vers son espace (ou 403 pour les appels API)."""


class OrganizerOnly(Exception):
    """Un organisateur ouvre une page de l'espace bénévole."""


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return db.get(User, user_id)


def require_member(request: Request, db: Session = Depends(get_db)) -> User:
    """Tout compte connecté, organisateur OU bénévole."""
    user = get_current_user(request, db)
    if not user:
        raise NotAuthenticated()
    return user


def require_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Organisateur connecté. Un compte bénévole n'a jamais accès aux routes
    qui utilisent cette dépendance (toute l'application de gestion)."""
    user = require_member(request, db)
    if user.role == "volunteer":
        raise VolunteerOnly()
    return user


def require_volunteer(request: Request, db: Session = Depends(get_db)) -> User:
    user = require_member(request, db)
    if user.role != "volunteer":
        raise OrganizerOnly()
    if not user.volunteer_id:  # compte bénévole dont la fiche n'existe plus
        raise NotAuthenticated()
    return user


def require_admin(request: Request, db: Session = Depends(get_db)) -> User:
    user = require_user(request, db)
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Réservé aux administrateurs")
    return user
