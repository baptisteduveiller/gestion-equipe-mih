import base64
import json

from py_vapid import Vapid
from pywebpush import webpush, WebPushException
from sqlalchemy.orm import Session

from app.config import PRIVACY_CONTACT_EMAIL, VAPID_PRIVATE_KEY_FILE, VAPID_PUBLIC_KEY_FILE
from app.models.push import PushSubscription

_vapid_instance: Vapid | None = None
# Les services de notification (Apple surtout) veulent une adresse de contact réelle.
_vapid_claims_sub = "mailto:" + (PRIVACY_CONTACT_EMAIL or "admin@example.com")


def _ensure_vapid() -> Vapid:
    global _vapid_instance
    if _vapid_instance is not None:
        return _vapid_instance
    if not VAPID_PRIVATE_KEY_FILE.exists():
        v = Vapid()
        v.generate_keys()
        v.save_key(str(VAPID_PRIVATE_KEY_FILE))
        VAPID_PUBLIC_KEY_FILE.write_text(_public_key_b64(v))
    _vapid_instance = Vapid.from_file(str(VAPID_PRIVATE_KEY_FILE))
    return _vapid_instance


def _public_key_b64(v: Vapid) -> str:
    numbers = v.public_key.public_numbers()
    x = numbers.x.to_bytes(32, "big")
    y = numbers.y.to_bytes(32, "big")
    raw = b"\x04" + x + y
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def get_vapid_public_key() -> str:
    _ensure_vapid()
    return VAPID_PUBLIC_KEY_FILE.read_text()


def send_push_to_user(db: Session, user_id: int, title: str, body: str, url: str = "/chat") -> None:
    vapid = _ensure_vapid()
    subs = db.query(PushSubscription).filter(PushSubscription.user_id == user_id).all()
    payload = json.dumps({"title": title, "body": body, "url": url})
    for sub in list(subs):
        try:
            webpush(
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                },
                data=payload,
                vapid_private_key=vapid.private_pem().decode(),
                vapid_claims={"sub": _vapid_claims_sub},
            )
        except WebPushException:
            db.delete(sub)
            db.commit()
        except Exception:
            pass


def send_push_many(items: list[tuple[int, str, str, str]]) -> None:
    """Envoie plusieurs notifications (user_id, titre, texte, lien) avec sa propre
    session ; à lancer dans un fil à part pour ne pas bloquer l'application."""
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        for user_id, title, body, url in items:
            try:
                send_push_to_user(db, user_id, title=title, body=body, url=url)
            except Exception:
                pass
    finally:
        db.close()
