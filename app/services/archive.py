"""Archives : une tâche ou une catégorie « supprimée » est mise de côté (copie
complète) au lieu de disparaître, et peut être restaurée. Seul un administrateur
peut effacer définitivement une archive.

La copie contient tout ce qu'une suppression emporte : sous-tâches, dépendances,
responsables, personnes assignées, messages du chat de la tâche. Le dossier Drive
d'une tâche suit l'archivage : il est rangé dans le dossier « Archives » de
l'édition et revient à sa place à la restauration, jamais supprimé (drive.py).
"""

import json
from datetime import date, datetime, time

from sqlalchemy.orm import Session

from app.models.archive import ArchivedItem
from app.models.chat import ChatMessage, ChannelRead, Mention
from app.models.push import TaskMute
from app.models.task import Category, Task, TaskAssignment, TaskDependency, TaskResponsible
from app.models.user import User
from app.models.volunteer import Volunteer

SKIP_TASK_COLS = {"id", "project_id", "category_id", "parent_task_id"}


class RestoreError(Exception):
    pass


def _dump(obj, skip=()) -> dict:
    out = {}
    for col in obj.__table__.columns:
        if col.name in skip:
            continue
        v = getattr(obj, col.name)
        if isinstance(v, (datetime, date, time)):
            v = v.isoformat()
        elif hasattr(v, "value"):  # énumération
            v = v.value
        out[col.name] = v
    return out


def _load(model, data: dict, skip=()) -> dict:
    """Reconstitue les valeurs Python d'une ligne sauvegardée."""
    vals = {}
    for col in model.__table__.columns:
        if col.name in skip or col.name not in data:
            continue
        v = data[col.name]
        if v is not None:
            py = col.type.python_type
            if py is datetime:
                v = datetime.fromisoformat(v)
            elif py is date:
                v = date.fromisoformat(v)
            elif py is time:
                v = time.fromisoformat(v)
            elif hasattr(py, "__members__"):
                v = py(v)
        vals[col.name] = v
    return vals


def _collect_tasks(root: Task) -> list[Task]:
    out, stack = [], [root]
    while stack:
        t = stack.pop(0)
        out.append(t)
        stack.extend(t.subtasks)
    return out


def _snapshot_task(db: Session, t: Task) -> dict:
    return {
        "old_id": t.id,
        "old_parent_id": t.parent_task_id,
        "old_category_id": t.category_id,
        "category_name": t.category.name if t.category else None,
        "row": _dump(t, SKIP_TASK_COLS),
        "dependencies": [{"depends_on": d.depends_on_task_id, "lag_days": d.lag_days} for d in t.dependencies],
        "dependents": [{"task_id": d.task_id, "lag_days": d.lag_days} for d in t.dependents],
        "responsibles": [r.user_id for r in t.responsibles],
        "assignments": [_dump(a, {"id", "task_id"}) for a in t.assignments],
        "chat": [{
            "row": _dump(m, {"id", "task_id", "project_id"}),
            "mentions": [_dump(mm, {"id", "message_id"}) for mm in m.mentions],
        } for m in t.chat_messages],
    }


def _purge_external_links(db: Session, tasks: list[Task]) -> None:
    """Retire les liens d'autres tâches vers celles qu'on archive (une dépendance
    ne peut pas pointer vers une tâche absente), ainsi que les repères de lecture."""
    ids = {t.id for t in tasks}
    for dep in db.query(TaskDependency).filter(TaskDependency.depends_on_task_id.in_(ids)).all():
        db.delete(dep)
    for cr in db.query(ChannelRead).filter(ChannelRead.task_id.in_(ids)).all():
        db.delete(cr)
    db.query(TaskMute).filter(TaskMute.task_id.in_(ids)).delete(synchronize_session=False)
    db.flush()


def archive_task(db: Session, task: Task, user: User) -> ArchivedItem:
    tasks = _collect_tasks(task)
    payload = {"tasks": [_snapshot_task(db, t) for t in tasks]}
    n_sub = len(tasks) - 1
    item = ArchivedItem(
        project_id=task.project_id, kind="task", name=task.name,
        summary=(f"avec {n_sub} sous-tâche{'s' if n_sub > 1 else ''}" if n_sub else ""),
        archived_by_id=user.id, archived_by_name=user.name, payload=json.dumps(payload),
    )
    db.add(item)
    _purge_external_links(db, tasks)
    db.delete(task)
    return item


def archive_category(db: Session, cat: Category, user: User) -> ArchivedItem:
    tasks = list(cat.tasks)
    payload = {
        "category": _dump(cat, {"id", "project_id"}),
        "tasks": [_snapshot_task(db, t) for t in tasks],
    }
    n = len(tasks)
    item = ArchivedItem(
        project_id=cat.project_id, kind="category", name=cat.name,
        summary=(f"avec {n} tâche{'s' if n > 1 else ''}" if n else "vide"),
        archived_by_id=user.id, archived_by_name=user.name, payload=json.dumps(payload),
    )
    db.add(item)
    _purge_external_links(db, tasks)
    db.delete(cat)
    return item


def restore(db: Session, item: ArchivedItem) -> tuple[str, int | None, list[int]]:
    """Remet l'élément dans le planning. Retourne son nom. Lève RestoreError
    avec un message clair si ce n'est pas possible. Retourne aussi (pour le Drive)
    l'id de la catégorie recréée et ceux des tâches recréées."""
    data = json.loads(item.payload)
    project_id = item.project_id
    category_id_map: dict[int, int] = {}
    new_cat = None

    if item.kind == "category":
        new_cat = Category(project_id=project_id, **_load(Category, data["category"], {"id", "project_id"}))
        db.add(new_cat)
        db.flush()

    def category_for(snap) -> int | None:
        if new_cat is not None:
            return new_cat.id
        if snap["old_category_id"] is None:
            return None
        cat = db.get(Category, snap["old_category_id"])
        if cat and cat.project_id == project_id and cat.name == snap["category_name"]:
            return cat.id
        cat = db.query(Category).filter(Category.project_id == project_id, Category.name == snap["category_name"]).first()
        if cat:
            return cat.id
        raise RestoreError(f"La catégorie « {snap['category_name']} » n'existe plus. Restaure-la d'abord depuis les Archives.")

    snaps = data["tasks"]
    id_map: dict[int, int] = {}
    pending = list(snaps)
    # Les parents d'abord (on boucle tant qu'il reste des tâches dont le parent n'est pas encore recréé)
    archived_ids = {s["old_id"] for s in snaps}
    created: list[tuple[dict, Task]] = []
    guard = 0
    while pending and guard < 1000:
        guard += 1
        snap = pending.pop(0)
        parent_old = snap["old_parent_id"]
        if parent_old in archived_ids and parent_old not in id_map:
            pending.append(snap)
            continue
        parent_new = id_map.get(parent_old) if parent_old in archived_ids else None
        if parent_old and parent_old not in archived_ids:
            existing = db.get(Task, parent_old)
            parent_new = existing.id if existing and existing.project_id == project_id else None
        task = Task(project_id=project_id, category_id=category_for(snap), parent_task_id=parent_new,
                    **_load(Task, snap["row"], SKIP_TASK_COLS))
        db.add(task)
        db.flush()
        id_map[snap["old_id"]] = task.id
        created.append((snap, task))

    existing_user_ids = {u.id for u in db.query(User.id).all()}
    existing_vol_ids = {v.id for v in db.query(Volunteer.id).all()}
    for snap, task in created:
        for dep in snap["dependencies"]:
            target = id_map.get(dep["depends_on"])
            if target is None:
                other = db.get(Task, dep["depends_on"])
                target = other.id if other and other.project_id == project_id else None
            if target and target != task.id:
                db.add(TaskDependency(task_id=task.id, depends_on_task_id=target, lag_days=dep["lag_days"]))
        for dep in snap["dependents"]:
            if dep["task_id"] in archived_ids:
                continue
            other = db.get(Task, dep["task_id"])
            if other and other.project_id == project_id:
                db.add(TaskDependency(task_id=other.id, depends_on_task_id=task.id, lag_days=dep["lag_days"]))
        for uid in snap["responsibles"]:
            if uid in existing_user_ids:
                db.add(TaskResponsible(task_id=task.id, user_id=uid))
        for a in snap["assignments"]:
            if (a.get("user_id") and a["user_id"] not in existing_user_ids) or (a.get("volunteer_id") and a["volunteer_id"] not in existing_vol_ids):
                continue
            db.add(TaskAssignment(task_id=task.id, **_load(TaskAssignment, a, {"id", "task_id"})))
        for m in snap["chat"]:
            if m["row"]["user_id"] not in existing_user_ids:
                continue
            msg = ChatMessage(project_id=project_id, task_id=task.id, **_load(ChatMessage, m["row"], {"id", "task_id", "project_id"}))
            db.add(msg)
            db.flush()
            for mm in m["mentions"]:
                if mm["mentioned_user_id"] in existing_user_ids:
                    db.add(Mention(message_id=msg.id, **_load(Mention, mm, {"id", "message_id"})))
    name = item.name
    restored_cat = new_cat.id if new_cat is not None else None
    restored_tasks = [t.id for _, t in created]
    db.delete(item)
    db.commit()
    from app.services.scheduler import apply_schedule
    apply_schedule(db, project_id)
    return name, restored_cat, restored_tasks
