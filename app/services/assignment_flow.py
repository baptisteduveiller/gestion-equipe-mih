"""Acceptation des créneaux par les bénévoles.

- Quand un bénévole est assigné à une tâche, il reçoit une notification « Ça te va ? ».
- Quand le créneau d'une tâche (dates, horaires) ou son horaire personnalisé change, sa réponse
  repasse à « À confirmer » et il en est averti. Détecté automatiquement, d'où que vienne le changement.
- Les organisateurs assignés restent gérés à la main : rien ne change pour eux.
"""

import threading

from sqlalchemy import event
from sqlalchemy.orm import Session, object_session
from sqlalchemy.orm.attributes import NO_VALUE

from app.models.task import AvailabilityStatus, Task, TaskAssignment
from app.models.user import User
from app.services.push import send_push_many

_KEY = "slot_changes"   # (type, id) des créneaux réellement modifiés, à notifier après l'enregistrement
_ORIG = "slot_orig"     # créneau d'origine, noté au premier changement de la session


def _task_slot(t: Task) -> tuple:
    return (t.start_date, t.end_date, t.start_time, t.end_time)


def _assign_slot(a: TaskAssignment) -> tuple:
    return (a.custom_start_time, a.custom_end_time)


def _remember(session: Session | None, kind: str, target) -> None:
    """Note le créneau d'origine (avant toute modification de cette session)."""
    if session is None or target.id is None:
        return
    with session.no_autoflush:
        session.info.setdefault(_ORIG, {}).setdefault(
            (kind, target.id), _task_slot(target) if kind == "task" else _assign_slot(target))


def _watch_task(target: Task, value, oldvalue, initiator) -> None:
    if oldvalue is not NO_VALUE and oldvalue != value:
        _remember(object_session(target), "task", target)


def _watch_assignment(target: TaskAssignment, value, oldvalue, initiator) -> None:
    if oldvalue is not NO_VALUE and oldvalue != value and target.volunteer_id:
        _remember(object_session(target), "assign", target)


for _attr in (Task.start_date, Task.end_date, Task.start_time, Task.end_time):
    event.listen(_attr, "set", _watch_task, active_history=True)
for _attr in (TaskAssignment.custom_start_time, TaskAssignment.custom_end_time):
    event.listen(_attr, "set", _watch_assignment, active_history=True)


@event.listens_for(Session, "before_commit")
def _before_commit(session: Session) -> None:
    """À l'enregistrement : si le créneau a VRAIMENT changé (le planning peut recalculer puis revenir
    à la valeur d'origine), les bénévoles concernés repassent à « À confirmer »."""
    originals = session.info.pop(_ORIG, None)
    if not originals:
        return
    for (kind, ident), orig in originals.items():
        if kind == "task":
            task = session.get(Task, ident)
            if task is None or _task_slot(task) == orig:
                continue
            targets = [a for a in task.assignments if a.volunteer_id]
        else:
            a = session.get(TaskAssignment, ident)
            if a is None or _assign_slot(a) == orig:
                continue
            targets = [a]
        for a in targets:
            a.availability_status = AvailabilityStatus.to_confirm
        if targets:
            session.info.setdefault(_KEY, set()).add((kind, ident))


@event.listens_for(Session, "after_commit")
def _after_commit(session: Session) -> None:
    changes = session.info.pop(_KEY, None)
    if changes:
        threading.Thread(target=notify_slot_changes, args=(changes,), daemon=True).start()


@event.listens_for(Session, "after_rollback")
def _after_rollback(session: Session) -> None:
    session.info.pop(_KEY, None)
    session.info.pop(_ORIG, None)


def _volunteer_user(db: Session, volunteer_id: int | None) -> User | None:
    return db.query(User).filter(User.volunteer_id == volunteer_id).first() if volunteer_id else None


def _slot_text(a: TaskAssignment) -> str:
    from app.routers.volunteer_space import shift_info
    s = shift_info(a)
    return f"{s['date_label']}" + (f" · {s['hours']}" if s["hours"] != "Toute la journée" else "")


def notify_slot_changes(changes: set) -> None:
    """Prévient les bénévoles concernés que leur créneau a changé (fil à part, session propre)."""
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        assignments: dict[int, TaskAssignment] = {}
        for kind, ident in changes:
            if kind == "task":
                for a in db.query(TaskAssignment).filter(TaskAssignment.task_id == ident, TaskAssignment.volunteer_id.isnot(None)).all():
                    assignments[a.id] = a
            else:
                a = db.get(TaskAssignment, ident)
                if a:
                    assignments[a.id] = a
        items = []
        for a in assignments.values():
            u = _volunteer_user(db, a.volunteer_id)
            if u:
                items.append((u.id, "Le créneau a changé", f"{a.task.name} : {_slot_text(a)}. Ça te va toujours ?", f"/v/tache/{a.task_id}"))
    finally:
        db.close()
    if items:
        send_push_many(items)


def notify_assigned(assignment_id: int) -> None:
    """Notification « Ça te va ? » à la création d'une assignation de bénévole."""
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        a = db.get(TaskAssignment, assignment_id)
        u = _volunteer_user(db, a.volunteer_id) if a else None
        if not u:
            return
        item = (u.id, "Une tâche pour toi", f"{a.task.name} : {_slot_text(a)}. Ça te va ?", f"/v/tache/{a.task_id}")
    finally:
        db.close()
    send_push_many([item])
