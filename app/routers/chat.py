import asyncio
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.templating import templates
from app.models.chat import ChannelRead, ChatMessage, Mention
from app.models.project import Project
from app.models.push import TaskMute
from app.models.task import Task
from app.models.user import User
from app.services.auth import require_member, require_user
from app.services.connection_manager import manager
from app.services.current_project import get_current_project
from app.services.push import send_push_many

router = APIRouter()


def serialize_message(m: ChatMessage) -> dict:
    return {
        "id": m.id,
        "task_id": m.task_id,
        "user_id": m.user_id,
        "author_name": m.author.name,
        "content": m.content,
        "created_at": m.created_at.isoformat(),
        "mentions": [mm.mentioned_user_id for mm in m.mentions],
    }


def parse_mentions(content: str, team_members: list[User]) -> list[User]:
    mentioned = []
    for member in team_members:
        pattern = r"@" + re.escape(member.name)
        if re.search(pattern, content, re.IGNORECASE):
            mentioned.append(member)
    return mentioned


@router.get("/chat", response_class=HTMLResponse)
def chat_page(
    request: Request,
    task_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    task = db.get(Task, task_id) if task_id else None
    users = db.query(User).order_by(User.name).all()
    return templates.TemplateResponse(
        "workspace/chat.html",
        {
            "request": request,
            "user": user,
            "current_project": project,
            "active_tab": "chat",
            "initial_task_id": task.id if task and task.project_id == project.id else None,
            "initial_task_name": task.name if task and task.project_id == project.id else None,
            "users": users,
        },
    )


@router.get("/api/chat/mentionable")
def mentionable(task_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(require_member)):
    """Personnes qu'on peut mentionner avec « @ » : d'abord celles de la tâche (responsables,
    assignés, bénévoles), puis les autres organisateurs. Un bénévole ne voit que les gens de sa tâche."""
    task = db.get(Task, task_id) if task_id else None
    people: list[dict] = []
    seen = {user.id}

    def add(u: User | None, hint: str):
        if u and u.id not in seen and not (u.email or "").endswith("@invalid.local"):
            seen.add(u.id)
            people.append({"id": u.id, "name": u.name, "hint": hint})

    if task:
        for r in task.responsibles:
            add(r.user, "Responsable")
        for a in task.assignments:
            if a.volunteer_id:
                add(db.query(User).filter(User.volunteer_id == a.volunteer_id).first(), "Bénévole de la tâche")
            else:
                add(a.user, "Assigné(e)")
    elif user.role == "volunteer":
        raise HTTPException(403)
    if user.role != "volunteer":
        for u in db.query(User).filter(User.role == "organizer").order_by(User.name).all():
            add(u, "Organisateur")
    return people


@router.get("/api/chat/messages")
def get_messages(
    task_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    q = db.query(ChatMessage).filter(ChatMessage.project_id == project.id, ChatMessage.task_id == task_id)
    messages = q.order_by(ChatMessage.created_at).all()
    return [serialize_message(m) for m in messages]


@router.get("/api/chat/channels")
def list_channels(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    """Liste des canaux existants (Général + un par tâche ayant déjà une
    conversation), avec un indicateur de non-lu par canal pour l'utilisateur
    connecté (nouveaux messages depuis sa dernière consultation)."""
    activity = (
        db.query(ChatMessage.task_id, func.max(ChatMessage.created_at).label("last_at"))
        .filter(ChatMessage.project_id == project.id)
        .group_by(ChatMessage.task_id)
        .all()
    )
    reads = {
        r.task_id: r.last_read_at
        for r in db.query(ChannelRead).filter(ChannelRead.user_id == user.id, ChannelRead.project_id == project.id).all()
    }

    channels = []
    has_general = False
    for task_id, last_at in activity:
        if task_id is None:
            has_general = True
        task = db.get(Task, task_id) if task_id else None
        last_read = reads.get(task_id)
        channels.append({
            "task_id": task_id,
            "task_name": task.name if task else None,
            "last_message_at": last_at.isoformat(),
            "unread": last_read is None or last_read < last_at,
        })
    if not has_general:
        channels.insert(0, {"task_id": None, "task_name": None, "last_message_at": None, "unread": False})

    general = next(c for c in channels if c["task_id"] is None)
    task_channels = sorted((c for c in channels if c["task_id"] is not None), key=lambda c: c["last_message_at"], reverse=True)
    return [general] + task_channels


class ChannelReadPayload(BaseModel):
    task_id: int | None = None


@router.post("/api/chat/channels/read")
def mark_channel_read(payload: ChannelReadPayload, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    existing = (
        db.query(ChannelRead)
        .filter(ChannelRead.user_id == user.id, ChannelRead.project_id == project.id, ChannelRead.task_id == payload.task_id)
        .first()
    )
    now = datetime.now(timezone.utc)
    if existing:
        existing.last_read_at = now
    else:
        db.add(ChannelRead(user_id=user.id, project_id=project.id, task_id=payload.task_id, last_read_at=now))
    db.commit()
    return {"ok": True}


@router.get("/api/chat/unread-mentions")
def unread_mentions(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    mentions = (
        db.query(Mention)
        .join(ChatMessage)
        .filter(Mention.mentioned_user_id == user.id, Mention.is_read == False, ChatMessage.project_id == project.id)  # noqa: E712
        .all()
    )
    result = []
    for mm in mentions:
        msg = mm.message
        task = db.get(Task, msg.task_id) if msg.task_id else None
        result.append({
            "mention_id": mm.id,
            "message_id": msg.id,
            "task_id": msg.task_id,
            "task_name": task.name if task else None,
            "author_name": msg.author.name,
            "content": msg.content,
            "created_at": msg.created_at.isoformat(),
        })
    return result


@router.post("/api/chat/mentions/{mention_id}/read")
def mark_mention_read(mention_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    mm = db.get(Mention, mention_id)
    if mm and mm.mentioned_user_id == user.id:
        mm.is_read = True
        db.commit()
    return {"ok": True}


async def publish_message(db, project: Project, author: User, task_id: int | None, content: str, silent: bool = False) -> None:
    """Enregistre un message, le diffuse (organisateurs du projet + bénévoles
    connectés à la tâche) et envoie les notifications. Utilisé par le chat des
    organisateurs ET par celui des bénévoles (qui ne peuvent écrire que dans
    les tâches qui leur sont affectées : vérifié avant l'appel)."""
    task = db.get(Task, task_id) if task_id else None
    message = ChatMessage(project_id=project.id, task_id=task_id, user_id=author.id, content=content)
    db.add(message)
    db.flush()

    if author.role == "volunteer" and task:
        # Un bénévole ne peut mentionner que les personnes de sa tâche.
        candidates = [r.user for r in task.responsibles]
        for a in task.assignments:
            if a.volunteer_id:
                u = db.query(User).filter(User.volunteer_id == a.volunteer_id).first()
                if u:
                    candidates.append(u)
            elif a.user:
                candidates.append(a.user)
    else:
        candidates = db.query(User).all()
    mentioned_users = parse_mentions(content, [m for m in candidates if m.id != author.id])
    for mentioned in mentioned_users:
        db.add(Mention(message_id=message.id, mentioned_user_id=mentioned.id))
    db.commit()
    db.refresh(message)

    await manager.broadcast(project.id, {"type": "message", "message": serialize_message(message)}, task_id=task_id)

    task_label = f" (tâche : {task.name})" if task else ""
    pushes: list[tuple[int, str, str, str]] = []
    notified = set()
    for mentioned in mentioned_users:
        notified.add(mentioned.id)
        link = f"/v/tache/{task_id}" if mentioned.role == "volunteer" and task_id else (f"/m/chat?task_id={task_id}" if task_id else "/m/chat")
        pushes.append((mentioned.id, f"{author.name} vous a mentionné(e)", content[:120] + task_label, link))

    # Messages d'une tâche : toutes les personnes concernées (responsables, organisateurs
    # et bénévoles affectés) sont prévenues, sauf l'auteur.
    if task and not silent:  # silent : l'appelant envoie déjà sa propre notification
        concerned = {r.user_id for r in task.responsibles}
        for a in task.assignments:
            if a.user_id:
                concerned.add(a.user_id)
            elif a.volunteer_id:
                vu = db.query(User).filter(User.volunteer_id == a.volunteer_id).first()
                if vu:
                    concerned.add(vu.id)
        concerned -= notified | {author.id}
        if concerned:
            concerned -= {m.user_id for m in db.query(TaskMute).filter(TaskMute.task_id == task.id, TaskMute.user_id.in_(concerned)).all()}
        for u in db.query(User).filter(User.id.in_(concerned)).all() if concerned else []:
            link = f"/v/tache/{task_id}" if u.role == "volunteer" else f"/m/chat?task_id={task_id}"
            pushes.append((u.id, f"{author.name} · {task.name}", content[:120], link))

    if pushes:
        asyncio.get_running_loop().run_in_executor(None, send_push_many, pushes)


@router.websocket("/ws/chat/{project_id}")
async def chat_ws(websocket: WebSocket, project_id: int):
    user_id = websocket.session.get("user_id")
    if not user_id:
        await websocket.close(code=4401)
        return
    check_db = SessionLocal()
    try:
        who = check_db.get(User, user_id)
        allowed = bool(who) and who.role != "volunteer"
    finally:
        check_db.close()
    if not allowed:  # les bénévoles ont leur propre canal, limité à leurs tâches
        await websocket.close(code=4403)
        return

    await manager.connect(project_id, websocket)
    try:
        while True:
            data = await websocket.receive_json()
            content = (data.get("content") or "").strip()
            task_id = data.get("task_id")
            if not content:
                continue

            db = SessionLocal()
            try:
                project = db.get(Project, project_id)
                user = db.get(User, user_id)
                if not project or not user or user.role == "volunteer":
                    continue
                await publish_message(db, project, user, task_id, content)
            finally:
                db.close()
    except WebSocketDisconnect:
        manager.disconnect(project_id, websocket)
