import re

from fastapi import APIRouter, Depends, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config import BASE_DIR
from app.database import SessionLocal, get_db
from app.models.chat import ChatMessage, Mention
from app.models.project import Project
from app.models.task import Task
from app.models.user import User
from app.services.auth import require_user
from app.services.connection_manager import manager
from app.services.current_project import get_current_project
from app.services.push import send_push_to_user

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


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


@router.websocket("/ws/chat/{project_id}")
async def chat_ws(websocket: WebSocket, project_id: int):
    user_id = websocket.session.get("user_id")
    if not user_id:
        await websocket.close(code=4401)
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
                if not project or not user:
                    continue
                message = ChatMessage(project_id=project_id, task_id=task_id, user_id=user_id, content=content)
                db.add(message)
                db.flush()

                team_members = db.query(User).all()
                mentioned_users = parse_mentions(content, [m for m in team_members if m.id != user_id])
                for mentioned in mentioned_users:
                    db.add(Mention(message_id=message.id, mentioned_user_id=mentioned.id))
                db.commit()
                db.refresh(message)

                payload = serialize_message(message)
                await manager.broadcast(project_id, {"type": "message", "message": payload})

                for mentioned in mentioned_users:
                    task_label = ""
                    if task_id:
                        task = db.get(Task, task_id)
                        task_label = f" (tâche : {task.name})" if task else ""
                    send_push_to_user(
                        db, mentioned.id,
                        title=f"{user.name} vous a mentionné(e)",
                        body=content[:120] + task_label,
                        url=f"/chat?task_id={task_id}" if task_id else "/chat",
                    )
            finally:
                db.close()
    except WebSocketDisconnect:
        manager.disconnect(project_id, websocket)
