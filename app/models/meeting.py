from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class MeetingPeriod(Base):
    """Une période entre deux réunions. Le compte-rendu résume l'activité
    survenue pendant cette période ; le bouton "Réunion terminée" clôture la
    période courante et en ouvre une nouvelle."""

    __tablename__ = "meeting_periods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    agenda_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    report_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    project = relationship("Project", back_populates="meeting_periods")
