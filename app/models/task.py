import enum
from datetime import date, datetime, time, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class TaskStatus(str, enum.Enum):
    todo = "todo"
    in_progress = "in_progress"
    done = "done"


class AnchorType(str, enum.Enum):
    before_j = "before_j"  # planification à rebours depuis le jour J
    after_j = "after_j"  # planification vers l'avant depuis le jour J


class AvailabilityStatus(str, enum.Enum):
    to_confirm = "to_confirm"
    confirmed = "confirmed"
    unavailable = "unavailable"


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    collapsed: Mapped[bool] = mapped_column(Boolean, default=False)
    drive_folder_id: Mapped[str | None] = mapped_column(String(100), nullable=True)

    project = relationship("Project", back_populates="categories")
    tasks = relationship(
        "Task", back_populates="category", cascade="all, delete-orphan",
        order_by="Task.order_index",
    )


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id"), nullable=True
    )
    parent_task_id: Mapped[int | None] = mapped_column(
        ForeignKey("tasks.id"), nullable=True
    )

    name: Mapped[str] = mapped_column(String(300), nullable=False)
    duration_days: Mapped[float] = mapped_column(Float, nullable=False, default=1)
    # Unité d'affichage/saisie de la durée (heure/jour/semaine/mois) : la
    # durée réelle utilisée pour tous les calculs reste toujours
    # `duration_days`, cette unité ne sert qu'à faciliter la saisie et
    # l'affichage (ex: "4 semaines" plutôt que "28 jours").
    duration_unit: Mapped[str] = mapped_column(String(10), nullable=False, default="day")

    # Dates : renseignées manuellement seulement si la tâche est indépendante
    # (aucune dépendance ni ancrage jour J). Sinon calculées automatiquement.
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[time | None] = mapped_column(Time, nullable=True)

    progress_percent: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[TaskStatus] = mapped_column(
        Enum(TaskStatus), default=TaskStatus.todo
    )
    is_milestone: Mapped[bool] = mapped_column(Boolean, default=False)

    # Ancrage direct au jour J (seulement si pas de dépendance vers une autre tâche)
    anchor: Mapped[AnchorType | None] = mapped_column(Enum(AnchorType), nullable=True)
    anchor_offset_days: Mapped[int] = mapped_column(Integer, default=0)

    color_override: Mapped[str | None] = mapped_column(String(20), nullable=True)

    cost_estimated: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_actual: Mapped[float | None] = mapped_column(Float, nullable=True)
    revenue_estimated: Mapped[float | None] = mapped_column(Float, nullable=True)
    revenue_actual: Mapped[float | None] = mapped_column(Float, nullable=True)

    order_index: Mapped[int] = mapped_column(Integer, default=0)
    collapsed: Mapped[bool] = mapped_column(Boolean, default=False)

    # Rappel de disponibilité : délai en jours avant la tâche pour relancer
    availability_reminder_days: Mapped[int] = mapped_column(Integer, default=3)

    # Dossier de la tâche dans le Drive (voir app/services/drive.py)
    drive_folder_id: Mapped[str | None] = mapped_column(String(100), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    project = relationship("Project", back_populates="tasks")
    category = relationship("Category", back_populates="tasks")
    parent = relationship("Task", remote_side=[id], back_populates="subtasks")
    subtasks = relationship(
        "Task", back_populates="parent", cascade="all, delete-orphan",
        order_by="Task.order_index",
    )

    dependencies = relationship(
        "TaskDependency",
        foreign_keys="TaskDependency.task_id",
        back_populates="task",
        cascade="all, delete-orphan",
    )
    dependents = relationship(
        "TaskDependency",
        foreign_keys="TaskDependency.depends_on_task_id",
        back_populates="depends_on_task",
    )

    responsibles = relationship(
        "TaskResponsible", back_populates="task", cascade="all, delete-orphan"
    )
    assignments = relationship(
        "TaskAssignment", back_populates="task", cascade="all, delete-orphan"
    )
    chat_messages = relationship(
        "ChatMessage", back_populates="task", cascade="all, delete-orphan"
    )

    @property
    def is_independent(self) -> bool:
        return self.anchor is None and len(self.dependencies) == 0


class TaskDependency(Base):
    __tablename__ = "task_dependencies"
    __table_args__ = (
        UniqueConstraint("task_id", "depends_on_task_id", name="uq_task_dependency"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    depends_on_task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    lag_days: Mapped[int] = mapped_column(Integer, default=0)

    task = relationship("Task", foreign_keys=[task_id], back_populates="dependencies")
    depends_on_task = relationship(
        "Task", foreign_keys=[depends_on_task_id], back_populates="dependents"
    )


class TaskResponsible(Base):
    """L'organisateur qui porte la tâche (responsable)."""

    __tablename__ = "task_responsibles"
    __table_args__ = (UniqueConstraint("task_id", "user_id", name="uq_task_responsible"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    task = relationship("Task", back_populates="responsibles")
    user = relationship("User")


class TaskAssignment(Base):
    """Personne assignée pour exécuter la tâche (organisateur ou bénévole)."""

    __tablename__ = "task_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    volunteer_id: Mapped[int | None] = mapped_column(
        ForeignKey("volunteers.id"), nullable=True
    )

    availability_status: Mapped[AvailabilityStatus] = mapped_column(
        Enum(AvailabilityStatus), default=AvailabilityStatus.to_confirm
    )

    custom_start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    custom_end_time: Mapped[time | None] = mapped_column(Time, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

    task = relationship("Task", back_populates="assignments")
    user = relationship("User")
    volunteer = relationship("Volunteer", back_populates="assignments")
