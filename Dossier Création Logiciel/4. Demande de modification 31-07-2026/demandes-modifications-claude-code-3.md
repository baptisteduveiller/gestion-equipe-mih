# Demandes de modification — lot 3 (à donner à Claude Code)

Ce document fait suite à `demandes-modifications-claude-code.md` (lot 1)
et `demandes-modifications-claude-code-2.md` (lot 2), déjà transmis à
Claude Code. Il accueille les nouvelles demandes au fil des tests.

**Note sur les captures d'écran** : comme pour les documents précédents,
les captures d'écran pertinentes sont intégrées directement ici (dans le
sous-dossier `captures3/`). Gardez ce sous-dossier avec ce fichier quand
vous le donnez à Claude Code.

**Ordre de traitement suggéré** : les points 2, 1 et 5 sont liés entre eux
(le point 5 dépend explicitement de la numérotation du point 2, et le
point 1 touche à la même zone du formulaire de tâche). Traiter dans cet
ordre : **2 → 1 → 5**, puis le reste (3, 4, 6, 7) dans l'ordre qui
convient le mieux à Claude Code, ces derniers étant indépendants les uns
des autres.

---

## 1. Simplifier le formulaire de tâche : fusionner "positionnement dans le temps" et "dépendances"

**Demande à donner à Claude Code :**

> Dans le formulaire de tâche, deux sections se recoupent actuellement :
> - Le choix radio "Positionnement dans le temps" (Dates fixes
>   (indépendante) / Avant le jour J / Après le jour J)
> - La section "Dépendances", où on lie la tâche à une tâche précédente
>
> Simplifier en supprimant ce choix radio séparé, et en permettant de
> choisir **"Jour J" directement comme option dans le menu déroulant des
> dépendances**, au même endroit où on choisit une tâche précédente.
> Résultat attendu :
> - Une tâche **sans dépendance** → dates fixes, saisies manuellement
>   (cas simple, inchangé)
> - Une tâche **avec une dépendance** (vers une autre tâche, ou
>   directement vers "Jour J") → sa position se calcule automatiquement à
>   partir de cette dépendance + sa durée, sans qu'un choix "avant/après
>   le jour J" séparé soit nécessaire en plus
>
> Cette simplification élimine aussi le risque d'incohérence entre le
> choix radio et la dépendance réellement configurée.
>
> Précision d'interface : quand une dépendance est sélectionnée (vers une
> autre tâche ou vers "Jour J"), les champs de dates manuelles (Date de
> début / Date de fin) ne doivent pas disparaître, mais **se griser**
> (désactivés, non modifiables), pour bien montrer qu'ils existent mais
> ne sont plus pertinents puisque la position se calcule automatiquement.
> Dès qu'aucune dépendance n'est sélectionnée, ces champs redeviennent
> actifs et modifiables normalement.

---

## 2. Numérotation automatique des catégories et tâches (chapitres)

**Capture d'écran actuelle (sans numérotation) :**

![Liste des catégories et tâches sans numérotation](captures3/gantt-categories-taches-sans-numero.png)

**Demande à donner à Claude Code :**

> Ajouter une numérotation automatique de type "chapitre" dans la colonne
> "Catégories / Tâches" :
> - Chaque catégorie reçoit un numéro de chapitre (1, 2, 3...) dans l'ordre
>   d'affichage : ex. "1. Administratif & Légal", "2. Finances &
>   Partenariats", "3. Programmation Artistique"...
> - Chaque tâche reçoit le numéro de sa catégorie suivi de son propre
>   numéro dans l'ordre : ex. sous "1. Administratif & Légal" → "1.1
>   Souscription des assurances (RC organisateur, annulation)", "1.2
>   Dossier de sécurité (pompiers, police)", "1.3 Déclarations des droits
>   d'auteur (SABAM/SACEM)". Puis sous "2. Finances & Partenariats" → "2.1
>   Élaboration du budget prévisionnel", etc.
> - Si une tâche a des sous-tâches, continuer logiquement la numérotation
>   à un niveau supplémentaire (ex : "1.1.1", "1.1.2").
> - Cette numérotation doit se recalculer automatiquement si l'ordre des
>   catégories/tâches change (ajout, suppression, réorganisation).

---

## 3. Bug/UX : échelle des jours illisible (texte tronqué et chevauchant)

**Capture d'écran actuelle :**

![Échelle des jours avec du texte tronqué et qui se chevauche (ex: "jeu. 28 ma", "mer. 3 juir")](captures3/echelle-jours-illisible.png)

**Demande à donner à Claude Code :**

> À l'échelle "Jour" du Gantt, les libellés des colonnes (ex : "mer. 27
> mai", "jeu. 28 mai"...) sont tronqués et se chevauchent, illisibles.
>
> Corriger en affichant chaque colonne sur **deux lignes** :
> - **Ligne du haut** : le jour de la semaine complet (ex : "Mercredi")
> - **Ligne du bas** : le numéro du jour suivi du mois (ex : "27 mars")
>
> Le nom du mois doit rester présent à chaque jour dans ce format (pas
> besoin de le factoriser à part), et le résultat final doit rester
> lisible sans troncature ni chevauchement de texte, y compris sur petit
> écran.
>
> **Important : la largeur des colonnes de jour doit rester identique à
> aujourd'hui** — c'est uniquement la disposition du texte en deux lignes
> qui doit permettre la lisibilité, pas un élargissement des colonnes.

---

## 4. Ligne de dépendance mal ancrée sur les barres du Gantt

**Capture d'écran actuelle :**

![Ligne de dépendance qui ne part pas proprement de la fin de la première barre et n'arrive pas proprement au début de la seconde](captures3/ligne-dependance-mal-ancree.png)

**Exemple de référence (style MS Project à reproduire) :**

![Exemples de connecteurs de dépendance propres, ancrés directement sur les bords des barres](captures3/exemple-connecteurs-ms-project.png)

**Demande à donner à Claude Code :**

> La ligne de dépendance entre deux tâches liées ne s'accroche pas
> proprement aux barres : elle devrait partir exactement du **bord droit
> (fin) de la barre de la tâche précédente**, et arriver exactement au
> **bord gauche (début) de la barre de la tâche suivante**, façon
> Microsoft Project (un connecteur en coude qui se colle directement aux
> bords des barres, sans espace ni décalage visuel).
>
> Revoir le calcul des points d'ancrage de ces lignes de dépendance pour
> qu'elles soient bien fixées aux bords exacts des barres concernées,
> quelle que soit leur position relative sur le Gantt.

---

## 5. Afficher les numéros de chapitre/tâche dans la recherche de dépendances

**Capture d'écran actuelle :**

![Menu déroulant des dépendances sans numérotation ni tri](captures3/dependances-sans-numerotation.png)

**Demande à donner à Claude Code :**

> Dans le champ de recherche/sélection d'une tâche pour créer une
> dépendance (section "Dépendances (démarre après la fin de...)"),
> afficher le **numéro de chapitre/tâche** (défini au point 2 de ce
> document) devant chaque nom, par exemple "1.2 Dossier de sécurité
> (pompiers, police)" plutôt que juste "Dossier de sécurité (pompiers,
> police)".
>
> Classer aussi la liste **par ordre de numéro de chapitre et de tâche**
> (1.1, 1.2, 1.3, 2.1, 2.2...), pour retrouver plus facilement la bonne
> tâche parmi toutes celles du projet.
>
> Ce point dépend du point 2 (numérotation automatique) : à traiter après
> celui-ci, ou en même temps.

---

## 6. Onglets de chat par tâche visibles avec indicateur de message non lu

**Capture d'écran actuelle (seul l'onglet "Général" apparaît) :**

![Page Chat avec uniquement l'onglet Général visible](captures3/chat-onglet-general-seul.png)

**Demande à donner à Claude Code :**

> Dans la page "Chat", à côté de l'onglet "Général", afficher un **onglet
> par tâche ayant déjà une conversation** (dès qu'au moins un message a
> été écrit dans le chat de cette tâche), avec le nom de la tâche comme
> libellé.
>
> Chaque onglet (Général et par tâche) doit afficher un **indicateur de
> message(s) non lu(s)** (ex : un petit point ou badge numéroté) tant que
> la personne connectée n'a pas ouvert cet onglet depuis le ou les
> nouveaux messages, pour repérer rapidement où il y a de la nouveauté à
> lire, sans devoir rouvrir chaque tâche individuellement.

---

## 7. Ajouter la date d'export en haut du PDF de l'ordre du jour/compte-rendu

**Capture d'écran du PDF actuel (sans date d'export) :**

![Export PDF de l'ordre du jour sans date d'export visible](captures3/export-pdf-sans-date.png)

**Demande à donner à Claude Code :**

> Sur l'export PDF de l'ordre du jour et du compte-rendu (onglet
> "Réunion"), ajouter la **date (et heure) d'export** en haut du document,
> pour savoir facilement quand ce PDF a été généré/imprimé (ex : "Exporté
> le 29/07/2026 à 14h32").
