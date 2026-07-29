from datetime import date

from app.models.task import Category, Task


def task_status_display(task: Task) -> str:
    if task.status.value == "done":
        return "done"
    if task.end_date and task.end_date < date.today():
        return "late"
    return task.status.value


def serialize_task(task: Task) -> dict:
    return {
        "id": task.id,
        "project_id": task.project_id,
        "category_id": task.category_id,
        "parent_task_id": task.parent_task_id,
        "name": task.name,
        "duration_days": task.duration_days,
        "duration_unit": task.duration_unit,
        "start_date": task.start_date.isoformat() if task.start_date else None,
        "end_date": task.end_date.isoformat() if task.end_date else None,
        "start_time": task.start_time.isoformat() if task.start_time else None,
        "end_time": task.end_time.isoformat() if task.end_time else None,
        "progress_percent": task.progress_percent,
        "status": task.status.value,
        "display_status": task_status_display(task),
        "is_milestone": task.is_milestone,
        "anchor": task.anchor.value if task.anchor else None,
        "anchor_offset_days": task.anchor_offset_days,
        "color_override": task.color_override,
        "cost_estimated": task.cost_estimated,
        "cost_actual": task.cost_actual,
        "revenue_estimated": task.revenue_estimated,
        "revenue_actual": task.revenue_actual,
        "order_index": task.order_index,
        "collapsed": task.collapsed,
        "is_independent": task.is_independent,
        "availability_reminder_days": task.availability_reminder_days,
        "dependencies": [
            {"id": d.id, "depends_on_task_id": d.depends_on_task_id, "lag_days": d.lag_days}
            for d in task.dependencies
        ],
        "responsibles": [
            {"user_id": r.user_id, "name": r.user.name} for r in task.responsibles
        ],
        "assignments": [serialize_assignment(a) for a in task.assignments],
    }


def serialize_assignment(a) -> dict:
    return {
        "id": a.id,
        "user_id": a.user_id,
        "volunteer_id": a.volunteer_id,
        "name": a.user.name if a.user else (a.volunteer.name if a.volunteer else None),
        "availability_status": a.availability_status.value,
        "custom_start_time": a.custom_start_time.isoformat() if a.custom_start_time else None,
        "custom_end_time": a.custom_end_time.isoformat() if a.custom_end_time else None,
    }


def serialize_category(cat: Category) -> dict:
    return {
        "id": cat.id,
        "project_id": cat.project_id,
        "name": cat.name,
        "order_index": cat.order_index,
        "collapsed": cat.collapsed,
    }
