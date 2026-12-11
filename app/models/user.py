from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # "organizer" : accès complet à l'application ; "volunteer" : espace
    # bénévole simplifié (voir app/routers/volunteer_space.py), lié à une fiche.
    role: Mapped[str] = mapped_column(String(20), default="organizer", nullable=False)
    volunteer_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    # Compte protégé : son rôle admin ne peut jamais être retiré et le
    # compte ne peut jamais être supprimé, quel que soit le nombre
    # d'autres administrateurs restants (filet de sécurité supplémentaire
    # suite à un incident réel de perte totale d'accès admin).
    is_protected: Mapped[bool] = mapped_column(Boolean, default=False)
    # Lien d'activation / de réinitialisation à usage unique, généré par un
    # administrateur : la personne choisit elle-même son mot de passe, que
    # personne d'autre ne connaît. Seul le hash du jeton est stocké.
    reset_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reset_token_expires: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Code de confirmation à 6 chiffres envoyé par e-mail (première connexion
    # ou mot de passe oublié). Seul un hash est stocké ; le code expire vite
    # et ne tolère qu'un nombre limité d'essais.
    login_code_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    login_code_expires: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    login_code_attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

    push_subscriptions = relationship(
        "PushSubscription", back_populates="user", cascade="all, delete-orphan"
    )
