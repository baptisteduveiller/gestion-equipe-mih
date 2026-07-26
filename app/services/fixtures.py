"""Jeu de données initial du projet "Festival" (voir annexe du cahier des
charges), inséré automatiquement à la création d'un nouveau projet."""

from dataclasses import dataclass

from dateutil.relativedelta import relativedelta
from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.task import AnchorType, Category, Task, TaskDependency


@dataclass
class TaskSpec:
    name: str
    # ("M", 12) = 12 mois avant J ; ("J-", 5) = 5 jours avant J ;
    # ("J+", 3) = 3 jours après J ; ("JJ", 0) = jour J lui-même ;
    # ("POST", None) = après J, sans échéance précise (dépend de la tâche précédente)
    timing: tuple
    timing_end: tuple | None = None  # pour les tâches à cheval sur une plage ("M-9 à M-6")
    duration_days: float = 1


FESTIVAL_DATA: list[tuple[str, list[TaskSpec]]] = [
    ("Administratif & Légal", [
        TaskSpec("Création du dossier de présentation", ("M", 12)),
        TaskSpec("Demandes d'autorisations (commune, domaine public)", ("M", 9)),
        TaskSpec("Souscription des assurances (RC organisateur, annulation)", ("M", 6)),
        TaskSpec("Dossier de sécurité (pompiers, police)", ("M", 3)),
        TaskSpec("Déclarations des droits d'auteur (SABAM/SACEM)", ("M", 1)),
    ]),
    ("Finances & Partenariats", [
        TaskSpec("Élaboration du budget prévisionnel", ("M", 12)),
        TaskSpec("Dépôt des dossiers de subventions", ("M", 10)),
        TaskSpec("Démarchage des sponsors et mécènes", ("M", 8)),
        TaskSpec("Configuration et ouverture de la billetterie", ("M", 4)),
        TaskSpec("Bilan financier et paiement des factures", ("POST", None), duration_days=5),
    ]),
    ("Programmation Artistique", [
        TaskSpec("Repérage et prise de contact", ("M", 12)),
        TaskSpec("Négociation et signature des contrats (Booking)", ("M", 9), timing_end=("M", 6), duration_days=90),
        TaskSpec("Collecte des fiches techniques (Riders) et hospitality", ("M", 4)),
        TaskSpec("Réservation des transports et hébergements artistes", ("M", 2)),
        TaskSpec("Établissement du running order (horaires de passage)", ("M", 1)),
        TaskSpec("Accueil artistes et gestion des loges", ("JJ", 0)),
    ]),
    ("Logistique & Technique", [
        TaskSpec("Réalisation du plan d'implantation (zones, secours, flux)", ("M", 9)),
        TaskSpec("Devis et réservation (scène, tentes, sanitaires, barrières)", ("M", 6)),
        TaskSpec("Devis technique (son, lumière, backline)", ("M", 4)),
        TaskSpec("Planification des besoins en eau et électricité", ("M", 2)),
        TaskSpec("Réservation du matériel divers (talkies-walkies, frigos)", ("M", 1)),
    ]),
    ("Ressources Humaines (Bénévoles)", [
        TaskSpec("Ouverture des inscriptions bénévoles", ("M", 4)),
        TaskSpec("Clôture des inscriptions et sélection", ("M", 2)),
        TaskSpec("Assignation des postes et création des plannings", ("M", 1)),
        TaskSpec("Briefing général et distribution des rôles/t-shirts", ("J-", 7)),
        TaskSpec("Gestion du pointage et de la restauration du staff", ("JJ", 0)),
    ]),
    ("Communication & Promotion", [
        TaskSpec("Création de l'identité visuelle (affiche)", ("M", 8)),
        TaskSpec("Teasing et annonce des premiers noms", ("M", 6)),
        TaskSpec("Lancement du site web et plan réseaux sociaux", ("M", 4)),
        TaskSpec("Impression des supports (affiches, bâches, flyers)", ("M", 2)),
        TaskSpec("Envoi des communiqués de presse", ("M", 1)),
    ]),
    ("Exploitation (Food & Beverage)", [
        TaskSpec("Appel à candidatures et sélection des food trucks", ("M", 6)),
        TaskSpec("Négociation avec les brasseurs/fournisseurs boissons", ("M", 3)),
        TaskSpec("Commande du système de paiement (jetons/cashless) et éco-cups", ("M", 2)),
        TaskSpec("Gestion des stocks, approvisionnement des bars, comptage des caisses", ("JJ", 0)),
    ]),
    ("Montage, Exploitation & Démontage", [
        TaskSpec("Montage des infrastructures lourdes (scène, chapiteaux)", ("J-", 5), timing_end=("J-", 2), duration_days=3),
        TaskSpec("Installation technique, décoration, signalétique, arrivées boissons", ("J-", 1)),
        TaskSpec("Ouverture des portes, coordination globale (régie)", ("JJ", 0)),
        TaskSpec("Démontage complet et nettoyage du site", ("J+", 1), timing_end=("J+", 2), duration_days=2),
        TaskSpec("État des lieux de sortie avec la commune", ("J+", 3)),
        TaskSpec("Débriefing post-mortem avec les organisateurs", ("J+", 14)),
    ]),
]


def _days_before_j(jour_j, kind: str, value: int) -> int:
    """Nombre de jours avant le jour J correspondant à ce repère temporel."""
    if kind == "M":
        target = jour_j - relativedelta(months=value)
        return (jour_j - target).days
    if kind == "J-":
        return value
    if kind == "JJ":
        return 0
    raise ValueError(f"repère 'avant J' inconnu: {kind}")


def _anchor_for_spec(jour_j, spec: TaskSpec) -> tuple[AnchorType, int, float]:
    """Retourne (anchor, offset_days, duration_days) pour une TaskSpec."""
    kind, value = spec.timing

    if kind == "J+":
        start_offset = value
        if spec.timing_end is not None:
            duration = spec.duration_days
        else:
            duration = spec.duration_days
        return AnchorType.after_j, start_offset, duration

    if kind == "JJ":
        return AnchorType.after_j, 0, spec.duration_days

    # M ou J- : ancré avant le jour J
    if spec.timing_end is not None:
        end_kind, end_value = spec.timing_end
        end_offset = _days_before_j(jour_j, end_kind, end_value)
        duration = spec.duration_days
    else:
        end_offset = _days_before_j(jour_j, kind, value)
        duration = spec.duration_days
    return AnchorType.before_j, end_offset, duration


def load_festival_fixture(db: Session, project: Project) -> None:
    jour_j = project.jour_j_date
    for order, (category_name, task_specs) in enumerate(FESTIVAL_DATA):
        category = Category(project_id=project.id, name=category_name, order_index=order)
        db.add(category)
        db.flush()

        prev_task = None
        for t_order, spec in enumerate(task_specs):
            if spec.timing[0] == "POST":
                # Pas d'échéance précise : dépend de la tâche précédente de la catégorie
                task = Task(
                    project_id=project.id,
                    category_id=category.id,
                    name=spec.name,
                    duration_days=spec.duration_days,
                    order_index=t_order,
                )
                db.add(task)
                db.flush()
                if prev_task is not None:
                    db.add(TaskDependency(task_id=task.id, depends_on_task_id=prev_task.id, lag_days=0))
                prev_task = task
                continue

            anchor, offset, duration = _anchor_for_spec(jour_j, spec)
            task = Task(
                project_id=project.id,
                category_id=category.id,
                name=spec.name,
                duration_days=duration,
                anchor=anchor,
                anchor_offset_days=offset,
                order_index=t_order,
            )
            db.add(task)
            db.flush()
            prev_task = task

    db.commit()

    from app.services.scheduler import apply_schedule
    apply_schedule(db, project.id)
