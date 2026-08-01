# Demandes de modification — lot 4 (à donner à Claude Code)

Ce document fait suite aux lots 1, 2 et 3 (déjà transmis à Claude Code).
Il accueille les nouvelles demandes au fil des tests.

**Note sur les captures d'écran** : comme pour les documents précédents,
les captures d'écran pertinentes sont intégrées directement ici (dans le
sous-dossier `captures4/`). Gardez ce sous-dossier avec ce fichier quand
vous le donnez à Claude Code.

---

## 1. Coller les boutons du groupe "Échelle" entre eux (comme Affichage/Couleur)

**Demande à donner à Claude Code :**

> Dans le groupe "Échelle" (boutons Mois/Semaine/Jour/Heure) au-dessus du
> Gantt, les boutons ont actuellement un espace entre eux. Les coller les
> uns aux autres (sans espace, un seul bloc de boutons soudés), comme
> c'est déjà le cas pour les groupes "Affichage" (Vue Gantt/Vue liste) et
> "Couleur", pour rester visuellement cohérent entre les 3 groupes.

---

## 2. Réorganiser l'ordre des blocs du formulaire de tâche

**Demande à donner à Claude Code :**

> Réorganiser l'ordre des blocs dans le formulaire de détail d'une tâche
> selon cet ordre : **Dates** (avec Heure de début/fin) → **Dépendances**
> → **Avancement** → **Statut**.

---

## 3. Rendre le délai vers le Jour J plus lisible (choix d'unité jours/mois)

**Demande à donner à Claude Code :**

> Dans la section "Dépendances", le délai vers "Jour J" (ou vers une
> tâche précédente) se saisit actuellement en un seul nombre de jours
> bruts (ex : "-181"), difficile à interpréter pour de longues durées.
> Ajouter un choix d'unité pour ce délai, **jours ou mois** (comme pour la
> durée des tâches), avec un intitulé plus clair, par exemple : "Termine
> avant le Jour J de [X] [jours/mois]" ou "Commence après le Jour J de
> [X] [jours/mois]" selon le signe du délai, plutôt qu'un simple champ
> numérique générique sans unité explicite.

---

## 4. Vérifier l'existence d'un moyen de créer une sous-tâche

**Demande à donner à Claude Code :**

> La fenêtre de confirmation de suppression d'une tâche mentionne "et ses
> sous-tâches", ce qui suggère que la notion de sous-tâche existe déjà
> techniquement. Mais aucun bouton ou section visible dans l'interface ne
> permet actuellement de **créer** une sous-tâche pour une tâche donnée.
>
> Vérifier si un moyen de créer une sous-tâche existe déjà quelque part
> dans l'interface (ex : un petit "+" à côté du nom de la tâche dans le
> Gantt, ou un bouton dans le formulaire de détail). Si ce n'est pas le
> cas, ajouter un moyen clair et visible de créer une sous-tâche à partir
> d'une tâche existante.

---

## 5. Bug : la colonne "Catégories / Tâches" disparaît pendant le défilement horizontal du Gantt

**Capture 1 — état normal (avant défilement) :**

![Gantt en état normal, colonne Catégories/Tâches visible à gauche](captures4/gantt-scroll-etat-normal.png)

**Capture 2 — pendant le défilement horizontal (bug) :**

![La colonne Catégories/Tâches disparaît et semble remplacée par l'échelle des jours pendant le défilement](captures4/gantt-scroll-bug-colonne-disparue.png)

**Capture 3 — la ligne "aujourd'hui" traverse le texte :**

![La ligne verticale du jour actuel traverse et chevauche le texte pendant le défilement](captures4/gantt-scroll-bug-ligne-aujourdhui.png)

**Demande à donner à Claude Code (bug constaté en vidéo, captures extraites ci-dessus) :**

> Quand on fait défiler horizontalement la frise du Gantt (barre de
> défilement en bas), la colonne fixe "Catégories / Tâches" (à gauche)
> disparaît momentanément et semble se faire remplacer par l'affichage de
> l'échelle des jours. La ligne verticale "aujourd'hui" traverse aussi le
> texte de façon incohérente pendant ce défilement.
>
> Cette colonne doit rester **fixe (figée)** à gauche en toutes
> circonstances pendant le défilement horizontal de la frise temporelle
> (comportement standard d'un diagramme de Gantt : la première colonne ne
> défile pas avec le reste). Corriger le comportement de défilement pour
> que la colonne reste stable et lisible, sans clignotement ni
> remplacement visuel, et que la ligne "aujourd'hui" reste correctement
> positionnée par rapport à la frise sans traverser le texte de façon
> incohérente.

---

## 6. Augmenter la taille du texte de l'échelle "Jour"

**Capture d'écran actuelle :**

![Échelle des jours avec un texte assez petit](captures4/echelle-jours-texte-petit.png)

**Demande à donner à Claude Code :**

> Le texte des jours dans l'échelle "Jour" du Gantt (ex : "Mercredi 27
> mai", "Jeudi 28 mai"...) est actuellement un peu petit. Augmenter
> légèrement la taille de police pour une meilleure lisibilité, tout en
> gardant l'affichage sur deux lignes déjà prévu (point 3 du lot 3) et
> sans élargir la largeur des colonnes.

---

## 7. Nommer automatiquement le fichier de sauvegarde avec la date + pouvoir le réimporter

**Capture 1 — page Projets :**

![Page Projets avec les boutons Ouvrir/Dupliquer/Supprimer](captures4/onglet-projets-boutons.png)

**Capture 2 — dossier local avec un sous-dossier "Sauvegarde Projets" :**

![Explorateur de fichiers Windows montrant le dossier "Logiciel MIH" avec un sous-dossier "Sauvegarde Projets"](captures4/dossier-logiciel-mih-explorateur.png)

**Demande à donner à Claude Code :**

> Deux ajouts liés à la sauvegarde d'un projet :
>
> 1. **Nommage automatique du fichier téléchargé** : quand on clique sur
>    le bouton de sauvegarde et qu'on télécharge le fichier, celui-ci doit
>    être nommé automatiquement avec le nom du projet et la date du jour
>    de la sauvegarde (ex : "MIH2027_sauvegarde_2026-08-01.json" ou
>    équivalent), plutôt qu'un nom générique, pour s'y retrouver
>    facilement une fois rangé (par exemple dans un dossier "Sauvegarde
>    Projets" local).
>
> 2. **Réimporter une sauvegarde pour créer un nouveau projet** : ajouter
>    un moyen d'importer un fichier de sauvegarde précédemment téléchargé,
>    qui **crée un nouveau projet** à partir de son contenu (comme le fait
>    la duplication d'un projet existant), plutôt que d'écraser un projet
>    en cours. Ça permet de reprendre une sauvegarde ancienne si besoin,
>    sans jamais perdre de données existantes par erreur.

---

## 8. Mot de passe initial modifiable par chaque organisateur

**Contexte** : François et Marina ont actuellement des comptes préencodés
avec une adresse email d'exemple fictive (ex : "francois@exemple.be"), pas
leur vraie adresse.

**Demande à donner à Claude Code :**

> Pas de système d'envoi d'email automatique (pour éviter de dépendre
> d'un service d'envoi externe) — une solution plus simple :
>
> 1. Permettre à l'administrateur de **renseigner manuellement la vraie
>    adresse email** de chaque organisateur (François, Marina) sur son
>    compte existant, à la place de l'adresse d'exemple.
> 2. Permettre à l'administrateur de définir un **mot de passe initial**
>    pour ce compte, qu'il communique lui-même à la personne concernée
>    (oralement, par message...).
> 3. Une fois connectée avec ce mot de passe initial, la personne doit
>    pouvoir **modifier son mot de passe elle-même** depuis son compte
>    (une simple page "Changer mon mot de passe").
>
> Ce mécanisme doit aussi fonctionner pour tout **nouveau membre ajouté**
> à l'avenir, pas seulement pour corriger les comptes actuels.
