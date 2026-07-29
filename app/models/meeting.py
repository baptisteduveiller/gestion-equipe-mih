from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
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
    # Champs historiques (texte libre en un bloc) : conservés en base pour
    # ne rien perdre, mais remplacés dans l'interface par des notes
    # unitaires (voir MeetingNote) qu'on peut ajouter/modifier/supprimer
    # individuellement.
    agenda_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    report_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    project = relationship("Project", back_populates="meeting_periods")
    notes = relationship(
        "MeetingNote", back_populates="period", cascade="all, delete-orphan",
        order_by="MeetingNote.created_at",
    )


class MeetingNote(Base):
    """Note personnelle unitaire ajoutée à l'ordre du jour ou au
    compte-rendu d'une période de réunion."""

    __tablename__ = "meeting_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meeting_period_id: Mapped[int] = mapped_column(ForeignKey("meeting_periods.id"), nullable=False)
    section: Mapped[str] = mapped_column(String(10), nullable=False)  # "agenda" | "report"
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

    period = relationship("MeetingPeriod", back_populates="notes")
