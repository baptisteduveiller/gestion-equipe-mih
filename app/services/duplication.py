from datetime import date

from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.task import Category, Task, TaskDependency, TaskResponsible
from app.services.scheduler import apply_schedule


def duplicate_project(db: Session, source: Project, new_name: str, new_jour_j: date) -> Project:
    new_project = Project(name=new_name, jour_j_date=new_jour_j)
    db.add(new_project)
    db.flush()

    category_map: dict[int, int] = {}
    for cat in source.categories:
        new_cat = Category(
            project_id=new_project.id,
            name=cat.name,
            order_index=cat.order_index,
            collapsed=cat.collapsed,
        )
        db.add(new_cat)
        db.flush()
        category_map[cat.id] = new_cat.id

    # Les tâches peuvent référencer un parent qui n'a pas encore été créé :
    # on les crée dans l'ordre topologique (parents avant enfants) via
    # plusieurs passes successives.
    source_tasks = list(source.tasks)
    task_map: dict[int, int] = {}
    remaining = list(source_tasks)
    while remaining:
        progressed = False
        for t in list(remaining):
            if t.parent_task_id is not None and t.parent_task_id not in task_map:
                continue
            new_task = Task(
                project_id=new_project.id,
                category_id=category_map.get(t.category_id) if t.category_id else None,
                parent_task_id=task_map.get(t.parent_task_id) if t.parent_task_id else None,
                name=t.name,
                duration_days=t.duration_days,
                start_date=t.start_date,
                end_date=t.end_date,
                start_time=t.start_time,
                end_time=t.end_time,
                progress_percent=t.progress_percent,
                status=t.status,
                is_milestone=t.is_milestone,
                anchor=t.anchor,
                anchor_offset_days=t.anchor_offset_days,
                color_override=t.color_override,
                cost_estimated=t.cost_estimated,
                cost_actual=None,
                revenue_estimated=t.revenue_estimated,
                revenue_actual=None,
                order_index=t.order_index,
                collapsed=t.collapsed,
                availability_reminder_days=t.availability_reminder_days,
            )
            db.add(new_task)
            db.flush()
            task_map[t.id] = new_task.id
            for resp in t.responsibles:
                db.add(TaskResponsible(task_id=new_task.id, user_id=resp.user_id))
            remaining.remove(t)
            progressed = True
        if not progressed:
            # Cycle imprévu : on abandonne le lien parent pour ne pas boucler
            for t in remaining:
                task_map.setdefault(t.id, None)
            break

    for t in source_tasks:
        for dep in t.dependencies:
            if t.id in task_map and dep.depends_on_task_id in task_map:
                db.add(TaskDependency(
                    task_id=task_map[t.id],
                    depends_on_task_id=task_map[dep.depends_on_task_id],
                    lag_days=dep.lag_days,
                ))

    db.commit()
    apply_schedule(db, new_project.id)
    return new_project
