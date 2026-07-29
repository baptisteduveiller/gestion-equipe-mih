from datetime import date, time
from typing import Optional

from pydantic import BaseModel


class CategoryCreate(BaseModel):
    name: str


class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    order_index: Optional[int] = None
    collapsed: Optional[bool] = None


class TaskCreate(BaseModel):
    name: str
    category_id: Optional[int] = None
    parent_task_id: Optional[int] = None
    duration_days: float = 1
    duration_unit: str = "day"
    is_milestone: bool = False
    anchor: Optional[str] = None  # 'before_j' | 'after_j' | None
    anchor_offset_days: int = 0
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    start_time: Optional[time] = None
    end_time: Optional[time] = None


class TaskUpdate(BaseModel):
    name: Optional[str] = None
    category_id: Optional[int] = None
    parent_task_id: Optional[int] = None
    duration_days: Optional[float] = None
    duration_unit: Optional[str] = None
    progress_percent: Optional[int] = None
    status: Optional[str] = None
    is_milestone: Optional[bool] = None
    anchor: Optional[str] = None
    anchor_offset_days: Optional[int] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    color_override: Optional[str] = None
    collapsed: Optional[bool] = None
    order_index: Optional[int] = None
    cost_estimated: Optional[float] = None
    cost_actual: Optional[float] = None
    revenue_estimated: Optional[float] = None
    revenue_actual: Optional[float] = None
    availability_reminder_days: Optional[int] = None
    responsible_user_ids: Optional[list[int]] = None
    clear_dates: Optional[bool] = None


class DependencyCreate(BaseModel):
    depends_on_task_id: int
    lag_days: int = 0


class AssignmentCreate(BaseModel):
    user_id: Optional[int] = None
    volunteer_id: Optional[int] = None
    custom_start_time: Optional[time] = None
    custom_end_time: Optional[time] = None


class AssignmentUpdate(BaseModel):
    availability_status: Optional[str] = None
    custom_start_time: Optional[time] = None
    custom_end_time: Optional[time] = None


class VolunteerCreate(BaseModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    skills: Optional[str] = None
    notes: Optional[str] = None


class VolunteerUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    skills: Optional[str] = None
    notes: Optional[str] = None


class UnavailabilityCreate(BaseModel):
    start_date: date
    end_date: date
    reason: Optional[str] = None
