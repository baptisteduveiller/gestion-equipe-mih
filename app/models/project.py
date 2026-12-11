from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    jour_j_date: Mapped[date] = mapped_column(Date, nullable=False)
    # Dossier de l'édition dans le Drive (voir app/services/drive.py)
    drive_folder_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

    categories = relationship(
        "Category", back_populates="project", cascade="all, delete-orphan",
        order_by="Category.order_index",
    )
    tasks = relationship("Task", back_populates="project", cascade="all, delete-orphan")
    chat_messages = relationship(
        "ChatMessage", back_populates="project", cascade="all, delete-orphan"
    )
    revenue_forecasts = relationship(
        "RevenueForecast", back_populates="project", cascade="all, delete-orphan"
    )
    meeting_periods = relationship(
        "MeetingPeriod", back_populates="project", cascade="all, delete-orphan",
        order_by="MeetingPeriod.started_at",
    )
    activity_log_entries = relationship(
        "ActivityLogEntry", back_populates="project", cascade="all, delete-orphan",
        order_by="ActivityLogEntry.created_at.desc()",
    )
