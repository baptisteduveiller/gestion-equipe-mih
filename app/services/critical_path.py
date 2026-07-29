"""Calcul du chemin critique (méthode CPM classique : dates au plus tôt /
au plus tard, marge = latest - earliest).

Pour chaque tâche ancrée au jour J (avant ou après), on ne considère que le
sous-réseau directement concerné par son échéance :
  - ancrage "before_j" (échéance à respecter) : tous ses ANCÊTRES (les
    tâches dont elle dépend, directement ou transitivement) — ce sont les
    seules dont un retard peut menacer cette échéance.
  - ancrage "after_j" (point de départ) : tous ses DESCENDANTS (les tâches
    qui en dépendent) — la chaîne qui découle de ce point de départ.

Une tâche indépendante (hors de toute chaîne vers un ancrage) n'a pas de
marge définie ici et n'est jamais critique, conformément au cahier des
charges (son retard n'a aucune incidence sur le jour J). Si une tâche
appartient à plusieurs réseaux (rare), la marge retenue est la plus
contraignante (la plus petite).

Limite connue : pour une tâche "ancêtre" sans prédécesseur propre qui
alimente une échéance avant-jour-J (ex: deux tâches en parallèle de durées
différentes menant à la même échéance), la date "au plus tôt" utilisée
comme référence est sa date nominale déjà calculée (dérivée en arrière),
ce qui peut marquer une tâche comme critique alors qu'elle dispose en
réalité d'une marge (aucune date "au plus tôt" indépendante n'existe dans
le modèle de données actuel pour ce cas précis). Ce biais est volontaire :
il ne masque jamais une vraie tâche critique, il peut seulement en
sur-signaler une par prudence.
"""

from dataclasses import dataclass, field

from app.models.task import AnchorType, Task, TaskDependency


@dataclass
class CriticalPathResult:
    slack_days: dict[int, float] = field(default_factory=dict)
    critical_task_ids: set[int] = field(default_factory=set)


def _duration_of(tasks_by_id, tid: int) -> float:
    return max(tasks_by_id[tid].duration_days, 0)


def _days(d) -> int:
    return d.toordinal()


def _network_for_anchor(anchor_id: int, before_j: bool, preds, succs) -> set[int]:
    """Ancêtres (before_j) ou descendants (after_j) de l'ancrage, ancrage inclus."""
    network = {anchor_id}
    queue = [anchor_id]
    edge_map = preds if before_j else succs
    other_field = "depends_on_task_id" if before_j else "task_id"
    while queue:
        tid = queue.pop()
        for dep in edge_map.get(tid, []):
            other = getattr(dep, other_field)
            if other not in network:
                network.add(other)
                queue.append(other)
    return network


def _compute_for_network(tasks_by_id, preds, succs, network: set[int], anchor_id: int, before_j: bool) -> dict[int, float]:
    """Retourne la marge (slack, en jours) de chaque tâche du réseau."""
    earliest_start: dict[int, float] = {}
    earliest_finish: dict[int, float] = {}
    resolved: set[int] = set()

    for tid in network:
        my_preds_in = [d for d in preds[tid] if d.depends_on_task_id in network]
        if tid == anchor_id and before_j is False:
            t = tasks_by_id[tid]
            earliest_start[tid] = _days(t.start_date)
            earliest_finish[tid] = _days(t.end_date)
            resolved.add(tid)
        elif not my_preds_in:
            t = tasks_by_id[tid]
            base = t.start_date
            if base is None:
                continue
            earliest_start[tid] = _days(base)
            earliest_finish[tid] = earliest_start[tid] + _duration_of(tasks_by_id, tid)
            resolved.add(tid)

    changed = True
    guard = 0
    while changed and guard < len(network) + 5:
        changed = False
        guard += 1
        for tid in network - resolved:
            my_preds_in = [d for d in preds[tid] if d.depends_on_task_id in network]
            if my_preds_in and all(d.depends_on_task_id in resolved for d in my_preds_in):
                earliest_start[tid] = max(
                    earliest_finish[d.depends_on_task_id] + d.lag_days for d in my_preds_in
                )
                earliest_finish[tid] = earliest_start[tid] + _duration_of(tasks_by_id, tid)
                resolved.add(tid)
                changed = True

    latest_start: dict[int, float] = {}
    latest_finish: dict[int, float] = {}
    resolved_l: set[int] = set()

    for tid in network:
        my_succs_in = [d for d in succs[tid] if d.task_id in network]
        if tid == anchor_id and before_j:
            t = tasks_by_id[tid]
            latest_finish[tid] = _days(t.end_date)
            latest_start[tid] = _days(t.start_date)
            resolved_l.add(tid)
        elif not my_succs_in and tid in earliest_start:
            latest_start[tid] = earliest_start[tid]
            latest_finish[tid] = earliest_finish[tid]
            resolved_l.add(tid)

    changed = True
    guard = 0
    while changed and guard < len(network) + 5:
        changed = False
        guard += 1
        for tid in network - resolved_l:
            my_succs_in = [d for d in succs[tid] if d.task_id in network]
            if my_succs_in and all(d.task_id in resolved_l for d in my_succs_in):
                latest_finish[tid] = min(
                    latest_start[d.task_id] - d.lag_days for d in my_succs_in
                )
                latest_start[tid] = latest_finish[tid] - _duration_of(tasks_by_id, tid)
                resolved_l.add(tid)
                changed = True

    slack = {}
    for tid in network:
        if tid in earliest_start and tid in latest_start:
            slack[tid] = latest_start[tid] - earliest_start[tid]
    return slack


def compute_critical_path(tasks: list[Task], dependencies: list[TaskDependency]) -> CriticalPathResult:
    tasks_by_id = {t.id: t for t in tasks}
    preds: dict[int, list[TaskDependency]] = {t.id: [] for t in tasks}
    succs: dict[int, list[TaskDependency]] = {t.id: [] for t in tasks}
    for dep in dependencies:
        if dep.task_id in preds:
            preds[dep.task_id].append(dep)
        if dep.depends_on_task_id in succs:
            succs[dep.depends_on_task_id].append(dep)

    true_anchors = [t for t in tasks if t.anchor is not None]

    combined_slack: dict[int, float] = {}
    for anchor in true_anchors:
        before_j = anchor.anchor == AnchorType.before_j
        network = _network_for_anchor(anchor.id, before_j, preds, succs)
        if len(network) <= 1:
            combined_slack.setdefault(anchor.id, 0.0)
            continue
        slack = _compute_for_network(tasks_by_id, preds, succs, network, anchor.id, before_j)
        for tid, s in slack.items():
            if tid not in combined_slack or s < combined_slack[tid]:
                combined_slack[tid] = s

    result = CriticalPathResult()
    for tid, slack in combined_slack.items():
        result.slack_days[tid] = slack
        if slack <= 1e-9:
            result.critical_task_ids.add(tid)
    return result
