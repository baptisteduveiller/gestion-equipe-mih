"""Gestion du compte utilisateur lié à une fiche bénévole."""

import secrets

from sqlalchemy.orm import Session

from app.models.chat import ChannelRead, ChatMessage, Mention
from app.models.push import PushSubscription
from app.models.user import User
from app.services.auth import hash_password


def linked_account(db: Session, volunteer_id: int) -> User | None:
    return db.query(User).filter(User.volunteer_id == volunteer_id, User.role == "volunteer").first()


def remove_volunteer_account(db: Session, volunteer_id: int) -> None:
    """Supprime l'accès d'un bénévole (fiche supprimée ou suppression de compte).
    Si le compte a écrit des messages, il est anonymisé (les conversations des
    organisateurs restent lisibles) ; sinon il est supprimé. Ne fait pas de commit."""
    user = linked_account(db, volunteer_id)
    if not user:
        return
    db.query(PushSubscription).filter(PushSubscription.user_id == user.id).delete()
    db.query(ChannelRead).filter(ChannelRead.user_id == user.id).delete()
    db.query(Mention).filter(Mention.mentioned_user_id == user.id).delete()
    if db.query(ChatMessage).filter(ChatMessage.user_id == user.id).first():
        user.name = "Ancien bénévole"
        user.email = f"supprime-{user.id}@invalid.local"
        user.phone = None
        user.volunteer_id = None
        user.password_hash = hash_password(secrets.token_urlsafe(32))
        user.reset_token_hash = None
        user.login_code_hash = None
    else:
        db.delete(user)
