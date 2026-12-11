from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.templating import templates
from app.models.project import Project
from app.models.task import Task
from app.models.user import User
from app.models.volunteer import Volunteer, VolunteerUnavailability
from app.schemas import UnavailabilityCreate, VolunteerCreate, VolunteerUpdate
from app.services.activity_log import log_activity
from app.services.auth import require_user
from app.services.current_project import get_current_project
from app.services.volunteer_accounts import linked_account, remove_volunteer_account

router = APIRouter()


def _task_hours(task: Task, custom_start=None, custom_end=None) -> float:
    start_t = custom_start or task.start_time
    end_t = custom_end or task.end_time
    if start_t and end_t:
        start_minutes = start_t.hour * 60 + start_t.minute
        end_minutes = end_t.hour * 60 + end_t.minute
        return max(end_minutes - start_minutes, 0) / 60
    return task.duration_days * 8


def serialize_volunteer(v: Volunteer, project: Project | None = None) -> dict:
    total_hours = 0.0
    assignment_count = 0
    if project:
        for task in project.tasks:
            for a in task.assignments:
                if a.volunteer_id == v.id:
                    total_hours += _task_hours(task, a.custom_start_time, a.custom_end_time)
                    assignment_count += 1
    return {
        "id": v.id,
        "name": v.name,
        "phone": v.phone,
        "email": v.email,
        "skills": v.skills,
        "notes": v.notes,
        "total_hours": round(total_hours, 1),
        "assignment_count": assignment_count,
        "unavailabilities": [
            {"id": u.id, "start_date": u.start_date.isoformat(), "end_date": u.end_date.isoformat(), "reason": u.reason}
            for u in v.unavailabilities
        ],
    }


@router.get("/ressources", response_class=HTMLResponse)
def ressources_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    users = db.query(User).order_by(User.name).all()
    return templates.TemplateResponse(
        "workspace/ressources.html",
        {
            "request": request,
            "user": user,
            "current_project": project,
            "active_tab": "ressources",
            "users": users,
        },
    )


@router.get("/api/volunteers")
def list_volunteers(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    volunteers = db.query(Volunteer).order_by(Volunteer.name).all()
    return [serialize_volunteer(v, project) for v in volunteers]


@router.get("/api/volunteers/{volunteer_id}/tasks")
def volunteer_tasks(volunteer_id: int, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    volunteer = db.get(Volunteer, volunteer_id)
    if not volunteer:
        raise HTTPException(404)
    results = []
    for task in project.tasks:
        for a in task.assignments:
            if a.volunteer_id == volunteer_id:
                start_t = a.custom_start_time or task.start_time
                end_t = a.custom_end_time or task.end_time
                results.append({
                    "task_id": task.id,
                    "task_name": task.name,
                    "start_date": task.start_date.isoformat() if task.start_date else None,
                    "end_date": task.end_date.isoformat() if task.end_date else None,
                    "start_time": start_t.isoformat() if start_t else None,
                    "end_time": end_t.isoformat() if end_t else None,
                    "availability_status": a.availability_status.value,
                    "responsibles": [r.user.name for r in task.responsibles],
                })
    return results


@router.post("/api/volunteers")
def create_volunteer(payload: VolunteerCreate, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    v = Volunteer(**payload.model_dump())
    db.add(v)
    db.flush()
    log_activity(db, project.id, user.id, "volunteer_created", f"{user.name} a créé la fiche bénévole « {v.name} »", link_type="volunteer", link_id=v.id)
    db.commit()
    db.refresh(v)
    return serialize_volunteer(v)


@router.patch("/api/volunteers/{volunteer_id}")
def update_volunteer(volunteer_id: int, payload: VolunteerUpdate, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    v = db.get(Volunteer, volunteer_id)
    if not v:
        raise HTTPException(404)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(v, field, value)
    # Le compte bénévole suit les coordonnées de la fiche (si l'adresse est libre).
    account = linked_account(db, v.id)
    if account:
        new_email = (v.email or "").strip().lower()
        if new_email and new_email != account.email and not db.query(User).filter(User.email == new_email, User.id != account.id).first():
            account.email = new_email
        account.name = v.name
        account.phone = v.phone
    db.flush()
    log_activity(db, project.id, user.id, "volunteer_updated", f"{user.name} a modifié la fiche bénévole « {v.name} »", link_type="volunteer", link_id=v.id)
    db.commit()
    return serialize_volunteer(v, project)


@router.delete("/api/volunteers/{volunteer_id}")
def delete_volunteer(volunteer_id: int, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    v = db.get(Volunteer, volunteer_id)
    if v:
        log_activity(db, project.id, user.id, "volunteer_deleted", f"{user.name} a supprimé la fiche bénévole « {v.name} »")
        remove_volunteer_account(db, v.id)
        db.delete(v)
        db.commit()
    return {"ok": True}


@router.post("/api/volunteers/{volunteer_id}/unavailabilities")
def add_unavailability(volunteer_id: int, payload: UnavailabilityCreate, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    v = db.get(Volunteer, volunteer_id)
    if not v:
        raise HTTPException(404)
    db.add(VolunteerUnavailability(volunteer_id=volunteer_id, **payload.model_dump()))
    db.commit()
    return serialize_volunteer(v, project)


@router.delete("/api/volunteers/{volunteer_id}/unavailabilities/{unavail_id}")
def remove_unavailability(volunteer_id: int, unavail_id: int, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    u = db.get(VolunteerUnavailability, unavail_id)
    if u and u.volunteer_id == volunteer_id:
        db.delete(u)
        db.commit()
    v = db.get(Volunteer, volunteer_id)
    return serialize_volunteer(v, project)


@router.get("/api/volunteers/{volunteer_id}/email-draft")
def email_draft(volunteer_id: int, task_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)):
    volunteer = db.get(Volunteer, volunteer_id)
    task = db.get(Task, task_id)
    if not volunteer or not task:
        raise HTTPException(404)
    assignment = next((a for a in task.assignments if a.volunteer_id == volunteer_id), None)
    start_t = (assignment.custom_start_time if assignment else None) or task.start_time
    end_t = (assignment.custom_end_time if assignment else None) or task.end_time
    horaire = f"{start_t.strftime('%Hh%M')} - {end_t.strftime('%Hh%M')}" if start_t and end_t else "toute la journée"
    responsible = task.responsibles[0].user if task.responsibles else None

    first_name = volunteer.name.split(" ")[0]
    date_str = task.start_date.strftime("%d/%m/%Y") if task.start_date else "date à confirmer"
    body_lines = [
        f"Bonjour {first_name},",
        "",
        f"Peux-tu confirmer ta disponibilité pour la tâche suivante ?",
        f"- Tâche : {task.name}",
        f"- Date : {date_str}",
        f"- Horaire : {horaire}",
        "",
        "Merci de me répondre pour confirmer ou signaler une indisponibilité.",
        "",
        "Cordialement,",
    ]
    if responsible:
        body_lines.append(responsible.name)
        if responsible.phone:
            body_lines.append(responsible.phone)
        body_lines.append(responsible.email)

    return {
        "to": volunteer.email,
        "subject": f"Disponibilité - {task.name}",
        "body": "\n".join(body_lines),
    }


@router.get("/api/volunteers/{volunteer_id}/email-draft-multi")
def email_draft_multi(volunteer_id: int, task_ids: str, db: Session = Depends(get_db), user: User = Depends(require_user)):
    """Mail groupé récapitulant plusieurs tâches en une seule fois."""
    volunteer = db.get(Volunteer, volunteer_id)
    if not volunteer:
        raise HTTPException(404)
    ids = [int(x) for x in task_ids.split(",") if x.strip()]
    tasks = [db.get(Task, tid) for tid in ids]
    tasks = [t for t in tasks if t]
    if not tasks:
        raise HTTPException(400, "Aucune tâche valide sélectionnée.")

    first_name = volunteer.name.split(" ")[0]
    body_lines = [
        f"Bonjour {first_name},",
        "",
        "Peux-tu confirmer ta disponibilité pour les tâches suivantes ?",
        "",
    ]
    for task in tasks:
        assignment = next((a for a in task.assignments if a.volunteer_id == volunteer_id), None)
        start_t = (assignment.custom_start_time if assignment else None) or task.start_time
        end_t = (assignment.custom_end_time if assignment else None) or task.end_time
        horaire = f"{start_t.strftime('%Hh%M')} - {end_t.strftime('%Hh%M')}" if start_t and end_t else "toute la journée"
        responsible = task.responsibles[0].user if task.responsibles else None
        date_str = task.start_date.strftime("%d/%m/%Y") if task.start_date else "date à confirmer"
        body_lines.append(f"- {task.name} — {date_str}, {horaire}"
                           + (f" (responsable : {responsible.name}, {responsible.phone})" if responsible and responsible.phone
                              else f" (responsable : {responsible.name})" if responsible else ""))
    body_lines += [
        "",
        "Merci de me répondre pour confirmer ou signaler une indisponibilité pour chacune.",
        "",
        "Cordialement,",
    ]
    main_responsible = next((t.responsibles[0].user for t in tasks if t.responsibles), None)
    if main_responsible:
        body_lines.append(main_responsible.name)
        if main_responsible.phone:
            body_lines.append(main_responsible.phone)
        body_lines.append(main_responsible.email)

    return {
        "to": volunteer.email,
        "subject": f"Disponibilité - {len(tasks)} tâches",
        "body": "\n".join(body_lines),
    }


@router.get("/ressources/rapport/par-benevole", response_class=HTMLResponse)
def report_by_volunteer(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    volunteers = db.query(Volunteer).order_by(Volunteer.name).all()
    data = []
    for v in volunteers:
        tasks = []
        for task in project.tasks:
            for a in task.assignments:
                if a.volunteer_id == v.id:
                    start_t = a.custom_start_time or task.start_time
                    end_t = a.custom_end_time or task.end_time
                    tasks.append({
                        "name": task.name,
                        "date": task.start_date,
                        "horaire": f"{start_t.strftime('%H:%M')} - {end_t.strftime('%H:%M')}" if start_t and end_t else "",
                        "responsible": ", ".join(r.user.name for r in task.responsibles),
                    })
        if tasks:
            data.append({"volunteer": v, "tasks": tasks})
    return templates.TemplateResponse(
        "reports/par_benevole.html", {"request": request, "data": data, "project": project}
    )


@router.get("/ressources/rapport/par-tache", response_class=HTMLResponse)
def report_by_task(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    tasks_data = []
    for task in sorted(project.tasks, key=lambda t: (t.start_date or date.max)):
        if not task.assignments:
            continue
        people = []
        for a in task.assignments:
            name = a.user.name if a.user else a.volunteer.name
            people.append(name)
        tasks_data.append({
            "name": task.name,
            "date": task.start_date,
            "start_time": task.start_time,
            "responsible": ", ".join(r.user.name for r in task.responsibles),
            "people": people,
        })
    return templates.TemplateResponse(
        "reports/par_tache.html", {"request": request, "tasks": tasks_data, "project": project}
    )
