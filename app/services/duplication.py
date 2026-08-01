from datetime import date, time

from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.task import AnchorType, Category, Task, TaskDependency, TaskResponsible, TaskStatus
from app.models.user import User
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


EXPORT_FORMAT = "mih-project-export"
EXPORT_VERSION = 1


def export_project_to_dict(project: Project) -> dict:
    """Sauvegarde d'un seul projet (catégories, tâches, dépendances,
    responsables) au format JSON, réimportable via `import_project_from_dict`
    pour créer un nouveau projet (jamais pour écraser un projet existant).
    Périmètre volontairement identique à `duplicate_project` : ne couvre pas
    les bénévoles, assignations, chat, finances ou réunions."""
    categories = [
        {"id": cat.id, "name": cat.name, "order_index": cat.order_index, "collapsed": cat.collapsed}
        for cat in project.categories
    ]
    tasks = []
    for t in project.tasks:
        tasks.append({
            "id": t.id,
            "category_id": t.category_id,
            "parent_task_id": t.parent_task_id,
            "name": t.name,
            "duration_days": t.duration_days,
            "duration_unit": t.duration_unit,
            "start_date": t.start_date.isoformat() if t.start_date else None,
            "end_date": t.end_date.isoformat() if t.end_date else None,
            "start_time": t.start_time.isoformat() if t.start_time else None,
            "end_time": t.end_time.isoformat() if t.end_time else None,
            "progress_percent": t.progress_percent,
            "status": t.status.value,
            "is_milestone": t.is_milestone,
            "anchor": t.anchor.value if t.anchor else None,
            "anchor_offset_days": t.anchor_offset_days,
            "color_override": t.color_override,
            "cost_estimated": t.cost_estimated,
            "revenue_estimated": t.revenue_estimated,
            "order_index": t.order_index,
            "collapsed": t.collapsed,
            "availability_reminder_days": t.availability_reminder_days,
            "responsible_user_ids": [r.user_id for r in t.responsibles],
            "dependencies": [
                {"depends_on_task_id": d.depends_on_task_id, "lag_days": d.lag_days}
                for d in t.dependencies
            ],
        })
    return {
        "format": EXPORT_FORMAT,
        "version": EXPORT_VERSION,
        "project": {"name": project.name, "jour_j_date": project.jour_j_date.isoformat()},
        "categories": categories,
        "tasks": tasks,
    }


def import_project_from_dict(db: Session, data: dict, new_name: str, new_jour_j: date) -> Project:
    """Crée un NOUVEAU projet à partir d'une sauvegarde JSON (jamais
    n'écrase un projet existant), symétrique de `export_project_to_dict`."""
    new_project = Project(name=new_name, jour_j_date=new_jour_j)
    db.add(new_project)
    db.flush()

    category_map: dict[int, int] = {}
    for cat in data.get("categories", []):
        new_cat = Category(
            project_id=new_project.id,
            name=cat["name"],
            order_index=cat.get("order_index", 0),
            collapsed=cat.get("collapsed", False),
        )
        db.add(new_cat)
        db.flush()
        category_map[cat["id"]] = new_cat.id

    tasks_data = list(data.get("tasks", []))
    task_map: dict[int, int | None] = {}
    remaining = list(tasks_data)
    while remaining:
        progressed = False
        for t in list(remaining):
            parent_id = t.get("parent_task_id")
            if parent_id is not None and parent_id not in task_map:
                continue
            new_task = Task(
                project_id=new_project.id,
                category_id=category_map.get(t.get("category_id")),
                parent_task_id=task_map.get(parent_id) if parent_id else None,
                name=t["name"],
                duration_days=t.get("duration_days", 1),
                duration_unit=t.get("duration_unit", "day"),
                start_date=date.fromisoformat(t["start_date"]) if t.get("start_date") else None,
                end_date=date.fromisoformat(t["end_date"]) if t.get("end_date") else None,
                start_time=time.fromisoformat(t["start_time"]) if t.get("start_time") else None,
                end_time=time.fromisoformat(t["end_time"]) if t.get("end_time") else None,
                progress_percent=t.get("progress_percent", 0),
                status=TaskStatus(t.get("status", "todo")),
                is_milestone=t.get("is_milestone", False),
                anchor=AnchorType(t["anchor"]) if t.get("anchor") else None,
                anchor_offset_days=t.get("anchor_offset_days", 0),
                color_override=t.get("color_override"),
                cost_estimated=t.get("cost_estimated"),
                revenue_estimated=t.get("revenue_estimated"),
                order_index=t.get("order_index", 0),
                collapsed=t.get("collapsed", False),
                availability_reminder_days=t.get("availability_reminder_days", 3),
            )
            db.add(new_task)
            db.flush()
            task_map[t["id"]] = new_task.id
            for uid in t.get("responsible_user_ids", []):
                if db.get(User, uid):
                    db.add(TaskResponsible(task_id=new_task.id, user_id=uid))
            remaining.remove(t)
            progressed = True
        if not progressed:
            for t in remaining:
                task_map.setdefault(t["id"], None)
            break

    for t in tasks_data:
        for dep in t.get("dependencies", []):
            tid = task_map.get(t["id"])
            pid = task_map.get(dep["depends_on_task_id"])
            if tid and pid:
                db.add(TaskDependency(task_id=tid, depends_on_task_id=pid, lag_days=dep.get("lag_days", 0)))

    db.commit()
    apply_schedule(db, new_project.id)
    return new_project
