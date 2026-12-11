import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.config import OPEN_REGISTRATION, SECRET_KEY
from app.database import get_db
from app.templating import templates
from app.models.user import User
from app.models.volunteer import Volunteer
from app.services.auth import hash_password, require_admin, require_user, verify_password
from app.services.mailer import MailError, mail_enabled, send_code_mail

router = APIRouter()

MIN_PASSWORD_LENGTH = 8
LINK_VALIDITY = timedelta(hours=48)
# Code de confirmation reçu par e-mail
CODE_VALIDITY = timedelta(minutes=10)
CODE_COOLDOWN = timedelta(seconds=60)  # délai minimum entre deux envois à la même adresse
MAX_CODE_ATTEMPTS = 5
# Après confirmation du code, le lien pour choisir le mot de passe est court
CONFIRMED_LINK_VALIDITY = timedelta(minutes=30)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _issue_link(user: User, validity: timedelta = LINK_VALIDITY) -> str:
    """Génère un lien à usage unique (remplace le précédent) et retourne le
    chemin à communiquer à la personne. Seul le hash du jeton est stocké."""
    token = secrets.token_urlsafe(32)
    user.reset_token_hash = _hash_token(token)
    user.reset_token_expires = _utcnow() + validity
    return f"/set-password/{token}"


def _user_for_token(db: Session, token: str) -> User | None:
    user = db.query(User).filter(User.reset_token_hash == _hash_token(token)).first()
    if user and user.reset_token_expires and user.reset_token_expires > _utcnow():
        return user
    return None


def _render_members(request: Request, db: Session, admin: User, *, error: str | None = None,
                    invite_user: User | None = None, invite_path: str | None = None, status_code: int = 200):
    users = db.query(User).order_by(User.name).all()
    return templates.TemplateResponse(
        "members.html",
        {
            "request": request, "users": users, "current_user": admin, "user": admin, "error": error,
            "invite_user": invite_user, "invite_path": invite_path,
            "link_hours": int(LINK_VALIDITY.total_seconds() // 3600),
        },
        status_code=status_code,
    )


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, next: str = "/app"):
    return templates.TemplateResponse(
        "login.html", {"request": request, "error": None, "next": next}
    )


def _home_for(user: User, next_url: str | None = None) -> str:
    """Page d'arrivée après connexion : l'espace bénévole pour un bénévole,
    sinon la page demandée (adresse interne uniquement) ou /app."""
    if user.role == "volunteer":
        return "/v"
    if next_url and next_url.startswith("/") and not next_url.startswith("//"):
        return next_url
    return "/app"


def _find_or_create_account(db: Session, email: str) -> User | None:
    """Compte à qui envoyer le code : un compte existant, ou — pour un
    bénévole dont l'adresse figure sur une fiche bénévole — son compte
    bénévole, créé à ce moment (sans mot de passe utilisable)."""
    user = db.query(User).filter(User.email == email).first()
    if user:
        return user
    volunteer = db.query(Volunteer).filter(func.lower(Volunteer.email) == email).first()
    if not volunteer:
        return None
    user = User(
        name=volunteer.name, email=email, phone=volunteer.phone, role="volunteer",
        volunteer_id=volunteer.id, password_hash=hash_password(secrets.token_urlsafe(32)),
    )
    db.add(user)
    db.flush()
    return user


def _hash_code(user: User, code: str) -> str:
    """HMAC du code (lié à l'utilisateur et à la clé secrète) : un code à 6
    chiffres serait trivial à retrouver depuis un simple SHA-256."""
    return hmac.new(SECRET_KEY.encode(), f"{user.id}:{code}".encode(), hashlib.sha256).hexdigest()


def _render_access(request: Request, *, step: str, email: str = "", error: str | None = None,
                   info: str | None = None, status_code: int = 200):
    return templates.TemplateResponse(
        "access.html",
        {"request": request, "step": step, "email": email, "error": error, "info": info,
         "minutes": int(CODE_VALIDITY.total_seconds() // 60)},
        status_code=status_code,
    )


@router.get("/forgot-password", response_class=HTMLResponse)
def forgot_password_page(request: Request):
    """Page unique « première connexion ou mot de passe oublié » : un compte
    sans mot de passe choisi suit exactement le même parcours."""
    return _render_access(request, step="email")


@router.get("/first-login")
def first_login_redirect():
    return RedirectResponse(url="/forgot-password", status_code=303)


@router.post("/access/request")
def access_request(
    request: Request,
    email: str = Form(...),
    db: Session = Depends(get_db),
):
    """Envoie un code de confirmation à l'adresse si elle est enregistrée.
    La réponse est identique que l'adresse existe ou non, pour ne pas révéler
    qui figure dans la base."""
    email_norm = email.strip().lower()
    info = f"Si cette adresse est enregistrée, un code à 6 chiffres vient de t'être envoyé (valable {int(CODE_VALIDITY.total_seconds() // 60)} minutes)."
    if not mail_enabled():
        return _render_access(
            request, step="email", email=email_norm, status_code=503,
            error="L'envoi de codes par e-mail n'est pas encore activé. Demande à un administrateur de t'envoyer un lien de connexion.",
        )
    user = _find_or_create_account(db, email_norm)
    if user:
        issued_at = user.login_code_expires - CODE_VALIDITY if user.login_code_expires else None
        recently_sent = issued_at and (_utcnow() - issued_at) < CODE_COOLDOWN
        if not recently_sent:
            code = f"{secrets.randbelow(1_000_000):06d}"
            user.login_code_hash = _hash_code(user, code)
            user.login_code_expires = _utcnow() + CODE_VALIDITY
            user.login_code_attempts = 0
            db.commit()
            try:
                send_code_mail(user.email, user.name, code, int(CODE_VALIDITY.total_seconds() // 60))
            except MailError:
                return _render_access(
                    request, step="email", email=email_norm, status_code=502,
                    error="Impossible d'envoyer le mail pour le moment. Réessaie plus tard ou demande un lien à un administrateur.",
                )
    return _render_access(request, step="code", email=email_norm, info=info)


@router.post("/access/verify")
def access_verify(
    request: Request,
    email: str = Form(...),
    code: str = Form(...),
    db: Session = Depends(get_db),
):
    email_norm = email.strip().lower()
    code = "".join(ch for ch in code if ch.isdigit())
    user = db.query(User).filter(User.email == email_norm).first()
    valid = False
    if user and user.login_code_hash and user.login_code_expires and user.login_code_expires > _utcnow() \
            and (user.login_code_attempts or 0) < MAX_CODE_ATTEMPTS:
        if hmac.compare_digest(user.login_code_hash, _hash_code(user, code)):
            valid = True
        else:
            user.login_code_attempts = (user.login_code_attempts or 0) + 1
            db.commit()
    if not valid:
        return _render_access(
            request, step="code", email=email_norm, status_code=400,
            error="Code incorrect ou expiré. Vérifie le code, ou redemande-en un nouveau.",
        )
    # Adresse confirmée : le code est consommé et la personne choisit son mot de passe.
    user.login_code_hash = None
    user.login_code_expires = None
    user.login_code_attempts = 0
    path = _issue_link(user, CONFIRMED_LINK_VALIDITY)
    db.commit()
    return RedirectResponse(url=path, status_code=303)


@router.post("/login")
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    next: str = Form("/app"),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == email.strip().lower()).first()
    if not user or not verify_password(password, user.password_hash):
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Email ou mot de passe incorrect.", "next": next},
            status_code=400,
        )
    request.session["user_id"] = user.id
    return RedirectResponse(url=_home_for(user, next), status_code=303)


def _registration_closed(db: Session) -> bool:
    return not OPEN_REGISTRATION and db.query(User).count() > 0


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request, db: Session = Depends(get_db)):
    if _registration_closed(db):
        return RedirectResponse(url="/login", status_code=303)
    return templates.TemplateResponse("register.html", {"request": request, "error": None})


@router.post("/register")
def register_submit(
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    if _registration_closed(db):
        return RedirectResponse(url="/login", status_code=303)
    email_norm = email.strip().lower()
    if db.query(User).filter(User.email == email_norm).first():
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "Un compte existe déjà avec cet email."},
            status_code=400,
        )
    is_first_user = db.query(User).count() == 0
    user = User(
        name=name.strip(),
        email=email_norm,
        password_hash=hash_password(password),
        is_admin=is_first_user,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    request.session["user_id"] = user.id
    return RedirectResponse(url="/app", status_code=303)


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)


@router.get("/members", response_class=HTMLResponse)
def members_page(request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin), error: str | None = None):
    return _render_members(request, db, admin, error=error)


@router.post("/members")
def add_member(
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    is_admin: bool = Form(False),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Crée un compte SANS mot de passe connu de l'administrateur : un mot
    de passe aléatoire inutilisable est posé, et un lien d'activation est
    généré pour que la personne choisisse elle-même le sien."""
    email_norm = email.strip().lower()
    if db.query(User).filter(User.email == email_norm).first():
        return _render_members(request, db, admin, error="Un compte existe déjà avec cet email.", status_code=400)
    user = User(
        name=name.strip(),
        email=email_norm,
        password_hash=hash_password(secrets.token_urlsafe(32)),
        is_admin=is_admin,
    )
    db.add(user)
    path = _issue_link(user)
    db.commit()
    return _render_members(request, db, admin, invite_user=user, invite_path=path)


@router.post("/members/{user_id}/reset-link")
def member_reset_link(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Génère un nouveau lien à usage unique (activation d'un nouveau compte
    ou mot de passe perdu). L'administrateur ne voit ni ne choisit jamais le
    mot de passe : la personne le choisit elle-même via le lien."""
    user = db.get(User, user_id)
    if not user:
        return RedirectResponse(url="/members", status_code=303)
    path = _issue_link(user)
    db.commit()
    return _render_members(request, db, admin, invite_user=user, invite_path=path)


@router.get("/set-password/{token}", response_class=HTMLResponse)
def set_password_page(token: str, request: Request, db: Session = Depends(get_db)):
    user = _user_for_token(db, token)
    if not user:
        return templates.TemplateResponse(
            "set_password.html", {"request": request, "invalid": True, "error": None, "min_len": MIN_PASSWORD_LENGTH},
            status_code=400,
        )
    return templates.TemplateResponse(
        "set_password.html",
        {"request": request, "invalid": False, "name": user.name, "email": user.email, "error": None, "min_len": MIN_PASSWORD_LENGTH},
    )


@router.post("/set-password/{token}")
def set_password_submit(
    token: str,
    request: Request,
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = _user_for_token(db, token)
    if not user:
        return templates.TemplateResponse(
            "set_password.html", {"request": request, "invalid": True, "error": None, "min_len": MIN_PASSWORD_LENGTH},
            status_code=400,
        )
    error = None
    if new_password != confirm_password:
        error = "Les deux mots de passe ne correspondent pas."
    elif len(new_password) < MIN_PASSWORD_LENGTH:
        error = f"Le mot de passe doit faire au moins {MIN_PASSWORD_LENGTH} caractères."
    if error:
        return templates.TemplateResponse(
            "set_password.html",
            {"request": request, "invalid": False, "name": user.name, "email": user.email, "error": error, "min_len": MIN_PASSWORD_LENGTH},
            status_code=400,
        )
    user.password_hash = hash_password(new_password)
    user.reset_token_hash = None
    user.reset_token_expires = None
    db.commit()
    request.session["user_id"] = user.id
    return RedirectResponse(url=_home_for(user), status_code=303)


@router.post("/members/{user_id}/edit")
def edit_member(
    user_id: int,
    name: str = Form(...),
    email: str = Form(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Permet à un administrateur de corriger le nom et l'email d'un membre
    (ex: remplacer une adresse d'exemple par la vraie). Le mot de passe ne
    se gère jamais ici : voir le lien généré par `member_reset_link`."""
    user = db.get(User, user_id)
    if not user:
        return RedirectResponse(url="/members", status_code=303)

    email_norm = email.strip().lower()
    existing = db.query(User).filter(User.email == email_norm, User.id != user_id).first()
    if existing:
        return RedirectResponse(url="/members?error=" + _email_taken_error(), status_code=303)

    user.name = name.strip()
    user.email = email_norm
    db.commit()
    return RedirectResponse(url="/members", status_code=303)


def _email_taken_error() -> str:
    from urllib.parse import quote
    return quote("Cet email est déjà utilisé par un autre compte.")


@router.get("/account/password", response_class=HTMLResponse)
def account_password_page(request: Request, user: User = Depends(require_user), error: str | None = None, success: bool = False):
    return templates.TemplateResponse(
        "account_password.html", {"request": request, "user": user, "error": error, "success": success}
    )


@router.post("/account/password")
def account_password_submit(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    if not verify_password(current_password, user.password_hash):
        return templates.TemplateResponse(
            "account_password.html",
            {"request": request, "user": user, "error": "Mot de passe actuel incorrect.", "success": False},
            status_code=400,
        )
    if new_password != confirm_password:
        return templates.TemplateResponse(
            "account_password.html",
            {"request": request, "user": user, "error": "Les deux mots de passe ne correspondent pas.", "success": False},
            status_code=400,
        )
    if len(new_password) < MIN_PASSWORD_LENGTH:
        return templates.TemplateResponse(
            "account_password.html",
            {"request": request, "user": user, "error": f"Le nouveau mot de passe doit faire au moins {MIN_PASSWORD_LENGTH} caractères.", "success": False},
            status_code=400,
        )
    user.password_hash = hash_password(new_password)
    user.reset_token_hash = None
    user.reset_token_expires = None
    db.commit()
    return templates.TemplateResponse(
        "account_password.html", {"request": request, "user": user, "error": None, "success": True}
    )


@router.post("/members/{user_id}/toggle-admin")
def toggle_admin(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = db.get(User, user_id)
    if not user:
        return RedirectResponse(url="/members", status_code=303)

    if user.is_admin and user.is_protected:
        return RedirectResponse(url="/members?error=" + _protected_account_error(), status_code=303)

    if user.is_admin:
        # Retrait d'admin : vérification ET mise à jour dans une seule
        # requête SQL atomique, pour ne jamais pouvoir tomber à zéro
        # administrateur même en cas de double-clic ou de requêtes
        # quasi simultanées (un bug de ce type est survenu en production :
        # la vérification et l'écriture se faisaient avant en deux étapes
        # séparées, laissant une fenêtre de course entre les deux).
        result = db.execute(
            text(
                "UPDATE users SET is_admin = 0 WHERE id = :uid AND is_admin = 1 "
                "AND (SELECT COUNT(*) FROM users WHERE is_admin = 1) > 1"
            ),
            {"uid": user_id},
        )
        db.commit()
        if result.rowcount == 0:
            return RedirectResponse(url="/members?error=" + _last_admin_error(), status_code=303)
    else:
        user.is_admin = True
        db.commit()
    return RedirectResponse(url="/members", status_code=303)


def _last_admin_error() -> str:
    from urllib.parse import quote
    return quote("Impossible de retirer le rôle administrateur : il doit toujours rester au moins un administrateur. Désignez d'abord un autre administrateur.")


def _protected_account_error() -> str:
    from urllib.parse import quote
    return quote("Ce compte est protégé : son rôle administrateur ne peut pas être retiré ni le compte supprimé.")


@router.post("/members/{user_id}/delete")
def delete_member(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = db.get(User, user_id)
    if not user or user.id == admin.id:
        return RedirectResponse(url="/members", status_code=303)

    if user.is_protected:
        return RedirectResponse(url="/members?error=" + _protected_account_error(), status_code=303)

    if user.is_admin:
        # Même garde-fou atomique que pour le retrait d'admin : on ne
        # supprime que si au moins un AUTRE administrateur existera après.
        remaining_admins = db.execute(
            text("SELECT COUNT(*) FROM users WHERE is_admin = 1 AND id != :uid"),
            {"uid": user_id},
        ).scalar()
        if remaining_admins == 0:
            return RedirectResponse(url="/members?error=" + _last_admin_error(), status_code=303)

    db.delete(user)
    db.commit()
    return RedirectResponse(url="/members", status_code=303)
