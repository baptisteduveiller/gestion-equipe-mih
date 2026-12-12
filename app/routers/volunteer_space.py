"""Espace bénévole (smartphone) : mes créneaux, ma tâche, le chat de la tâche.

Règle de sécurité : un compte bénévole (User.role == "volunteer", lié à une
fiche Volunteer) ne voit QUE les tâches auxquelles il est affecté. Toute
requête sur une autre tâche répond 404, comme si elle n'existait pas.
"""

from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models.chat import ChannelRead, ChatMessage
from app.models.task import AvailabilityStatus, Task, TaskAssignment
from app.models.user import User
from app.models.volunteer import Volunteer
from app.routers.chat import publish_message, serialize_message
from app.services.activity_log import log_activity
from app.services.auth import require_volunteer
from app.services.push import send_push_many
from app.services.connection_manager import manager
from app.templating import templates

router = APIRouter()

DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
          "septembre", "octobre", "novembre", "décembre"]
MAX_MESSAGE_LENGTH = 2000


def fmt_date(d: date | None, short: bool = False) -> str:
    if not d:
        return "Date à confirmer"
    day = DAYS[d.weekday()]
    day = day[:3].capitalize() + "." if short else day.capitalize()
    return f"{day} {d.day} {MONTHS[d.month - 1]}"


def fmt_time(t: time | None) -> str:
    if not t:
        return ""
    return f"{t.hour}h" if t.minute == 0 else f"{t.hour}h{t.minute:02d}"


def shift_info(a: TaskAssignment) -> dict:
    """Créneau d'un bénévole sur une tâche (horaires personnalisés si définis)."""
    task = a.task
    start_t = a.custom_start_time or task.start_time
    end_t = a.custom_end_time or task.end_time
    hours = f"{fmt_time(start_t)} – {fmt_time(end_t)}" if start_t and end_t else (fmt_time(start_t) if start_t else "Toute la journée")
    if task.end_date and task.start_date and task.end_date != task.start_date:
        d1, d2 = task.start_date, task.end_date
        if (d1.year, d1.month) == (d2.year, d2.month):
            date_label = f"{DAYS[d1.weekday()][:3].capitalize()}. {d1.day} → {DAYS[d2.weekday()][:3].lower()}. {d2.day} {MONTHS[d2.month - 1]}"
        else:
            date_label = f"{fmt_date(d1, short=True)} → {fmt_date(d2, short=True)}"
    else:
        date_label = fmt_date(task.start_date)
    return {
        "task_id": task.id, "task_name": task.name, "date_label": date_label, "hours": hours,
        "start_date": task.start_date, "end_date": task.end_date or task.start_date,
        "start_time": start_t or time(0, 0), "status": a.availability_status.value,
        "responsibles": [r.user.name for r in task.responsibles],
    }


def my_assignments(db: Session, user: User) -> list[TaskAssignment]:
    return db.query(TaskAssignment).filter(TaskAssignment.volunteer_id == user.volunteer_id).all()


def my_assignment_for_task(db: Session, user: User, task_id: int) -> TaskAssignment:
    a = (
        db.query(TaskAssignment)
        .filter(TaskAssignment.volunteer_id == user.volunteer_id, TaskAssignment.task_id == task_id)
        .first()
    )
    if not a:
        raise HTTPException(404)
    return a


def _sort_key(s: dict):
    return (s["start_date"] is None, s["start_date"] or date.max, s["start_time"])


def _is_unread(db: Session, user: User, task: Task) -> bool:
    last = (
        db.query(ChatMessage.created_at)
        .filter(ChatMessage.task_id == task.id, ChatMessage.user_id != user.id)
        .order_by(ChatMessage.created_at.desc())
        .first()
    )
    if not last:
        return False
    read = (
        db.query(ChannelRead)
        .filter(ChannelRead.user_id == user.id, ChannelRead.task_id == task.id)
        .first()
    )
    return read is None or read.last_read_at < last[0]


def _page(request: Request, name: str, user: User, **ctx):
    first_name = (user.name or "").split(" ")[0] if user.name else ""
    return templates.TemplateResponse(name, {"request": request, "user": user, "first_name": first_name, **ctx})


@router.get("/v", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db), user: User = Depends(require_volunteer)):
    shifts = sorted((shift_info(a) for a in my_assignments(db, user)), key=_sort_key)
    today = date.today()
    upcoming = [s for s in shifts if s["status"] != "unavailable" and (s["end_date"] is None or s["end_date"] >= today)]
    next_shift = upcoming[0] if upcoming else None
    unread = False
    if next_shift:
        unread = _is_unread(db, user, db.get(Task, next_shift["task_id"]))
    pending = [s for s in upcoming if s["status"] == "to_confirm"]
    return _page(request, "volunteer/home.html", user, next_shift=next_shift, unread=unread,
                 shift_count=len(upcoming), pending_count=len(pending), active="home")


@router.get("/v/creneaux", response_class=HTMLResponse)
def shifts_page(request: Request, db: Session = Depends(get_db), user: User = Depends(require_volunteer)):
    shifts = sorted((shift_info(a) for a in my_assignments(db, user)), key=_sort_key)
    today = date.today()
    upcoming = [s for s in shifts if s["end_date"] is None or s["end_date"] >= today]
    past = [s for s in shifts if s["end_date"] is not None and s["end_date"] < today]
    return _page(request, "volunteer/shifts.html", user, upcoming=upcoming, past=past, active="shifts")


@router.get("/v/tache/{task_id}", response_class=HTMLResponse)
def task_page(task_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_volunteer)):
    mine = my_assignment_for_task(db, user, task_id)
    task = mine.task
    colleagues = []
    for a in task.assignments:
        if a.id == mine.id:
            continue
        if a.volunteer_id:
            v = db.get(Volunteer, a.volunteer_id)
            if v:
                colleagues.append({"name": v.name, "role": "Bénévole", "hours": shift_info(a)["hours"]})
        elif a.user:
            colleagues.append({"name": a.user.name, "role": "Organisation", "hours": shift_info(a)["hours"]})
    responsibles = [{"name": r.user.name, "phone": r.user.phone, "email": r.user.email} for r in task.responsibles]
    before = [d.depends_on_task.name for d in task.dependencies]
    after = [d.task.name for d in task.dependents]
    return _page(
        request, "volunteer/task.html", user, task=task, shift=shift_info(mine),
        colleagues=colleagues, responsibles=responsibles, before=before, after=after,
        parent_name=task.parent.name if task.parent else None, active="shifts",
    )


class ShiftResponse(BaseModel):
    status: str  # confirmed | unavailable
    note: str | None = None


@router.post("/api/v/tasks/{task_id}/response")
async def respond_to_shift(task_id: int, payload: ShiftResponse, db: Session = Depends(get_db), user: User = Depends(require_volunteer)):
    """Le bénévole confirme son créneau ou prévient qu'il ne peut pas ; les responsables en sont avertis."""
    if payload.status not in ("confirmed", "unavailable"):
        raise HTTPException(400, "Réponse invalide")
    a = my_assignment_for_task(db, user, task_id)
    task = a.task
    a.availability_status = AvailabilityStatus(payload.status)
    first = (user.name or "Un bénévole").split(" ")[0]
    note = (payload.note or "").strip()[:500] if payload.status == "unavailable" else ""
    log_activity(db, task.project_id, user.id, "assignment_status_updated",
                 f"{user.name} a " + ("confirmé sa présence" if payload.status == "confirmed" else "prévenu qu'il ne pouvait pas venir") + f" sur « {task.name} »",
                 link_type="task", link_id=task.id)
    db.commit()
    if note:  # le mot du bénévole arrive dans le chat de la tâche, sans doublon de notification
        await publish_message(db, task.project, user, task_id, f"🙏 Je ne peux pas être là. {note}", silent=True)
    when = shift_info(a)
    if payload.status == "confirmed":
        title, body = f"{first} sera là", f"{task.name} · {when['date_label']}"
    else:
        title, body = f"{first} ne peut pas venir", f"{task.name} · {when['date_label']}" + (f" — « {note[:80]} »" if note else "")
    targets = [r.user_id for r in task.responsibles] or [u.id for u in db.query(User).filter(User.role == "organizer").all()]
    send_push_many_async = [(uid, title, body, f"/m/chat?task_id={task_id}") for uid in targets]
    import asyncio
    asyncio.get_running_loop().run_in_executor(None, send_push_many, send_push_many_async)
    return {"status": a.availability_status.value}


@router.get("/api/v/tasks/{task_id}/messages")
def task_messages(task_id: int, db: Session = Depends(get_db), user: User = Depends(require_volunteer)):
    my_assignment_for_task(db, user, task_id)
    rows = db.query(ChatMessage).filter(ChatMessage.task_id == task_id).order_by(ChatMessage.created_at).all()
    return [serialize_message(m) for m in rows]


@router.post("/api/v/tasks/{task_id}/read")
def task_read(task_id: int, db: Session = Depends(get_db), user: User = Depends(require_volunteer)):
    a = my_assignment_for_task(db, user, task_id)
    now = datetime.now(timezone.utc)
    existing = db.query(ChannelRead).filter(ChannelRead.user_id == user.id, ChannelRead.task_id == task_id).first()
    if existing:
        existing.last_read_at = now
    else:
        db.add(ChannelRead(user_id=user.id, project_id=a.task.project_id, task_id=task_id, last_read_at=now))
    db.commit()
    return {"ok": True}


@router.websocket("/ws/v/task/{task_id}")
async def volunteer_task_ws(websocket: WebSocket, task_id: int):
    user_id = websocket.session.get("user_id")
    if not user_id:
        await websocket.close(code=4401)
        return

    def authorize():
        """Retourne (user, project) si ce bénévole est affecté à la tâche."""
        db = SessionLocal()
        try:
            user = db.get(User, user_id)
            if not user or user.role != "volunteer" or not user.volunteer_id:
                return None
            a = (
                db.query(TaskAssignment)
                .filter(TaskAssignment.volunteer_id == user.volunteer_id, TaskAssignment.task_id == task_id)
                .first()
            )
            return bool(a)
        finally:
            db.close()

    if not authorize():
        await websocket.close(code=4403)
        return

    await manager.connect_task(task_id, websocket)
    try:
        while True:
            data = await websocket.receive_json()
            content = (data.get("content") or "").strip()[:MAX_MESSAGE_LENGTH]
            if not content or not authorize():
                continue
            db = SessionLocal()
            try:
                user = db.get(User, user_id)
                task = db.get(Task, task_id)
                if user and task:
                    await publish_message(db, task.project, user, task_id, content)
            finally:
                db.close()
    except WebSocketDisconnect:
        manager.disconnect_task(task_id, websocket)
