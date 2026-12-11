from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Volunteer(Base):
    """Fiche bénévole : liée à la personne physique, recopiée d'un projet à
    l'autre lors d'une duplication (indépendante des projets)."""

    __tablename__ = "volunteers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    skills: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

    unavailabilities = relationship(
        "VolunteerUnavailability", back_populates="volunteer",
        cascade="all, delete-orphan",
    )
    assignments = relationship("TaskAssignment", back_populates="volunteer")


class VolunteerUnavailability(Base):
    __tablename__ = "volunteer_unavailabilities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    volunteer_id: Mapped[int] = mapped_column(ForeignKey("volunteers.id"), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    volunteer = relationship("Volunteer", back_populates="unavailabilities")


class VolunteerApplication(Base):
    """Candidature reçue depuis le formulaire public « Devenir bénévole » du
    site. Traitée par un organisateur (accepter → fiche bénévole, ou refuser)."""

    __tablename__ = "volunteer_applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    availability: Mapped[str | None] = mapped_column(Text, nullable=True)
    wishes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Preuve du consentement RGPD (case cochée sur le site) : date de réception.
    consent_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="new")  # new / accepted / refused
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    volunteer_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
