"""Dossiers Google Drive qui suivent l'arborescence du planning.

Édition (projet) > catégories > tâches > sous-tâches. Règles décidées par
Baptiste : les dossiers sont renommés/déplacés avec le planning, mais JAMAIS
supprimés (supprimer une tâche laisse son dossier et ses documents dans le Drive).

L'application agit avec l'autorisation donnée une fois par un humain au compte du
festival (jeton de rafraîchissement dans les variables d'environnement). Sans
ces variables, tout est inactif et l'application fonctionne comme avant.
"""

import logging
import threading
import time

import requests

from app import config
from app.database import SessionLocal

log = logging.getLogger("drive")

API = "https://www.googleapis.com/drive/v3"
FOLDER = "application/vnd.google-apps.folder"
_lock = threading.RLock()
_token = {"value": None, "expires": 0.0}

# Avancement de la synchronisation complète (une seule à la fois)
sync_state = {"state": "idle", "done": 0, "total": 0, "error": None}


class DriveError(Exception):
    pass


def drive_enabled() -> bool:
    return bool(config.GOOGLE_CLIENT_ID and config.GOOGLE_CLIENT_SECRET and config.GOOGLE_REFRESH_TOKEN)


def folder_url(folder_id: str) -> str:
    return f"https://drive.google.com/drive/folders/{folder_id}"


def _access_token() -> str:
    if _token["value"] and time.time() < _token["expires"] - 60:
        return _token["value"]
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": config.GOOGLE_CLIENT_ID, "client_secret": config.GOOGLE_CLIENT_SECRET,
        "refresh_token": config.GOOGLE_REFRESH_TOKEN, "grant_type": "refresh_token",
    }, timeout=20)
    if r.status_code != 200:
        raise DriveError("L'autorisation du Drive n'est plus valable (à renouveler).")
    data = r.json()
    _token["value"] = data["access_token"]
    _token["expires"] = time.time() + int(data.get("expires_in", 3600))
    return _token["value"]


def _request(method: str, path: str, **kw):
    """Appel à l'API Drive. Remplaçable dans les tests."""
    headers = {"Authorization": f"Bearer {_access_token()}"}
    r = requests.request(method, API + path, headers=headers, timeout=30, **kw)
    if r.status_code == 404:
        return None
    if r.status_code >= 400:
        raise DriveError(f"Le Drive a répondu une erreur ({r.status_code}).")
    return r.json() if r.content else {}


def _clean(name: str) -> str:
    name = " ".join((name or "").replace("/", "-").split())
    return (name or "Sans nom")[:200]


def _q(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "\\'")


def _ensure_folder(obj, name: str, parent_id: str) -> str:
    """S'assure que le dossier de `obj` existe, porte le bon nom et est au bon
    endroit. Retourne son identifiant (à enregistrer sur `obj`)."""
    name = _clean(name)
    if obj.drive_folder_id:
        meta = _request("GET", f"/files/{obj.drive_folder_id}", params={"fields": "id,name,parents,trashed"})
        if meta and not meta.get("trashed"):
            params = {}
            body = {}
            if meta.get("name") != name:
                body["name"] = name
            if parent_id not in (meta.get("parents") or []):
                params["addParents"] = parent_id
                if meta.get("parents"):
                    params["removeParents"] = ",".join(meta["parents"])
            if body or params:
                _request("PATCH", f"/files/{obj.drive_folder_id}", params=params, json=body)
            return obj.drive_folder_id
    found = _request("GET", "/files", params={
        "q": f"name = '{_q(name)}' and '{parent_id}' in parents and mimeType = '{FOLDER}' and trashed = false",
        "fields": "files(id)", "pageSize": 1,
    })
    if found and found.get("files"):
        return found["files"][0]["id"]
    created = _request("POST", "/files", params={"fields": "id"}, json={"name": name, "mimeType": FOLDER, "parents": [parent_id]})
    return created["id"]


_root = {"id": None}


def _root_parent() -> str:
    """Dossier qui contient les dossiers d'édition. Le Drive renvoie l'identifiant
    réel de la racine (pas l'alias « root »), qu'il faut comparer à l'identique."""
    if config.DRIVE_ROOT_FOLDER_ID:
        return config.DRIVE_ROOT_FOLDER_ID
    if not _root["id"]:
        meta = _request("GET", "/files/root", params={"fields": "id"})
        _root["id"] = meta["id"] if meta else "root"
    return _root["id"]


def _project_folder(db, project) -> str:
    fid = _ensure_folder(project, project.name, _root_parent())
    project.drive_folder_id = fid
    return fid


def _category_folder(db, cat) -> str:
    fid = _ensure_folder(cat, cat.name, _project_folder(db, cat.project))
    cat.drive_folder_id = fid
    return fid


def _task_folder(db, task) -> str:
    if task.parent is not None:
        parent_id = _task_folder(db, task.parent)
    elif task.category is not None:
        parent_id = _category_folder(db, task.category)
    else:
        parent_id = _project_folder(db, task.project)
    fid = _ensure_folder(task, task.name, parent_id)
    task.drive_folder_id = fid
    return fid


# ---- Points d'entrée (appelés depuis les routes) ----

def sync_task_bg(task_id: int) -> None:
    """Crée/renomme/déplace le dossier d'une tâche (en tâche de fond)."""
    if not drive_enabled():
        return
    from app.models.task import Task
    db = SessionLocal()
    try:
        with _lock:
            task = db.get(Task, task_id)
            if task:
                _task_folder(db, task)
                db.commit()
    except Exception as e:  # le planning ne doit jamais souffrir d'un souci de Drive
        log.warning("Drive: tâche %s non synchronisée (%s)", task_id, e)
        db.rollback()
    finally:
        db.close()


def sync_category_bg(category_id: int) -> None:
    if not drive_enabled():
        return
    from app.models.task import Category
    db = SessionLocal()
    try:
        with _lock:
            cat = db.get(Category, category_id)
            if cat:
                _category_folder(db, cat)
                db.commit()
    except Exception as e:
        log.warning("Drive: catégorie %s non synchronisée (%s)", category_id, e)
        db.rollback()
    finally:
        db.close()


def sync_project_bg(project_id: int) -> None:
    """Crée tous les dossiers manquants de l'édition (et corrige les noms)."""
    from app.models.project import Project
    if sync_state["state"] == "running":
        return
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if not project:
            return
        tasks = list(project.tasks)
        sync_state.update(state="running", done=0, total=len(project.categories) + len(tasks) + 1, error=None)
        with _lock:
            _project_folder(db, project)
            db.commit()
            sync_state["done"] += 1
            for cat in project.categories:
                _category_folder(db, cat)
                db.commit()
                sync_state["done"] += 1
            for task in sorted(tasks, key=lambda t: (t.parent_task_id is not None, t.order_index)):
                _task_folder(db, task)
                db.commit()
                sync_state["done"] += 1
        sync_state["state"] = "done"
    except Exception as e:
        log.warning("Drive: synchronisation interrompue (%s)", e)
        db.rollback()
        sync_state.update(state="error", error=str(e))
    finally:
        db.close()


def task_documents(db, task) -> dict:
    """Dossier de la tâche (créé si besoin) et liste de ses fichiers."""
    with _lock:
        fid = _task_folder(db, task)
        db.commit()
    res = _request("GET", "/files", params={
        "q": f"'{fid}' in parents and trashed = false",
        "fields": "files(id,name,mimeType,webViewLink,modifiedTime,size)",
        "orderBy": "folder,name", "pageSize": 100,
    }) or {}
    files = [{
        "name": f["name"], "url": f.get("webViewLink"), "is_folder": f["mimeType"] == FOLDER,
        "modified": f.get("modifiedTime"),
    } for f in res.get("files", [])]
    return {"folder_url": folder_url(fid), "files": files}
