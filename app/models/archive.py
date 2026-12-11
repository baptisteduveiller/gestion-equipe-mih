from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ArchivedItem(Base):
    """Tâche ou catégorie « supprimée » par un organisateur : elle est mise de
    côté ici (copie complète en JSON) et peut être restaurée. Seul un
    administrateur peut l'effacer définitivement, depuis la page Archives.
    Aucune suppression automatique."""

    __tablename__ = "archived_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # "task" | "category"
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    summary: Mapped[str] = mapped_column(String(300), default="")
    archived_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    archived_by_name: Mapped[str] = mapped_column(String(200), default="")
    archived_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    payload: Mapped[str] = mapped_column(Text, nullable=False)
