from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import BASE_DIR
from app.database import get_db
from app.models.push import PushSubscription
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
    if not existing:
        db.add(PushSubscription(
            user_id=user.id,
            endpoint=payload.endpoint,
            p256dh=payload.keys.get("p256dh", ""),
            auth=payload.keys.get("auth", ""),
        ))
        db.commit()
    return {"ok": True}
