from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.config import BASE_DIR, PUBLIC_FORM_ORIGINS, SECRET_KEY
from app.database import Base, engine, SessionLocal
from app.services.auth import NotAuthenticated, OrganizerOnly, VolunteerOnly
from app.services.current_project import NoProjectSelected
from app.services.bootstrap import ensure_protected_account, run_bootstrap
from app.services.migrations import run_lightweight_migrations

import app.models  # noqa: F401  (enregistre tous les modèles sur Base)

app = FastAPI(title="Gestion de projets d'équipe")

app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY, same_site="lax", max_age=60 * 60 * 24 * 30)
# CORS : uniquement pour que le site public (autre domaine) puisse envoyer le
# formulaire « Devenir bénévole ». Pas de cookies/identifiants cross-origin.
app.add_middleware(
    CORSMiddleware, allow_origins=PUBLIC_FORM_ORIGINS, allow_methods=["POST", "OPTIONS"],
    allow_headers=["Content-Type"], allow_credentials=False,
)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")


from app.services import assignment_flow  # noqa: F401  (surveillance des changements de créneau)


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    run_lightweight_migrations(engine)
    db = SessionLocal()
    try:
        run_bootstrap(db)
        ensure_protected_account(db)
        _recompute_all_projects(db)
    finally:
        db.close()
    # Sauvegardes automatiques de nuit vers le Drive (inactives sans les variables GOOGLE_*)
    import threading
    from app.services import drive as drive_service
    threading.Thread(target=drive_service.backup_loop, daemon=True).start()


def _recompute_all_projects(db) -> None:
    """Recalcule le planning de tous les projets au démarrage : corrige
    automatiquement, sans intervention manuelle, les tâches déjà affectées
    par le bug de end_date figée (voir scheduler.seed_manual_dates)."""
    from app.models.project import Project
    from app.services.scheduler import apply_schedule

    for project in db.query(Project).all():
        apply_schedule(db, project.id)


@app.exception_handler(NotAuthenticated)
async def not_authenticated_handler(request: Request, exc: NotAuthenticated):
    return RedirectResponse(url=f"/login?next={request.url.path}", status_code=303)


@app.exception_handler(VolunteerOnly)
async def volunteer_only_handler(request: Request, exc: VolunteerOnly):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "Réservé aux organisateurs"}, status_code=403)
    return RedirectResponse(url="/v", status_code=303)


@app.exception_handler(OrganizerOnly)
async def organizer_only_handler(request: Request, exc: OrganizerOnly):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "Réservé aux bénévoles"}, status_code=403)
    return RedirectResponse(url="/app", status_code=303)


@app.exception_handler(NoProjectSelected)
async def no_project_handler(request: Request, exc: NoProjectSelected):
    return RedirectResponse(url="/projects", status_code=303)


from app.routers import (  # noqa: E402
    auth as auth_router,
    projects as projects_router,
    tasks as tasks_router,
    gantt as gantt_router,
    suivi as suivi_router,
    volunteers as volunteers_router,
    chat as chat_router,
    finance as finance_router,
    meeting as meeting_router,
    backup as backup_router,
    pwa as pwa_router,
    activity_log as activity_log_router,
    applications as applications_router,
    volunteer_space as volunteer_space_router,
    reports as reports_router,
    volunteer_profile as volunteer_profile_router,
    archives as archives_router,
    drive as drive_router,
    organizer_mobile as organizer_mobile_router,
)

app.include_router(auth_router.router)
app.include_router(projects_router.router)
app.include_router(gantt_router.router)
app.include_router(suivi_router.router)
app.include_router(tasks_router.router)
app.include_router(volunteers_router.router)
app.include_router(chat_router.router)
app.include_router(finance_router.router)
app.include_router(meeting_router.router)
app.include_router(backup_router.router)
app.include_router(pwa_router.router)
app.include_router(activity_log_router.router)
app.include_router(applications_router.router)
app.include_router(volunteer_space_router.router)
app.include_router(reports_router.router)
app.include_router(volunteer_profile_router.router)
app.include_router(organizer_mobile_router.router)
app.include_router(drive_router.router)
app.include_router(archives_router.router)


@app.get("/")
def index():
    return RedirectResponse(url="/app")
