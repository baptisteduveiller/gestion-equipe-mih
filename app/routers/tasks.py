from datetime import date, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.project import Project
from app.models.task import AnchorType, AvailabilityStatus, Category, Task, TaskAssignment, TaskDependency, TaskResponsible, TaskStatus
from app.models.user import User
from app.schemas import AssignmentCreate, AssignmentUpdate, CategoryCreate, CategoryUpdate, DependencyCreate, TaskCreate, TaskUpdate
from app.services.activity_log import log_activity
from app.services.assignment_flow import notify_assigned
from app.services.auth import require_user
from app.services import archive, drive
from app.services.current_project import get_current_project
from app.services.scheduler import compute_schedule
from app.services.serialize import serialize_category, serialize_task

router = APIRouter(prefix="/api")


def _project_tasks_and_deps(project: Project):
    tasks = list(project.tasks)
    deps: list[TaskDependency] = []
    for t in tasks:
        deps.extend(t.dependencies)
    return tasks, deps


def _recompute_and_diff(db: Session, project: Project, primary_task_id: int | None = None) -> dict:
    """Recalcule le planning en mémoire (déjà flush) et retourne les écarts
    par rapport aux dates actuellement stockées, sans committer.

    `primary_task_id` est la tâche que l'utilisateur vient d'éditer
    directement : son propre changement de date est attendu et ne doit pas
    déclencher l'alerte de cascade, seuls les AUTRES tâches impactées
    (effet domino) doivent apparaître dans le diff retourné.
    """
    tasks, deps = _project_tasks_and_deps(project)
    result = compute_schedule(tasks, deps, project.jour_j_date)
    diff = {}
    for t in tasks:
        if t.id == primary_task_id:
            continue
        if t.id in result.dates:
            new_start, new_end = result.dates[t.id]
            if t.start_date != new_start or t.end_date != new_end:
                delta = (new_end - t.end_date).days if t.end_date else None
                diff[t.id] = {
                    "task_id": t.id,
                    "name": t.name,
                    "old_start": t.start_date.isoformat() if t.start_date else None,
                    "old_end": t.end_date.isoformat() if t.end_date else None,
                    "new_start": new_start.isoformat(),
                    "new_end": new_end.isoformat(),
                    "delta_days": delta,
                }
    return {"diff": diff, "dates": result.dates, "at_risk": result.at_risk, "unresolved": result.unresolved}


def _apply_dates(tasks: list[Task], dates: dict):
    by_id = {t.id: t for t in tasks}
    for tid, (start, end) in dates.items():
        by_id[tid].start_date = start
        by_id[tid].end_date = end


_STATUS_LABELS_FR = {"todo": "à faire", "in_progress": "en cours", "done": "terminé"}


def _describe_task_update(data: dict, old_status: TaskStatus, old_progress: int) -> list[str]:
    """Construit une ou plusieurs phrases décrivant les changements notables
    d'une mise à jour de tâche, pour le journal d'activité."""
    messages = []
    if "status" in data and data["status"] != old_status:
        messages.append(
            f"a changé le statut ({_STATUS_LABELS_FR.get(old_status.value, old_status.value)} "
            f"→ {_STATUS_LABELS_FR.get(data['status'].value, data['status'].value)})"
        )
    if "progress_percent" in data and data["progress_percent"] != old_progress:
        messages.append(f"a mis à jour l'avancement ({old_progress}% → {data['progress_percent']}%)")
    if "cost_estimated" in data or "cost_actual" in data or "revenue_estimated" in data or "revenue_actual" in data:
        messages.append("a modifié un champ financier")
    if "duration_days" in data:
        messages.append(f"a changé la durée ({data['duration_days']} j)")
    if "name" in data:
        messages.append("a renommé la tâche")
    if not messages and data:
        messages.append("a modifié des informations")
    return messages


def _log_domino_cascade(db: Session, project: Project, user: User, diff: dict) -> None:
    for entry in diff.values():
        delta = entry.get("delta_days")
        delta_txt = f" ({'+' if delta and delta > 0 else ''}{delta} j)" if delta else ""
        log_activity(
            db, project.id, user.id, "task_shifted_domino",
            f"{user.name} : la tâche « {entry['name']} » a été décalée automatiquement "
            f"(effet domino) au {entry['new_start']} → {entry['new_end']}{delta_txt}",
            link_type="task", link_id=entry["task_id"],
        )


@router.get("/gantt-data")
def gantt_data(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    categories = [serialize_category(c) for c in project.categories]
    tasks = [serialize_task(t) for t in project.tasks]

    from app.services.critical_path import compute_critical_path
    all_tasks, all_deps = _project_tasks_and_deps(project)
    cp_result = compute_critical_path(all_tasks, all_deps)
    for t in tasks:
        t["is_critical"] = t["id"] in cp_result.critical_task_ids
        t["slack_days"] = cp_result.slack_days.get(t["id"])

    return {
        "project": {"id": project.id, "name": project.name, "jour_j_date": project.jour_j_date.isoformat()},
        "categories": categories,
        "tasks": tasks,
        "today": date.today().isoformat(),
    }


@router.post("/categories")
def create_category(payload: CategoryCreate, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    max_order = max([c.order_index for c in project.categories], default=-1)
    cat = Category(project_id=project.id, name=payload.name, order_index=max_order + 1)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    background.add_task(drive.sync_category_bg, cat.id)
    return serialize_category(cat)


@router.patch("/categories/{category_id}")
def update_category(category_id: int, payload: CategoryUpdate, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    cat = db.get(Category, category_id)
    if not cat or cat.project_id != project.id:
        raise HTTPException(404)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(cat, field, value)
    db.commit()
    if "name" in payload.model_fields_set and cat.drive_folder_id:
        background.add_task(drive.sync_category_bg, cat.id)
    return serialize_category(cat)


@router.delete("/categories/{category_id}")
def delete_category(category_id: int, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    cat = db.get(Category, category_id)
    if not cat or cat.project_id != project.id:
        raise HTTPException(404)
    log_activity(db, project.id, user.id, "category_deleted", f"{user.name} a archivé la catégorie « {cat.name} » (restaurable depuis les Archives)")
    folder_id = cat.drive_folder_id
    archive.archive_category(db, cat, user)
    db.commit()
    background.add_task(drive.move_folder_to_archives_bg, project.id, folder_id)
    return {"ok": True}


@router.post("/tasks")
def create_task(payload: TaskCreate, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    anchor = AnchorType(payload.anchor) if payload.anchor else None
    if not anchor and not payload.parent_task_id and not payload.start_date:
        # Tâche indépendante sans dépendance : date de début requise
        payload.start_date = date.today()

    siblings = [t for t in project.tasks if t.parent_task_id == payload.parent_task_id and t.category_id == payload.category_id]
    max_order = max([t.order_index for t in siblings], default=-1)

    task = Task(
        project_id=project.id,
        category_id=payload.category_id,
        parent_task_id=payload.parent_task_id,
        name=payload.name,
        duration_days=payload.duration_days,
        duration_unit=payload.duration_unit,
        is_milestone=payload.is_milestone,
        anchor=anchor,
        anchor_offset_days=payload.anchor_offset_days,
        start_date=payload.start_date,
        end_date=payload.end_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        order_index=max_order + 1,
    )
    db.add(task)
    db.flush()
    log_activity(
        db, project.id, user.id, "task_created",
        f"{user.name} a créé la tâche « {task.name} »",
        link_type="task", link_id=task.id,
    )
    db.commit()
    db.refresh(task)

    from app.services.scheduler import apply_schedule
    apply_schedule(db, project.id)
    db.refresh(task)
    background.add_task(drive.sync_task_bg, task.id)
    return serialize_task(task)


@router.get("/tasks/{task_id}")
def get_task(task_id: int, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    task = db.get(Task, task_id)
    if not task or task.project_id != project.id:
        raise HTTPException(404)
    return serialize_task(task)


@router.patch("/tasks/{task_id}")
def update_task(
    task_id: int,
    payload: TaskUpdate,
    background: BackgroundTasks,
    confirm: bool = Query(False),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    task = db.get(Task, task_id)
    if not task or task.project_id != project.id:
        raise HTTPException(404)

    old_status = task.status
    old_progress = task.progress_percent

    data = payload.model_dump(exclude_unset=True)
    responsible_ids = data.pop("responsible_user_ids", None)
    clear_dates = data.pop("clear_dates", False)

    schedule_affecting_fields = {"duration_days", "anchor", "anchor_offset_days", "start_date", "end_date"}
    touches_schedule = bool(schedule_affecting_fields & set(data.keys())) or clear_dates

    if "status" in data and data["status"]:
        data["status"] = TaskStatus(data["status"])
    if "anchor" in data:
        data["anchor"] = AnchorType(data["anchor"]) if data["anchor"] else None

    if clear_dates:
        task.start_date = None
        task.end_date = None

    for field, value in data.items():
        setattr(task, field, value)

    if responsible_ids is not None:
        task.responsibles.clear()
        db.flush()
        for uid in responsible_ids:
            db.add(TaskResponsible(task_id=task.id, user_id=uid))

    db.flush()

    log_messages = _describe_task_update(data, old_status, old_progress)
    for msg in log_messages:
        log_activity(db, project.id, user.id, "task_updated", f"{user.name} {msg} sur la tâche « {task.name} »", link_type="task", link_id=task.id)

    if touches_schedule:
        outcome = _recompute_and_diff(db, project, primary_task_id=task.id)
        if outcome["diff"] and not confirm:
            db.rollback()
            return {"requires_confirmation": True, "diff": list(outcome["diff"].values())}
        tasks, _ = _project_tasks_and_deps(project)
        _apply_dates(tasks, outcome["dates"])
        if outcome["diff"]:
            _log_domino_cascade(db, project, user, outcome["diff"])
        db.commit()
    else:
        db.commit()

    db.refresh(task)
    if task.drive_folder_id and {"name", "category_id", "parent_task_id"} & set(data.keys()):
        background.add_task(drive.sync_task_bg, task.id)
    return {"requires_confirmation": False, "task": serialize_task(task)}


@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    task = db.get(Task, task_id)
    if not task or task.project_id != project.id:
        raise HTTPException(404)
    task_name = task.name
    log_activity(db, project.id, user.id, "task_deleted", f"{user.name} a archivé la tâche « {task_name} » (restaurable depuis les Archives)")
    folder_id = task.drive_folder_id
    archive.archive_task(db, task, user)
    db.commit()
    background.add_task(drive.move_folder_to_archives_bg, project.id, folder_id)
    from app.services.scheduler import apply_schedule
    apply_schedule(db, project.id)
    return {"ok": True}


@router.post("/tasks/{task_id}/dependencies")
def add_dependency(
    task_id: int,
    payload: DependencyCreate,
    confirm: bool = Query(False),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    task = db.get(Task, task_id)
    predecessor = db.get(Task, payload.depends_on_task_id)
    if not task or not predecessor or task.project_id != project.id or predecessor.project_id != project.id:
        raise HTTPException(404)
    if task.id == predecessor.id:
        raise HTTPException(400, "Une tâche ne peut pas dépendre d'elle-même.")

    dep = TaskDependency(task_id=task.id, depends_on_task_id=predecessor.id, lag_days=payload.lag_days)
    db.add(dep)
    db.flush()
    log_activity(
        db, project.id, user.id, "dependency_added",
        f"{user.name} a ajouté une dépendance : « {task.name} » démarre après « {predecessor.name} » (délai {payload.lag_days} j)",
        link_type="task", link_id=task.id,
    )

    outcome = _recompute_and_diff(db, project, primary_task_id=task.id)
    if outcome["diff"] and not confirm:
        db.rollback()
        return {"requires_confirmation": True, "diff": list(outcome["diff"].values())}
    tasks, _ = _project_tasks_and_deps(project)
    _apply_dates(tasks, outcome["dates"])
    if outcome["diff"]:
        _log_domino_cascade(db, project, user, outcome["diff"])
    db.commit()
    return {"requires_confirmation": False, "task": serialize_task(task)}


@router.patch("/tasks/{task_id}/dependencies/{dep_id}")
def update_dependency(
    task_id: int,
    dep_id: int,
    payload: DependencyCreate,
    confirm: bool = Query(False),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    """Modifie le délai (lag positif / lead négatif) d'une dépendance existante."""
    task = db.get(Task, task_id)
    dep = db.get(TaskDependency, dep_id)
    if not task or not dep or dep.task_id != task_id or task.project_id != project.id:
        raise HTTPException(404)

    dep.lag_days = payload.lag_days
    db.flush()
    log_activity(
        db, project.id, user.id, "dependency_updated",
        f"{user.name} a modifié le délai de dépendance sur « {task.name} » ({payload.lag_days} j)",
        link_type="task", link_id=task.id,
    )

    outcome = _recompute_and_diff(db, project, primary_task_id=task.id)
    if outcome["diff"] and not confirm:
        db.rollback()
        return {"requires_confirmation": True, "diff": list(outcome["diff"].values())}
    tasks, _ = _project_tasks_and_deps(project)
    _apply_dates(tasks, outcome["dates"])
    if outcome["diff"]:
        _log_domino_cascade(db, project, user, outcome["diff"])
    db.commit()
    return {"requires_confirmation": False, "task": serialize_task(task)}


@router.delete("/tasks/{task_id}/dependencies/{dep_id}")
def remove_dependency(task_id: int, dep_id: int, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    dep = db.get(TaskDependency, dep_id)
    if not dep or dep.task_id != task_id:
        raise HTTPException(404)
    task = db.get(Task, task_id)
    log_activity(db, project.id, user.id, "dependency_removed", f"{user.name} a retiré une dépendance sur « {task.name} »", link_type="task", link_id=task_id)
    db.delete(dep)
    db.commit()
    from app.services.scheduler import apply_schedule
    apply_schedule(db, project.id)
    return {"ok": True}


@router.post("/tasks/{task_id}/move")
def move_task(
    task_id: int,
    new_start_date: date,
    confirm: bool = Query(False),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    """Glisser-déposer une barre : déplace une tâche dans le temps.
    - Tâche indépendante : la date de début est simplement modifiée.
    - Tâche ancrée au jour J : l'écart (anchor_offset_days) est recalculé.
    - Tâche dépendante d'une seule autre tâche : le délai (lag) est recalculé.
    """
    task = db.get(Task, task_id)
    if not task or task.project_id != project.id:
        raise HTTPException(404)

    if task.anchor == AnchorType.before_j:
        new_end = new_start_date + timedelta(days=task.duration_days)
        task.anchor_offset_days = (project.jour_j_date - new_end).days
    elif task.anchor == AnchorType.after_j:
        task.anchor_offset_days = (new_start_date - project.jour_j_date).days
    elif len(task.dependencies) == 1:
        dep = task.dependencies[0]
        predecessor = db.get(Task, dep.depends_on_task_id)
        if predecessor.end_date:
            dep.lag_days = (new_start_date - predecessor.end_date).days
    elif not task.dependencies:
        task.start_date = new_start_date
        task.end_date = new_start_date + timedelta(days=task.duration_days)
    else:
        raise HTTPException(400, "Cette tâche a plusieurs dépendances : modifiez-les individuellement.")

    db.flush()
    log_activity(db, project.id, user.id, "task_moved", f"{user.name} a déplacé la tâche « {task.name} » (glisser-déposer)", link_type="task", link_id=task.id)
    outcome = _recompute_and_diff(db, project, primary_task_id=task.id)
    if outcome["diff"] and not confirm:
        db.rollback()
        return {"requires_confirmation": True, "diff": list(outcome["diff"].values())}
    tasks, _ = _project_tasks_and_deps(project)
    _apply_dates(tasks, outcome["dates"])
    if outcome["diff"]:
        _log_domino_cascade(db, project, user, outcome["diff"])
    db.commit()
    return {"requires_confirmation": False, "task": serialize_task(task)}


@router.post("/tasks/{task_id}/assignments")
def add_assignment(task_id: int, payload: AssignmentCreate, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    task = db.get(Task, task_id)
    if not task or task.project_id != project.id:
        raise HTTPException(404)
    assignment = TaskAssignment(
        task_id=task.id,
        user_id=payload.user_id,
        volunteer_id=payload.volunteer_id,
        custom_start_time=payload.custom_start_time,
        custom_end_time=payload.custom_end_time,
    )
    db.add(assignment)
    db.flush()
    person_name = assignment.user.name if assignment.user else assignment.volunteer.name
    log_activity(db, project.id, user.id, "assignment_added", f"{user.name} a assigné {person_name} sur la tâche « {task.name} »", link_type="task", link_id=task.id)
    db.commit()
    if assignment.volunteer_id:
        background.add_task(notify_assigned, assignment.id)
    return serialize_task(task)


@router.patch("/assignments/{assignment_id}")
def update_assignment(assignment_id: int, payload: AssignmentUpdate, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    assignment = db.get(TaskAssignment, assignment_id)
    if not assignment:
        raise HTTPException(404)
    data = payload.model_dump(exclude_unset=True)
    if "availability_status" in data and data["availability_status"]:
        data["availability_status"] = AvailabilityStatus(data["availability_status"])
    for field, value in data.items():
        setattr(assignment, field, value)
    db.flush()
    if "availability_status" in data:
        person_name = assignment.user.name if assignment.user else assignment.volunteer.name
        status_label = {"to_confirm": "à confirmer", "confirmed": "confirmé", "unavailable": "indisponible"}.get(data["availability_status"].value, data["availability_status"].value)
        log_activity(
            db, project.id, user.id, "assignment_status_updated",
            f"{user.name} a mis à jour la disponibilité de {person_name} ({status_label}) sur « {assignment.task.name} »",
            link_type="task", link_id=assignment.task_id,
        )
    db.commit()
    return serialize_task(assignment.task)


@router.delete("/assignments/{assignment_id}")
def delete_assignment(assignment_id: int, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    assignment = db.get(TaskAssignment, assignment_id)
    if not assignment:
        raise HTTPException(404)
    task = assignment.task
    person_name = assignment.user.name if assignment.user else assignment.volunteer.name
    log_activity(db, project.id, user.id, "assignment_removed", f"{user.name} a retiré {person_name} de la tâche « {task.name} »", link_type="task", link_id=task.id)
    db.delete(assignment)
    db.commit()
    return serialize_task(task)


@router.get("/conflicts")
def detect_conflicts(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    """Détecte les personnes assignées à deux tâches qui se chevauchent dans le temps."""
    conflicts = []
    person_slots: dict[tuple, list] = {}
    for task in project.tasks:
        if not task.start_date or not task.end_date:
            continue
        for a in task.assignments:
            key = ("user", a.user_id) if a.user_id else ("volunteer", a.volunteer_id)
            person_slots.setdefault(key, []).append((task, a))

    for key, slots in person_slots.items():
        for i in range(len(slots)):
            for j in range(i + 1, len(slots)):
                t1, a1 = slots[i]
                t2, a2 = slots[j]
                if t1.start_date < t2.end_date and t2.start_date < t1.end_date:
                    name = a1.user.name if a1.user else a1.volunteer.name
                    conflicts.append({
                        "person": name,
                        "task1": {"id": t1.id, "name": t1.name},
                        "task2": {"id": t2.id, "name": t2.name},
                    })
    return {"conflicts": conflicts}
