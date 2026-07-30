"""Moteur de planification du diagramme de Gantt.

Principe : chaque tâche est positionnée dans le temps soit
  - manuellement (tâche indépendante : ni dépendance, ni ancrage jour J),
  - soit automatiquement, dérivée du jour J et/ou des dépendances vers
    d'autres tâches.

Le jour J est un point fixe. Une tâche peut être "ancrée" dessus :
  - anchor = before_j  -> la tâche doit FINIR au plus tard le jour J moins
    anchor_offset_days (planification à rebours)
  - anchor = after_j   -> la tâche DÉMARRE le jour J plus anchor_offset_days
    (planification vers l'avant)

Les dépendances (TaskDependency: task dépend de depends_on_task) relient
deux tâches quel que soit leur position avant/après le jour J. La
contrainte est : task.start >= depends_on_task.end + lag_days.

Comme certaines tâches n'ont qu'une contrainte "en aval" (elles n'ont pas
de date propre mais sont la référence d'une autre tâche plus proche du
jour J), on résout le système par propagation à point fixe dans les deux
sens :
  - passe avant (forward)  : si toutes les dépendances d'une tâche sont
    résolues, sa date de début = max(fin dépendance + lag)
  - passe arrière (backward) : si une tâche n'a pas de dépendances propres
    mais qu'elle est la dépendance d'une tâche déjà résolue, sa date de fin
    = min(début de la tâche suivante - lag) parmi ses "successeurs" résolus
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models.task import AnchorType, Task, TaskDependency


@dataclass
class ScheduleResult:
    dates: dict[int, tuple[date, date]] = field(default_factory=dict)
    unresolved: list[int] = field(default_factory=list)
    at_risk: dict[int, int] = field(default_factory=dict)  # task_id -> jours de dépassement


def _duration_delta(duration_days: float) -> timedelta:
    return timedelta(days=max(duration_days, 0))


def compute_schedule(tasks: list[Task], dependencies: list[TaskDependency], jour_j: date) -> ScheduleResult:
    tasks_by_id = {t.id: t for t in tasks}
    preds: dict[int, list[TaskDependency]] = {t.id: [] for t in tasks}
    succs: dict[int, list[TaskDependency]] = {t.id: [] for t in tasks}
    for dep in dependencies:
        if dep.task_id in preds:
            preds[dep.task_id].append(dep)
        if dep.depends_on_task_id in succs:
            succs[dep.depends_on_task_id].append(dep)

    resolved: dict[int, tuple[date, date]] = {}
    unresolved_ids = set(tasks_by_id.keys())

    def seed_anchors() -> bool:
        """Un ancrage est un point FIXE : il s'applique même si la tâche a
        par ailleurs des dépendances (ex: "Y finit 2 jours avant X, X finit
        1 jour avant le jour J" — X est ancré ET dépend de Y ; ses
        prédécesseurs seront résolus ensuite par la passe arrière à partir
        de cette date fixe)."""
        progressed = False
        for t in tasks:
            if t.id in resolved:
                continue
            if t.anchor == AnchorType.before_j:
                end = jour_j - timedelta(days=t.anchor_offset_days)
                start = end - _duration_delta(t.duration_days)
                resolved[t.id] = (start, end)
                unresolved_ids.discard(t.id)
                progressed = True
            elif t.anchor == AnchorType.after_j:
                start = jour_j + timedelta(days=t.anchor_offset_days)
                end = start + _duration_delta(t.duration_days)
                resolved[t.id] = (start, end)
                unresolved_ids.discard(t.id)
                progressed = True
        return progressed

    def propagate_dependencies() -> bool:
        changed_any = False
        changed = True
        max_iterations = len(tasks) + 5
        iteration = 0
        while changed and unresolved_ids and iteration < max_iterations:
            changed = False
            iteration += 1
            for tid in list(unresolved_ids):
                t = tasks_by_id[tid]

                # Passe avant : toutes les dépendances de t sont résolues
                my_preds = preds[tid]
                if my_preds and all(d.depends_on_task_id in resolved for d in my_preds):
                    start = max(
                        resolved[d.depends_on_task_id][1] + timedelta(days=d.lag_days)
                        for d in my_preds
                    )
                    end = start + _duration_delta(t.duration_days)
                    resolved[tid] = (start, end)
                    unresolved_ids.discard(tid)
                    changed = True
                    changed_any = True
                    continue

                # Passe arrière : t est la dépendance d'une tâche déjà résolue
                my_succs = succs[tid]
                resolved_succs = [d for d in my_succs if d.task_id in resolved]
                if resolved_succs:
                    end = min(
                        resolved[d.task_id][0] - timedelta(days=d.lag_days)
                        for d in resolved_succs
                    )
                    start = end - _duration_delta(t.duration_days)
                    resolved[tid] = (start, end)
                    unresolved_ids.discard(tid)
                    changed = True
                    changed_any = True
                    continue
        return changed_any

    def seed_manual_dates() -> bool:
        """Dates manuelles : utilisées uniquement en dernier recours, pour
        une tâche qui ne peut être positionnée ni par un ancrage, ni par
        propagation depuis une dépendance (avant ou arrière) — conformément
        au cahier des charges, une tâche liée par dépendance n'a pas besoin
        de date saisie manuellement, même si cette date est déjà en base
        (valeur par défaut laissée lors de sa création).

        `end_date` n'est JAMAIS lue depuis la base ici : elle est toujours
        recalculée à partir de `start_date + duration_days`. Un bug réel a
        été causé par l'inverse (utiliser une `end_date` déjà stockée) :
        une tâche d'abord ancrée au jour J puis repassée en "dates fixes"
        gardait son ancienne `end_date` (calculée pour un tout autre
        contexte), ignorant totalement la nouvelle durée saisie — d'où des
        barres de Gantt anormalement courtes (voire incohérentes, fin
        avant début) malgré une durée correcte en base."""
        progressed = False
        for t in tasks:
            if t.id in resolved or t.anchor is not None:
                continue
            if t.start_date:
                end = t.start_date + _duration_delta(t.duration_days)
                resolved[t.id] = (t.start_date, end)
                unresolved_ids.discard(t.id)
                progressed = True
        return progressed

    # Priorité : ancrages (fixes) > dépendances (propagation) > dates
    # manuelles (dernier recours). On alterne jusqu'à stabilisation car
    # résoudre une tâche par dépendance peut débloquer une autre passe.
    # `resolved` ne fait que croître (borné par le nombre de tâches), donc
    # la boucle termine nécessairement ; le garde-fou évite tout risque
    # d'itération infinie en cas de bug futur.
    progress = True
    guard = 0
    while progress and guard < len(tasks) + 5:
        guard += 1
        progress = seed_anchors()
        progress = propagate_dependencies() or progress
        progress = seed_manual_dates() or progress

    result = ScheduleResult(dates=resolved, unresolved=list(unresolved_ids))

    # Détection de mise en péril : tâches ancrées "before_j" (ou leurs
    # prédécesseurs) dont la date de début calculée est déjà dépassée par
    # rapport à aujourd'hui alors que la tâche n'est pas terminée.
    today = date.today()
    for t in tasks:
        if t.id not in resolved:
            continue
        start, end = resolved[t.id]
        chain_to_j = _leads_to_before_j_anchor(t.id, succs, tasks_by_id)
        if chain_to_j and t.status.value != "done" and end < today:
            result.at_risk[t.id] = (today - end).days

    return result


def _leads_to_before_j_anchor(task_id: int, succs: dict, tasks_by_id: dict, _seen: set | None = None) -> bool:
    if _seen is None:
        _seen = set()
    if task_id in _seen:
        return False
    _seen.add(task_id)
    t = tasks_by_id[task_id]
    if t.anchor == AnchorType.before_j:
        return True
    for dep in succs.get(task_id, []):
        if _leads_to_before_j_anchor(dep.task_id, succs, tasks_by_id, _seen):
            return True
    return False


def apply_schedule(db: Session, project_id: int) -> ScheduleResult:
    """Recalcule et persiste les dates de toutes les tâches d'un projet."""
    from app.models.project import Project

    project = db.get(Project, project_id)
    tasks = [t for t in project.tasks]
    dependencies: list[TaskDependency] = []
    for t in tasks:
        dependencies.extend(t.dependencies)

    result = compute_schedule(tasks, dependencies, project.jour_j_date)
    for tid, (start, end) in result.dates.items():
        t = next(x for x in tasks if x.id == tid)
        t.start_date = start
        t.end_date = end
    db.commit()
    return result


def preview_schedule_diff(db: Session, project_id: int) -> dict[int, dict]:
    """Calcule le nouveau planning sans le persister, et retourne les tâches
    dont la date changerait (pour l'alerte d'effet domino)."""
    from app.models.project import Project

    project = db.get(Project, project_id)
    tasks = [t for t in project.tasks]
    dependencies: list[TaskDependency] = []
    for t in tasks:
        dependencies.extend(t.dependencies)

    result = compute_schedule(tasks, dependencies, project.jour_j_date)
    diffs = {}
    for tid, (new_start, new_end) in result.dates.items():
        t = next(x for x in tasks if x.id == tid)
        if t.start_date != new_start or t.end_date != new_end:
            delta_days = None
            if t.end_date:
                delta_days = (new_end - t.end_date).days
            diffs[tid] = {
                "task_name": t.name,
                "old_start": t.start_date,
                "old_end": t.end_date,
                "new_start": new_start,
                "new_end": new_end,
                "delta_days": delta_days,
            }
    return diffs
