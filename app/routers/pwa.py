from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import BASE_DIR
from app.database import get_db
from app.models.push import PushSubscription, TaskMute
from app.models.task import Task
from app.models.user import User
from app.services.auth import require_member
from app.services.push import get_vapid_public_key

router = APIRouter()


@router.get("/manifest.json")
def manifest():
    return JSONResponse({
        "id": "/app",
        "name": "Gestion de projets d'équipe",
        "short_name": "Équipe",
        "start_url": "/app",
        "scope": "/",
        "display": "standalone",
        "background_color": "#f4f6f9",
        "theme_color": "#2563eb",
        "icons": [
            # Pas de purpose "maskable" ici : l'icône MIH remplit tout le
            # cadre sans marge de sécurité, la déclarer maskable ferait
            # rogner le logo par le masque adaptatif d'Android.
            {"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        ],
    })


@router.get("/service-worker.js")
def service_worker():
    return FileResponse(str(BASE_DIR / "app" / "static" / "service-worker.js"), media_type="application/javascript")


@router.get("/api/push/vapid-public-key")
def vapid_public_key():
    return {"publicKey": get_vapid_public_key()}


class PushSubscribePayload(BaseModel):
    endpoint: str
    keys: dict


@router.post("/api/push/subscribe")
def subscribe(payload: PushSubscribePayload, db: Session = Depends(get_db), user: User = Depends(require_member)):
    existing = db.query(PushSubscription).filter(PushSubscription.endpoint == payload.endpoint).first()
    if existing:
        # Même téléphone, autre personne connectée : les notifications suivent la personne connectée.
        existing.user_id = user.id
        existing.p256dh = payload.keys.get("p256dh", existing.p256dh)
        existing.auth = payload.keys.get("auth", existing.auth)
    else:
        db.add(PushSubscription(
            user_id=user.id,
            endpoint=payload.endpoint,
            p256dh=payload.keys.get("p256dh", ""),
            auth=payload.keys.get("auth", ""),
        ))
    db.commit()
    return {"ok": True}


class PushUnsubscribePayload(BaseModel):
    endpoint: str


@router.post("/api/push/unsubscribe")
def unsubscribe(payload: PushUnsubscribePayload, db: Session = Depends(get_db), user: User = Depends(require_member)):
    db.query(PushSubscription).filter(
        PushSubscription.endpoint == payload.endpoint, PushSubscription.user_id == user.id
    ).delete()
    db.commit()
    return {"ok": True}


@router.get("/api/push/muted")
def muted_tasks(db: Session = Depends(get_db), user: User = Depends(require_member)):
    return {"task_ids": [m.task_id for m in db.query(TaskMute).filter(TaskMute.user_id == user.id).all()]}


class MutePayload(BaseModel):
    task_id: int
    muted: bool


@router.post("/api/push/mute")
def mute_task(payload: MutePayload, db: Session = Depends(get_db), user: User = Depends(require_member)):
    if not db.get(Task, payload.task_id):
        raise HTTPException(404, "Tâche introuvable")
    rows = db.query(TaskMute).filter(TaskMute.user_id == user.id, TaskMute.task_id == payload.task_id)
    if payload.muted:
        if not rows.first():
            db.add(TaskMute(user_id=user.id, task_id=payload.task_id))
    else:
        rows.delete()
    db.commit()
    return {"task_id": payload.task_id, "muted": payload.muted}
