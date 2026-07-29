# Cahier des charges — Application de gestion de réunions et de projets d'équipe

## Contexte
Application web destinée à une équipe de 1 à 10 personnes, utilisable aussi bien
sur ordinateur que sur téléphone (via navigateur), pour se coordonner autour des
réunions, suivre des tâches, discuter et visualiser l'avancement des projets.

**Contrainte impérative : solution 100% gratuite** (aucun service payant, aucune
carte bancaire requise).

## Architecture technique
- **Langage** : Python 3
- **Backend** : FastAPI
- **Base de données** : SQLite (fichier local, pas de serveur externe)
- **Frontend** : Pages HTML/CSS/JS générées par le backend (Jinja2), design
  responsive (s'adapte automatiquement à l'écran PC ou mobile)
- **Temps réel** : WebSockets natifs de FastAPI (pour le chat)
- **Graphique de Gantt** : bibliothèque JS gratuite/open-source (ex: Frappe Gantt)
- **Authentification** : email + mot de passe, sessions sécurisées
- **Hébergement cible** : offre gratuite de Render.com (ou équivalent gratuit)

## Fonctionnalités attendues

### 1. Comptes utilisateurs
- Inscription / connexion par email + mot de passe
- Liste des membres de l'équipe (1 à 10 personnes)
- Un rôle "administrateur" qui peut inviter/gérer les membres
- **Organisateurs à préencoder au démarrage** : François, Baptiste et
  Marina (actuellement 3, l'équipe pourra monter à 5-6 organisateurs ou
  plus par la suite — il doit être facile d'ajouter de nouveaux membres
  depuis l'interface, sans repasser par le code)

### 2. Suivi de projet — Diagramme de Gantt

**Structure d'un projet**
- Un projet est organisé en **catégories** (ex : "Conception", "Réalisation",
  "Tests"), affichées comme des groupes/sections sur le diagramme de Gantt
- Chaque catégorie contient une ou plusieurs **tâches**
- Chaque tâche peut elle-même être **fractionnée en sous-tâches** (le
  découpage peut s'arrêter là, pas de niveau supplémentaire prévu pour
  garder l'outil simple)
- Une catégorie ou une tâche parente peut être repliée/dépliée dans le
  diagramme pour masquer ou afficher son contenu
- Les dates et l'avancement d'une tâche parente peuvent être calculés
  automatiquement à partir de ses sous-tâches (date de début = la plus
  précoce des sous-tâches, date de fin = la plus tardive, % d'avancement =
  moyenne), ou bien saisis manuellement — au choix de l'implémentation

**Champs d'une tâche**
- Nom de la tâche
- **Durée obligatoire** (ex : "2 jours", "3 jours") — c'est la seule
  information de temps réellement indispensable sur une tâche
- Date de début / date de fin fixes : **nécessaires uniquement si la tâche
  n'a aucun lien de dépendance** (ni vers une tâche parente, ni vers le
  jour J) — dans ce cas il faut bien lui donner une position dans le temps.
  **Si la tâche est liée par dépendance** (à une tâche parente ou au jour
  J), sa position se déduit automatiquement de cette dépendance + sa
  durée : pas de date à saisir, le logiciel la positionne et la déplace
  tout seul si le parent bouge, tant que la durée ne change pas
  L'**heure** reste optionnelle dans tous les cas : elle peut être ajoutée
  en plus si besoin (ex : pour caler l'horaire exact d'une réunion), mais
  n'est jamais demandée par défaut
- Avancement en % (0 à 100), réglable via un **curseur (slider)** que
  l'utilisateur ajuste manuellement selon sa progression réelle sur la
  tâche. Ce pourcentage s'affiche aussi comme une barre de progression à
  l'intérieur de la barre de Gantt correspondante
- Responsable(s) assigné(s) — **optionnel** : une tâche peut être créée
  sans responsable attribué (on note l'idée de la tâche avant de savoir qui
  s'en occupera), et se voir assigner un responsable plus tard
- Statut : à faire / en cours / terminé / en retard
- Dépendances : une tâche peut être liée à une ou plusieurs tâches
  précédentes (elle ne peut démarrer qu'une fois celles-ci terminées)
- Jalons (milestones) : événements ponctuels sans durée (ex : "Livraison
  client"), affichés comme un losange sur la frise
- **Champs financiers (tous optionnels)** :
  - Coût estimé
  - Coût réel (une fois la dépense faite/facturée)
  - Revenu estimé
  - Revenu réel (une fois la recette effectivement perçue)

**Jour J fixe, point central de la frise**
- Le projet possède une **date de jour J fixe et non déplaçable** (ex : la
  date du festival), servant de point d'ancrage central sur la frise
- Certaines tâches se planifient **avant** le jour J, d'autres **après**
  (ex : le montage et les préparatifs se planifient avant ; le démontage,
  le bilan financier, les tâches de clôture se planifient après). Le
  logiciel doit permettre les deux sur une même frise, de part et d'autre
  du jour J
- **Avant le jour J** : la planification se fait **à rebours** — chaque
  tâche liée par dépendance au jour J se voit calculer automatiquement sa
  date limite en remontant le temps depuis le jour J (ex : si le jour J est
  le 15 septembre et qu'une tâche doit être finie 2 jours avant une autre
  qui elle-même doit être finie 1 jour avant le jour J, le logiciel calcule
  ces échéances automatiquement)
- **Après le jour J** : la planification se fait **vers l'avant** à partir
  du jour J — une tâche comme "démontage" démarre le jour J (ou X jours
  après), et les tâches suivantes (ex : "bilan financier" après le
  "démontage") s'enchaînent normalement à partir de là
- Si une tâche (avant le jour J) menace de dépasser sa date limite calculée
  et donc de mettre en péril le jour J, le logiciel doit clairement le
  signaler
- ⚠️ Ce mécanisme (calcul à rebours + alerte de mise en péril du jour J) ne
  concerne **que les tâches explicitement liées au jour J par une chaîne de
  dépendances**. Une tâche indépendante, sans lien de dépendance vers le
  jour J, n'est pas soumise à ce calcul : si elle prend du retard, ça n'a
  aucune incidence sur le jour J et ça ne déclenche pas ce type d'alerte

**Dépendances entre tâches (liens parent → enfant) et effet domino**
- **N'importe quelle tâche, avant ou après le jour J**, doit pouvoir être
  liée à une ou plusieurs tâches précédentes (elle ne peut démarrer qu'une
  fois celles-ci terminées) — lien dit "parent → enfant". Ce n'est pas
  réservé à un type de tâche particulier (ex : le démontage), l'option doit
  être disponible pour toutes les tâches du projet
- Chaque tâche garde sa **durée propre** ; c'est son point de départ qui
  dépend de la fin de sa tâche parente
- Si une tâche parente prend du retard par rapport à sa prévision initiale,
  les tâches enfants liées doivent se décaler d'autant dans le temps
  (effet domino)
- **Avant d'appliquer ce décalage automatiquement**, une alerte bloquante
  doit s'afficher, indiquant le nombre de jours de retard par rapport à
  l'état initial prévu, avec un bouton de confirmation explicite à cliquer
  par l'utilisateur avant que le décalage ne soit appliqué aux tâches
  enfants
- Cette même logique d'alerte s'applique si le décalage menace de dépasser
  une échéance calculée par la planification à rebours (voir ci-dessus)
- Glisser-déposer une barre pour déplacer une tâche dans le temps
- Étirer les bords d'une barre pour changer sa durée
- Cliquer sur une barre pour ouvrir le détail de la tâche (édition rapide)
- Lignes de dépendance affichées visuellement entre les tâches liées
- Zoom / changement d'échelle : 4 niveaux disponibles — mois, semaine, jour et
  heure. Le niveau "heure" permet de positionner une tâche ou un événement
  précisément dans la journée quand une heure a été renseignée (utile par
  exemple pour caler l'horaire exact d'une réunion sur la frise). Pour une
  tâche sans heure précisée, elle s'affiche simplement comme occupant toute
  la journée en vue "heure"
- Code couleur automatique selon le statut (ex : bleu = en cours, vert =
  terminé, rouge = en retard) ou selon le responsable, au choix de
  l'utilisateur

**Autres fonctionnalités utiles**
- Ligne verticale indiquant le moment présent ("maintenant") sur la frise —
  le jour actuel, et l'heure précise quand on est zoomé au niveau "heure"
  (la ligne avance donc en continu, pas seulement de jour en jour)
- Filtrer l'affichage par responsable (ex : voir uniquement les tâches de
  François, ou de Baptiste, ou de Marina, ou de tout autre organisateur
  ajouté par la suite) **ou par tâches non attribuées** (pas encore de
  responsable défini), en plus du filtre par statut
- Vue "liste" alternative au diagramme, pour consulter les tâches sous forme
  de tableau

**Choix technique**
- Bibliothèque recommandée : **Frappe Gantt** (JavaScript, gratuite et
  open-source), qui couvre nativement le glisser-déposer, les dépendances et
  la progression en %.
- ⚠️ Point d'attention pour Claude Code : Frappe Gantt propose nativement les
  échelles jour/semaine/mois, mais l'échelle "heure" n'est pas toujours
  disponible selon la version. Claude Code devra soit utiliser une version
  récente qui le permet, soit l'implémenter manuellement (vue détaillée sur
  24h), soit utiliser une alternative gratuite le supportant nativement (ex :
  la version communautaire de DHTMLX Gantt, qui gère ce niveau de zoom).

### 2bis. Duplication de projet
- Un projet existant (avec toutes ses catégories, tâches, sous-tâches,
  dépendances et durées) peut être **dupliqué** en un clic pour servir de
  base à un nouveau projet (ex : dupliquer "Festival 2027" pour créer
  "Festival 2028" sans tout recréer à zéro)
- Lors de la duplication, il faut pouvoir redéfinir la nouvelle date du
  jour J : toutes les tâches liées par dépendance (planification à rebours
  ou vers l'avant) se recalculent alors automatiquement par rapport à cette
  nouvelle date, tout en conservant les mêmes durées et écarts entre tâches
- Les messages des chats (par tâche) ne sont, en revanche, pas dupliqués :
  le nouveau projet démarre avec des chats vides

### 2ter. Plusieurs projets en parallèle (sélecteur de festival)
- Le logiciel doit permettre d'avoir **plusieurs projets simultanément**
  (ex : "Festival 2027" et "Festival 2028" coexistant le temps d'une
  transition), via un **menu de sélection** pour choisir sur quel projet
  on travaille à un instant donné
- **Isolation stricte entre projets** : deux projets distincts ne doivent
  jamais se mélanger. Chaque projet a ses propres catégories, tâches,
  sous-tâches, chats (général + par tâche), onglet Réunion (ordre du
  jour/compte-rendu), et tableau de bord financier
- Seule exception : les **fiches bénévoles** (onglet Ressources), qui
  restent liées à la personne physique et se recopient d'un projet à
  l'autre via la duplication (voir plus haut), plutôt que d'être propres à
  un seul projet
- Ce cas d'usage (deux projets actifs en même temps) reste occasionnel et
  transitoire dans le temps — la majorité du temps, un seul projet est
  actif


### 3. Gestion des tâches
- Assignation d'une tâche à un ou plusieurs membres
- Statuts : à faire / en cours / terminé
- Notifications visuelles des tâches en retard

### 3bis. Onglet "Suivi des tâches" (vue alternative au Gantt)
- Un onglet séparé du diagramme de Gantt, offrant une **vue synthétique par
  statut** des mêmes tâches (ce n'est pas une liste différente : mêmes
  données, juste présentées autrement)
- Trois regroupements :
  - **En retard** : toutes les tâches ayant dépassé leur échéance
  - **En cours** : les tâches actuellement actives
  - **À venir** : les tâches futures, avec un filtre d'horizon au choix —
    1 mois / 3 mois / 6 mois
- **Cliquer sur une tâche dans cet onglet ouvre exactement le même panneau
  de détail/édition** que cliquer sur cette même tâche dans le diagramme de
  Gantt (mêmes champs : responsable, avancement, dépendances, chat de la
  tâche, etc.) — les deux vues pointent vers la même donnée en base

### 4. Chat d'équipe
- Discussion en temps réel (WebSocket)
- Deux niveaux de discussion seulement, pour rester simple :
  - un **chat général** pour toute l'équipe
  - un **chat par tâche**, pour retrouver facilement les échanges et
    décisions liés à une tâche précise (utile par exemple en réunion, quand
    on affiche le logiciel en présentation et qu'on passe en revue chaque
    tâche : on voit directement s'il y a une discussion ou des points
    éclaircis à son sujet)
- Pas de chat par projet : ça reste volontairement simple à deux niveaux
- Historique des messages conservé en base de données
- **Pas de notification push pour chaque message de chat** — ce serait trop
  intrusif. Les autres alertes du logiciel (tâches en retard, disponibilité
  à confirmer, alertes budgétaires, etc.) restent aussi de simples
  indicateurs visuels dans l'interface, visibles à l'ouverture, sans
  notification push ni email automatique
- **Mentions (@nom)** : taper "@" suivi du nom d'un membre dans un chat
  (général ou par tâche) le mentionne explicitement. C'est **le seul cas**
  qui déclenche une notification push du navigateur/téléphone (via le
  PWA, façon WhatsApp — reçue même logiciel fermé), envoyée uniquement à
  la ou les personnes mentionnées
  - si la notification n'a pas été consultée sur le moment, une **petite
    section "mentions non lues"** affichée en haut du **chat général**,
    listant les mentions en attente avec un lien direct vers la tâche et le
    message concernés, pour les retrouver facilement en rouvrant
    l'application

### 5. Finances
- **Tableau de bord financier**, nouvel onglet séparé, qui agrège
  automatiquement tous les champs financiers (coût estimé/réel, revenu
  estimé/réel) de toutes les tâches du projet :
  - Totaux : coûts estimés vs coûts réels, revenus estimés vs revenus
    réels, et le solde (revenus − coûts), en version estimée et en version
    réelle
  - **Répartition par catégorie** (ex : combien coûte "Logistique &
    Technique" au total, combien rapporte "Finances & Partenariats", etc.)
  - Un écart significatif entre coût estimé et coût réel est signalé
    visuellement (ex : en couleur), pour repérer vite un dérapage
    budgétaire

- **Courbe d'évolution du solde, jour par jour**, avec **deux courbes
  superposées sur une même frise temporelle** :
  - **Courbe "réelle"** : le solde cumulé (revenus réels − coûts réels)
    déjà engagés/encaissés à chaque date. Comme la plupart des dépenses
    tombent avant le jour J et que les revenus arrivent surtout pendant et
    après, cette courbe est logiquement négative en début de projet et
    repasse en positif une fois les comptes de clôture faits après le
    festival
  - **Courbe "estimée"** : un pronostic basé sur des prévisions encodées
    par l'utilisateur (ex : nombre de préventes attendues, nombre d'entrées
    prévues le jour J, nombre de tickets boissons estimés...), chaque
    prévision étant traduite en montant et positionnée à la date où elle
    est censée être encaissée/dépensée (ex : "à J+6, on estime avoir
    touché tant")
  - Les deux courbes permettent de comparer en un coup d'œil le prévu et le
    réel, jour après jour
  - La **ligne verticale "aujourd'hui"** (la même que sur le diagramme de
    Gantt) est également affichée sur ce graphique, pour voir immédiatement
    si, à la date du jour, le festival est en négatif ou en positif

- **Saisie des prévisions de revenus** : une interface simple pour encoder
  les hypothèses qui alimentent la courbe estimée (ex : nombre de
  préventes, nombre d'entrées, nombre de tickets boissons, prix unitaire de
  chacun), sans devoir passer par une tâche pour chaque prévision

### 6. Ressources humaines (Bénévoles)

**Onglet "Ressources"**
- Une fiche par bénévole, avec :
  - Nom
  - Numéro de téléphone
  - Adresse email
  - Compétences
  - **Indisponibilités générales** connues à l'avance (ex : "en vacances du
    10 au 15 juillet"), pour éviter de lui proposer une tâche sur cette
    période
  - **Notes libres** (ex : allergie, contrainte particulière, permis de
    conduire...)
  - **Compteur d'heures cumulées**, calculé automatiquement à partir de la
    durée de toutes les tâches qui lui sont assignées, pour repérer une
    éventuelle surcharge par rapport aux autres bénévoles
  - Vue dédiée listant les tâches qui lui sont assignées, avec leurs
    horaires

**Assignation d'une tâche : responsable vs personnes assignées**
- **Responsable** : un organisateur, celui qui porte la tâche
- **Personnes assignées pour l'exécuter** : un champ distinct qui pioche
  indifféremment dans le même bassin d'organisateurs et de bénévoles (ex :
  Marina l'organisatrice + Jean et Xavier les bénévoles, aux côtés du
  responsable Baptiste)

**Statut de disponibilité par assignation**
- Chaque personne assignée à une tâche a un statut propre à cette
  assignation : **Assigné (à confirmer)** / **Disponibilité confirmée** /
  **Indisponible (à remplacer)**
- Une nouvelle assignation démarre par défaut en "à confirmer"
- Un rappel automatique apparaît à l'approche de la tâche (délai
  configurable) tant que le statut n'est pas passé à "confirmé", visible
  notamment dans l'onglet "Suivi des tâches"
- Si une personne est marquée "indisponible", la tâche apparaît comme
  ayant besoin d'un remplaçant
- **Horaire individuel optionnel** : la tâche/sous-tâche a un horaire par
  défaut (ex : 16h-20h) qui s'applique à toutes les personnes assignées.
  Pour une personne en particulier, on peut renseigner un **horaire
  personnel différent** qui prend le pas sur l'horaire par défaut pour
  elle seule (ex : Jean ne peut venir que de 18h à 20h, alors que le reste
  de l'équipe travaille de 16h à 20h sur la même tâche). Cet horaire
  individuel, quand il est renseigné, est celui utilisé dans le suivi
  personnel du bénévole, les rapports imprimables et l'email de demande de
  disponibilité (à sa place, sinon l'horaire par défaut de la tâche
  s'applique)

**Détection de conflits**
- Le logiciel détecte et signale si une même personne (organisateur ou
  bénévole) est assignée à deux tâches qui se déroulent en même temps
  (chevauchement de dates/horaires)

**Rapports imprimables**
- **Rapport "par bénévole"** : pour chaque bénévole, ses tâches
  attribuées, leurs horaires, et l'organisateur responsable de chacune
- **Rapport "par tâche"** : pour chaque tâche, son horaire de début,
  l'organisateur responsable, et la liste des bénévoles assignés
- Ces deux rapports sont pensés pour être imprimés et affichés
  physiquement lors du briefing des bénévoles avant le festival

**Email de demande de disponibilité**
- Un bouton, accessible depuis une assignation, qui **pré-remplit un mail**
  (ne l'envoie pas automatiquement) à destination du bénévole, avec :
  - Le prénom du bénévole
  - La date et l'horaire précis (début-fin) de la tâche
  - Le nom/description de la tâche
  - En **signature** : le nom, le numéro de téléphone et l'adresse email
    du responsable de la tâche
- L'organisateur peut relire, modifier ou compléter le mail avant de
  l'envoyer lui-même — rien ne part automatiquement
- La mise à jour du statut de disponibilité (confirmé / indisponible)
  reste **manuelle**, faite par l'organisateur une fois la réponse reçue
  (le mail ne capte pas de réponse automatique)

**Duplication d'un festival à l'autre**
- Lors de la duplication d'un projet (ex : Festival 2027 → 2028), les
  bénévoles (coordonnées, compétences, notes) sont recopiés avec le reste
  du projet plutôt que d'être ressaisis à chaque édition ; les
  assignations aux tâches et les statuts de disponibilité repartent
  cependant à zéro sur le nouveau projet, à réattribuer selon les besoins
  de l'édition suivante

### 7. Onglet "Réunion"
- **Ordre du jour**, généré automatiquement à partir de l'état actuel du
  projet, reprenant :
  - les tâches en retard
  - les tâches à venir prochainement
  - les tâches sans responsable
  - les disponibilités bénévoles encore "à confirmer"
  - les alertes budgétaires (dérapage coût/solde négatif)
  - plus une zone de **notes personnelles** en texte libre, ajoutable à la
    main pour des points non captés automatiquement
- **Compte-rendu**, sous forme de résumé automatique de l'activité du
  logiciel depuis la dernière réunion (tâches créées/modifiées, messages
  de chat, changements de statut, etc.), plus une zone de **notes
  personnelles** en texte libre, ajoutable à la main
- Un bouton **"Réunion terminée"** qui clôture la période en cours et fait
  redémarrer le compteur du prochain compte-rendu à partir de ce moment-là
- Pas de planification de date/heure de réunion dans le logiciel : ce
  point se gère par ailleurs (oralement, en dehors du logiciel)

### 8. Sauvegarde et export
- **Sauvegarde complète** : un bouton pour télécharger une copie de
  sauvegarde de l'ensemble des données (par exemple le fichier SQLite
  lui-même, ou un export structuré équivalent), utile en cas de problème
  ou avant une manipulation importante
- **Export du planning/Gantt** en PDF ou image, pour le partager en dehors
  du logiciel (ex : avec la commune, un partenaire)
- **Export des finances** en Excel/PDF (tableau de bord, totaux par
  catégorie), pour le partager avec un comptable ou un partenaire financier

## Contraintes de conception
- Interface simple et claire, utilisable par des non-techniciens
- Doit fonctionner correctement sur mobile (écran réduit) sans application
  séparée à installer (site "installable" en PWA si possible)
- Aucun coût récurrent : tout doit reposer sur des outils/services gratuits

## Annexe : données initiales à préencoder

Ces catégories et tâches sont fournies à titre de **jeu de données de départ**
pour le projet "Festival" (l'utilisateur les modifiera, en ajoutera et en
supprimera par la suite directement dans le logiciel une fois développé).
Claude Code doit prévoir un moyen de les insérer automatiquement au premier
lancement (script d'initialisation / fixture en base de données), sans que
l'utilisateur ait à les ressaisir à la main.

**Notation des échéances (relative au jour J)**
- `M-X` = X mois avant le jour J
- `J-X` = X jours avant le jour J
- `J-J` = le jour J lui-même (jour de l'événement)
- `J+X` = X jours après le jour J
- `Post-J` = après le jour J, sans échéance précise donnée (à positionner en
  dépendance après la tâche/catégorie logique la plus proche, ex : après
  "Démontage complet")

Les tâches en `M-X` ou `J-X` (avant le jour J) suivent la logique de
**planification à rebours**. Les tâches en `J+X` ou `Post-J` (après le jour
J) suivent la logique de **planification vers l'avant**, comme défini plus
haut.

### 1. Administratif & Légal
- M-12 : Création du dossier de présentation
- M-9 : Demandes d'autorisations (commune, domaine public)
- M-6 : Souscription des assurances (RC organisateur, annulation)
- M-3 : Dossier de sécurité (pompiers, police)
- M-1 : Déclarations des droits d'auteur (SABAM/SACEM)

### 2. Finances & Partenariats
- M-12 : Élaboration du budget prévisionnel
- M-10 : Dépôt des dossiers de subventions
- M-8 : Démarchage des sponsors et mécènes
- M-4 : Configuration et ouverture de la billetterie
- Post-J : Bilan financier et paiement des factures

### 3. Programmation Artistique
- M-12 : Repérage et prise de contact
- M-9 à M-6 : Négociation et signature des contrats (Booking)
- M-4 : Collecte des fiches techniques (Riders) et hospitality
- M-2 : Réservation des transports et hébergements artistes
- M-1 : Établissement du running order (horaires de passage)
- J-J : Accueil artistes et gestion des loges

### 4. Logistique & Technique
- M-9 : Réalisation du plan d'implantation (zones, secours, flux)
- M-6 : Devis et réservation (scène, tentes, sanitaires, barrières)
- M-4 : Devis technique (son, lumière, backline)
- M-2 : Planification des besoins en eau et électricité
- M-1 : Réservation du matériel divers (talkies-walkies, frigos)

### 5. Ressources Humaines (Bénévoles)
- M-4 : Ouverture des inscriptions bénévoles
- M-2 : Clôture des inscriptions et sélection
- M-1 : Assignation des postes et création des plannings
- J-7 : Briefing général et distribution des rôles/t-shirts
- J-J : Gestion du pointage et de la restauration du staff

### 6. Communication & Promotion
- M-8 : Création de l'identité visuelle (affiche)
- M-6 : Teasing et annonce des premiers noms
- M-4 : Lancement du site web et plan réseaux sociaux
- M-2 : Impression des supports (affiches, bâches, flyers)
- M-1 : Envoi des communiqués de presse

### 7. Exploitation (Food & Beverage)
- M-6 : Appel à candidatures et sélection des food trucks
- M-3 : Négociation avec les brasseurs/fournisseurs boissons
- M-2 : Commande du système de paiement (jetons/cashless) et éco-cups
- J-J : Gestion des stocks, approvisionnement des bars, comptage des caisses

### 8. Montage, Exploitation & Démontage
- J-5 à J-2 : Montage des infrastructures lourdes (scène, chapiteaux)
- J-1 : Installation technique, décoration, signalétique, arrivées boissons
- J-J : Ouverture des portes, coordination globale (régie)
- J+1 à J+2 : Démontage complet et nettoyage du site
- J+3 : État des lieux de sortie avec la commune
- J+14 : Débriefing post-mortem avec les organisateurs

## Étapes de développement suggérées (pour Claude Code)
1. Initialiser le projet FastAPI + base SQLite + structure de fichiers
2. Authentification (inscription, connexion, sessions) + gestion des
   comptes (organisateurs préencodés : François, Baptiste, Marina)
3. Gestion des projets : création, **sélecteur multi-projets**,
   **duplication** (avec redéfinition du jour J), isolation stricte des
   données entre projets
4. Modèle de données des tâches : catégories → tâches → sous-tâches,
   durée/dates, dépendances (parent → enfant), jour J fixe (planification
   à rebours avant / vers l'avant après), effet domino avec alerte
   bloquante, champs financiers, jalons
5. **Préchargement des données initiales** du festival (annexe) au premier
   lancement d'un nouveau projet
6. Intégration du diagramme de Gantt (Frappe Gantt ou équivalent) : zoom
   mois/semaine/jour/heure, ligne "aujourd'hui", glisser-déposer, code
   couleur, curseur d'avancement
7. Onglet "Suivi des tâches" (vue synthétique en retard/en cours/à venir)
   et filtres (par responsable, non attribué, par statut)
8. Onglet "Ressources" (bénévoles) : fiches, statuts de disponibilité,
   horaires individuels, détection de conflits, rapports imprimables,
   email pré-rempli de demande de disponibilité
9. Chat en temps réel par WebSocket (général + par tâche), mentions @nom,
   notifications push (uniquement pour les mentions)
10. Onglet "Finances" : champs sur les tâches, tableau de bord agrégé,
    courbes réelle/estimée avec ligne "aujourd'hui"
11. Onglet "Réunion" : ordre du jour et compte-rendu auto-générés, notes
    personnelles, bouton "Réunion terminée"
12. Sauvegarde téléchargeable + export Gantt (PDF/image) et finances
    (Excel/PDF)
13. Mise en forme responsive (mobile + PC), PWA installable, test sur
    petit écran
14. Préparation au déploiement gratuit (ex: Render.com)
