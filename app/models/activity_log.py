from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ActivityLogEntry(Base):
    """Journal d'activité : historique continu (jamais réinitialisé) de
    toutes les modifications faites sur un projet par les membres de
    l'équipe. Indépendant du compte-rendu de réunion (qui se réinitialise
    à chaque clôture)."""

    __tablename__ = "activity_log_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), index=True
    )
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    link_type: Mapped[str | None] = mapped_column(String(20), nullable=True)  # "task" | "volunteer"
    link_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    project = relationship("Project", back_populates="activity_log_entries")
    user = relationship("User")
