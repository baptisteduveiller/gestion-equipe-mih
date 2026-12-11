"""Dossiers Google Drive qui suivent l'arborescence du planning.

Édition (projet) > catégories > tâches > sous-tâches. Règles décidées par
Baptiste : les dossiers sont renommés/déplacés avec le planning, mais JAMAIS
supprimés (supprimer une tâche laisse son dossier et ses documents dans le Drive).

L'application agit avec l'autorisation donnée une fois par un humain au compte du
festival (jeton de rafraîchissement dans les variables d'environnement). Sans
ces variables, tout est inactif et l'application fonctionne comme avant.
"""

import json
import logging
import shutil
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from app import config
from app.database import SessionLocal

log = logging.getLogger("drive")

API = "https://www.googleapis.com/drive/v3"
FOLDER = "application/vnd.google-apps.folder"
_lock = threading.RLock()
_tokens: dict[str, dict] = {}  # jetons d'accès en cache, par jeton de rafraîchissement

# Avancement de la synchronisation complète (une seule à la fois)
sync_state = {"state": "idle", "done": 0, "total": 0, "error": None}


class DriveError(Exception):
    pass


def drive_enabled() -> bool:
    return bool(config.GOOGLE_CLIENT_ID and config.GOOGLE_CLIENT_SECRET and config.GOOGLE_REFRESH_TOKEN)


def folder_url(folder_id: str) -> str:
    return f"https://drive.google.com/drive/folders/{folder_id}"


def backup_enabled() -> bool:
    """Les sauvegardes ont besoin du client Google et d'un jeton (le jeton
    « sauvegardes » du Drive personnel, ou à défaut celui du festival)."""
    return bool(config.GOOGLE_CLIENT_ID and config.GOOGLE_CLIENT_SECRET
                and (config.BACKUP_GOOGLE_REFRESH_TOKEN or config.GOOGLE_REFRESH_TOKEN))


def backup_target() -> str:
    return "personal" if config.BACKUP_GOOGLE_REFRESH_TOKEN else "festival"


def _access_token(backup: bool = False) -> str:
    refresh = (config.BACKUP_GOOGLE_REFRESH_TOKEN or config.GOOGLE_REFRESH_TOKEN) if backup else config.GOOGLE_REFRESH_TOKEN
    cached = _tokens.get(refresh)
    if cached and time.time() < cached["expires"] - 60:
        return cached["value"]
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": config.GOOGLE_CLIENT_ID, "client_secret": config.GOOGLE_CLIENT_SECRET,
        "refresh_token": refresh, "grant_type": "refresh_token",
    }, timeout=20)
    if r.status_code != 200:
        raise DriveError("L'autorisation du Drive n'est plus valable (à renouveler).")
    data = r.json()
    _tokens[refresh] = {"value": data["access_token"], "expires": time.time() + int(data.get("expires_in", 3600))}
    return _tokens[refresh]["value"]


def _error_reason(r) -> str:
    try:
        err = r.json().get("error", {})
        reason = (err.get("errors") or [{}])[0].get("reason") or err.get("status") or ""
        return f"{r.status_code} {reason}".strip()
    except Exception:
        return str(r.status_code)


def _request(method: str, path: str, backup: bool = False, **kw):
    """Appel à l'API Drive. Remplaçable dans les tests. Réessaie quelques fois
    quand le Drive demande de ralentir (trop de demandes d'affilée)."""
    for attempt in range(5):
        headers = {"Authorization": f"Bearer {_access_token(backup)}"}
        r = requests.request(method, API + path, headers=headers, timeout=30, **kw)
        if r.status_code == 404:
            return None
        reason = _error_reason(r) if r.status_code >= 400 else ""
        slow_down = r.status_code in (429, 500, 502, 503) or (r.status_code == 403 and "ate" in reason)
        if slow_down and attempt < 4:
            time.sleep(1.5 * 2 ** attempt)
            continue
        if r.status_code >= 400:
            raise DriveError(f"Le Drive a répondu une erreur ({reason})")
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
            failures = []
            for task in sorted(tasks, key=lambda t: (t.parent_task_id is not None, t.order_index or 0, t.id)):
                try:
                    _task_folder(db, task)
                    db.commit()
                except Exception as e:  # une tâche en échec ne bloque pas les autres
                    db.rollback()
                    failures.append(f"« {task.name} » : {e}")
                    log.warning("Drive: tâche %s non synchronisée (%s)", task.id, e)
                sync_state["done"] += 1
        if failures:
            sync_state.update(state="error", error=f"{len(failures)} tâche(s) sans dossier. Premier souci — {failures[0]}")
            return
        sync_state["state"] = "done"
    except Exception as e:
        log.warning("Drive: synchronisation interrompue (%s)", e)
        db.rollback()
        sync_state.update(state="error", error=str(e))
    finally:
        db.close()


ARCHIVE_FOLDER_NAME = "Archives"


def _find_or_create_folder(name: str, parent_id: str) -> str:
    found = _request("GET", "/files", params={
        "q": f"name = '{_q(name)}' and '{parent_id}' in parents and mimeType = '{FOLDER}' and trashed = false",
        "fields": "files(id)", "pageSize": 1,
    })
    if found and found.get("files"):
        return found["files"][0]["id"]
    return _request("POST", "/files", params={"fields": "id"}, json={"name": name, "mimeType": FOLDER, "parents": [parent_id]})["id"]


def move_folder_to_archives_bg(project_id: int, folder_id: str | None) -> None:
    """Quand une tâche ou une catégorie est archivée, son dossier suit : il est
    rangé (avec tout son contenu) dans le dossier « Archives » de l'édition.
    Rien n'est supprimé."""
    if not folder_id or not drive_enabled():
        return
    from app.models.project import Project
    db = SessionLocal()
    try:
        with _lock:
            project = db.get(Project, project_id)
            if not project:
                return
            archives = _find_or_create_folder(ARCHIVE_FOLDER_NAME, _project_folder(db, project))
            db.commit()
            meta = _request("GET", f"/files/{folder_id}", params={"fields": "id,parents,trashed"})
            if not meta or meta.get("trashed") or archives in (meta.get("parents") or []):
                return
            params = {"addParents": archives}
            if meta.get("parents"):
                params["removeParents"] = ",".join(meta["parents"])
            _request("PATCH", f"/files/{folder_id}", params=params, json={})
    except Exception as e:
        log.warning("Drive: dossier %s non rangé dans les Archives (%s)", folder_id, e)
        db.rollback()
    finally:
        db.close()


def sync_restored_bg(category_id: int | None, task_ids: list[int]) -> None:
    """Après une restauration : les dossiers reviennent à leur place dans le
    planning (catégorie d'abord, puis tâches, parents avant sous-tâches)."""
    if not drive_enabled():
        return
    from app.models.task import Category, Task
    db = SessionLocal()
    try:
        with _lock:
            if category_id:
                cat = db.get(Category, category_id)
                if cat:
                    _category_folder(db, cat)
                    db.commit()
            tasks = [t for t in (db.get(Task, i) for i in task_ids) if t]
            for task in sorted(tasks, key=lambda t: (t.parent_task_id is not None, t.id)):
                _task_folder(db, task)
                db.commit()
    except Exception as e:
        log.warning("Drive: dossiers restaurés non remis en place (%s)", e)
        db.rollback()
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


# ---- Sauvegardes automatiques vers le Drive ----

BACKUP_PREFIX = "MIH_sauvegarde_"
BACKUP_STATE_FILE = config.DATA_DIR / "drive_backup.json"
BACKUP_FOLDER_NAME = "MIH – Sauvegardes"
_backup_lock = threading.Lock()


def backup_state() -> dict:
    try:
        return json.loads(BACKUP_STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_backup_state(**changes) -> None:
    state = backup_state()
    state.update(changes)
    BACKUP_STATE_FILE.write_text(json.dumps(state), encoding="utf-8")


def _upload_file(name: str, parent_id: str, path: Path) -> str:
    """Envoie un fichier dans le Drive (envoi en une fois, depuis le disque)."""
    headers = {"Authorization": f"Bearer {_access_token(True)}", "Content-Type": "application/json; charset=UTF-8"}
    init = requests.post(
        "https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&fields=id",
        headers=headers, json={"name": name, "parents": [parent_id]}, timeout=30,
    )
    if init.status_code >= 400 or "Location" not in init.headers:
        raise DriveError(f"Le Drive a refusé l'envoi ({init.status_code}).")
    with open(path, "rb") as fh:
        up = requests.put(init.headers["Location"], data=fh, headers={"Content-Length": str(path.stat().st_size)}, timeout=600)
    if up.status_code >= 400:
        raise DriveError(f"L'envoi vers le Drive a échoué ({up.status_code}).")
    return up.json()["id"]


def _backup_folder() -> str:
    """Dossier « MIH – Sauvegardes », créé à la racine du Drive (jamais dans le
    dossier partagé avec les organisateurs)."""
    fid = backup_state().get("folder_id")
    if fid:
        meta = _request("GET", f"/files/{fid}", backup=True, params={"fields": "id,trashed"})
        if meta and not meta.get("trashed"):
            return fid
    found = _request("GET", "/files", backup=True, params={
        "q": f"name = '{_q(BACKUP_FOLDER_NAME)}' and mimeType = '{FOLDER}' and trashed = false",
        "fields": "files(id)", "pageSize": 1,
    })
    if found and found.get("files"):
        fid = found["files"][0]["id"]
    else:
        fid = _request("POST", "/files", backup=True, params={"fields": "id"}, json={"name": BACKUP_FOLDER_NAME, "mimeType": FOLDER})["id"]
    _save_backup_state(folder_id=fid)
    return fid


def run_backup_to_drive() -> dict:
    """Crée une sauvegarde complète (base + photos), l'envoie dans le Drive et
    met à la corbeille les copies au-delà des BACKUP_KEEP dernières (elles
    restent récupérables 30 jours dans la corbeille du Drive)."""
    from app.routers.backup import build_backup_zip
    if not backup_enabled():
        raise DriveError("Le Drive n'est pas encore branché.")
    if not _backup_lock.acquire(blocking=False):
        raise DriveError("Une sauvegarde est déjà en cours.")
    work_dir = Path(tempfile.mkdtemp(prefix="mih_drive_backup_"))
    now = datetime.now(timezone.utc).isoformat()
    try:
        _save_backup_state(last_attempt_at=now)
        folder = _backup_folder()
        from app.services.timeutil import brussels_now
        name = f"{BACKUP_PREFIX}{brussels_now().strftime('%Y-%m-%d_%H%M')}.zip"
        zip_path = build_backup_zip(work_dir)
        size = zip_path.stat().st_size
        _upload_file(name, folder, zip_path)
        listing = _request("GET", "/files", backup=True, params={
            "q": f"'{folder}' in parents and trashed = false and name contains '{BACKUP_PREFIX}'",
            "fields": "files(id,name,createdTime)", "orderBy": "createdTime desc", "pageSize": 200,
        }) or {}
        files = [f for f in listing.get("files", []) if f["name"].startswith(BACKUP_PREFIX)]
        for old in files[config.BACKUP_KEEP:]:
            _request("PATCH", f"/files/{old['id']}", backup=True, json={"trashed": True})
        _save_backup_state(last_ok_at=now, last_name=name, last_size=size, count=min(len(files), config.BACKUP_KEEP), last_error=None)
        return backup_state()
    except Exception as e:
        _save_backup_state(last_error=str(e) if isinstance(e, DriveError) else "La sauvegarde vers le Drive a échoué.")
        log.warning("Drive: sauvegarde échouée (%s)", e)
        raise
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        _backup_lock.release()


def _backup_due() -> bool:
    from app.services.timeutil import brussels_now
    st = backup_state()
    now = datetime.now(timezone.utc)

    def age_hours(key):
        v = st.get(key)
        return (now - datetime.fromisoformat(v)).total_seconds() / 3600 if v else None

    last_ok, last_try = age_hours("last_ok_at"), age_hours("last_attempt_at")
    if last_try is not None and last_try < 1:
        return False  # pas plus d'un essai par heure
    if last_ok is None:
        return True  # jamais sauvegardé : on le fait dès que le Drive est branché
    return last_ok >= 20 and 2 <= brussels_now().hour < 6  # une fois par nuit


def backup_loop() -> None:
    """Boucle de fond : vérifie toutes les 10 minutes si une sauvegarde est due."""
    time.sleep(120)
    while True:
        try:
            if backup_enabled() and _backup_due():
                run_backup_to_drive()
        except Exception:
            pass  # déjà journalisé ; on réessaiera plus tard
        time.sleep(600)
