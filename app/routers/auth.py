from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.templating import templates
from app.models.user import User
from app.services.auth import hash_password, require_admin, require_user, verify_password

router = APIRouter()


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, next: str = "/app"):
    return templates.TemplateResponse(
        "login.html", {"request": request, "error": None, "next": next}
    )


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
    return RedirectResponse(url=next or "/app", status_code=303)


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    return templates.TemplateResponse("register.html", {"request": request, "error": None})


@router.post("/register")
def register_submit(
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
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
    users = db.query(User).order_by(User.name).all()
    return templates.TemplateResponse(
        "members.html", {"request": request, "users": users, "current_user": admin, "user": admin, "error": error}
    )


@router.post("/members")
def add_member(
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    is_admin: bool = Form(False),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    email_norm = email.strip().lower()
    if not db.query(User).filter(User.email == email_norm).first():
        user = User(
            name=name.strip(),
            email=email_norm,
            password_hash=hash_password(password),
            is_admin=is_admin,
        )
        db.add(user)
        db.commit()
    return RedirectResponse(url="/members", status_code=303)


@router.post("/members/{user_id}/edit")
def edit_member(
    user_id: int,
    name: str = Form(...),
    email: str = Form(...),
    new_password: str = Form(""),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Permet à un administrateur de corriger l'email d'un membre (ex:
    remplacer une adresse d'exemple par la vraie) et/ou de lui définir un
    nouveau mot de passe initial, qu'il communique lui-même à la personne
    concernée. La personne pourra ensuite le changer elle-même (page
    "Changer mon mot de passe")."""
    user = db.get(User, user_id)
    if not user:
        return RedirectResponse(url="/members", status_code=303)

    email_norm = email.strip().lower()
    existing = db.query(User).filter(User.email == email_norm, User.id != user_id).first()
    if existing:
        return RedirectResponse(url="/members?error=" + _email_taken_error(), status_code=303)

    user.name = name.strip()
    user.email = email_norm
    if new_password.strip():
        user.password_hash = hash_password(new_password.strip())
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
    if len(new_password) < 4:
        return templates.TemplateResponse(
            "account_password.html",
            {"request": request, "user": user, "error": "Le nouveau mot de passe doit faire au moins 4 caractères.", "success": False},
            status_code=400,
        )
    user.password_hash = hash_password(new_password)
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
