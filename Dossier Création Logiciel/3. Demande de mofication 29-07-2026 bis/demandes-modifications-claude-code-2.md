# Demandes de modification — lot 2 (à donner à Claude Code)

Ce document fait suite à `demandes-modifications-claude-code.md` (lot 1,
déjà transmis à Claude Code). Il reprend à partir du point non encore
transmis à ce moment-là, et accueille les nouvelles demandes au fil des
tests.

**Note sur les captures d'écran** : comme pour le premier document, les
captures d'écran pertinentes sont intégrées directement ici (dans le
sous-dossier `captures2/`). Gardez ce sous-dossier avec ce fichier quand
vous le donnez à Claude Code.

---

## 1. ⚠️ URGENT — Risque de perte de données (système de fichiers éphémère sur Render gratuit)

**Problème identifié :** les services web gratuits de Render ont un système
de fichiers éphémère : tout fichier local (dont la base de données SQLite)
est effacé à chaque redéploiement, redémarrage, ou mise en veille du
service. Les services gratuits Render se mettent en veille après 15
minutes d'inactivité et redémarrent au prochain accès — ce qui signifie
que **toutes les données du logiciel (tâches, bénévoles, finances, etc.)
risquent d'être perdues à tout moment**, sans avertissement.

**Demande à donner à Claude Code (en priorité absolue) :**

> Le logiciel utilise actuellement une base de données SQLite stockée
> localement sur Render, dont le tier gratuit a un système de fichiers
> éphémère (les fichiers sont perdus à chaque redéploiement/redémarrage/
> mise en veille). Il faut donc :
>
> 1. **Vérifier immédiatement si des données ont déjà été perdues** suite
>    aux redéploiements effectués jusqu'ici.
> 2. **Proposer une solution de stockage persistante et 100% gratuite**
>    (pas d'option payante à envisager) : passer à un service de base de
>    données avec un vrai tier gratuit persistant (ex : Supabase, Neon,
>    Turso — comparer et choisir celui qui est le plus adapté à ce projet
>    et qui garantit une gratuité durable, pas seulement un essai limité
>    dans le temps).
> 3. **Migrer les données existantes** vers cette nouvelle solution une
>    fois choisie, sans perte.
> 4. **Mettre en place une sauvegarde automatique régulière** en plus (pas
>    seulement le bouton de sauvegarde manuel déjà prévu), pour se
>    prémunir contre toute perte future, quelle que soit la cause.

---

## 2. Aide à l'installation PWA + icône personnalisée "MIH"

**Icône retenue (validée, prête à l'emploi) :**

![Icône MIH finale](captures2/icon/icon-final-512.png)

Fichiers fournis dans `captures2/icon/` : `icon-final-512.png`,
`icon-final-192.png`, `icon-final-180-apple.png` (tailles standards pour
un manifeste PWA). Fond diagonal orange/rose inspiré du logo original
"Made in Hautrage", "MIH" en blanc.

**Demande à donner à Claude Code :**

> Deux ajouts :
>
> 1. **Icône personnalisée de l'application** : utiliser les fichiers
>    `icon-final-512.png`, `icon-final-192.png` et
>    `icon-final-180-apple.png` fournis (dans `captures2/icon/`) comme
>    icônes du manifeste PWA (`manifest.json` ou équivalent), pour qu'elle
>    apparaisse sur l'écran d'accueil du téléphone une fois l'application
>    installée, sur Android comme sur iPhone.
>
> 2. **Aide à l'installation, adaptée à l'appareil détecté** : afficher
>    dans l'application un petit message d'aide expliquant comment
>    installer l'app sur l'écran d'accueil, avec les instructions qui
>    correspondent à l'appareil de la personne :
>    - **Sur Android** : généralement un bandeau d'installation automatique
>      proposé par le navigateur — expliquer où cliquer si ce n'est pas
>      spontané.
>    - **Sur iPhone (Safari)** : pas d'installation automatique, il faut
>      guider explicitement l'utilisateur via "Partager → Sur l'écran
>      d'accueil".

---

## 3. Bug : la durée en semaine/mois ne s'affiche pas correctement sur le Gantt

**Capture d'écran du Gantt (barres anormalement courtes) :**

![Vue Gantt avec des barres très courtes malgré des durées en mois](captures2/gantt-vue-generale-barres-courtes.png)

**Capture d'écran du formulaire de la tâche concernée :**

![Tâche "Création du dossier de présentation" configurée avec une durée de 1 mois](captures2/tache-1-mois-formulaire.png)

**Demande à donner à Claude Code :**

> Bug constaté : la tâche "Création du dossier de présentation" est
> configurée avec une durée de **1 mois** (voir capture du formulaire),
> mais sur le diagramme de Gantt, sa barre s'affiche avec la largeur
> d'environ **1 jour seulement** — beaucoup trop courte par rapport à la
> durée réellement saisie. Ce problème touche plusieurs tâches qui ont une
> durée exprimée en semaine ou en mois.
>
> Corriger le calcul de la largeur des barres du Gantt pour qu'il prenne
> correctement en compte l'unité de durée choisie (heure/jour/semaine/
> mois) et pas seulement un nombre brut interprété par défaut en jours.
> Vérifier toutes les tâches existantes une fois corrigé, pour s'assurer
> qu'elles s'affichent avec la bonne largeur rétroactivement.

---

## 4. Uniformiser le style des 3 groupes de boutons (Échelle/Affichage/Couleur)

**Capture d'écran actuelle :**

![Échelle et Affichage en boutons, Couleur en menu déroulant](captures2/groupes-boutons-incoherents.png)

**Demande à donner à Claude Code :**

> Les 3 groupes au-dessus du Gantt (Échelle, Affichage, Couleur) sont
> maintenant bien séparés visuellement (bon point), mais utilisent deux
> styles différents : "Échelle" et "Affichage" sont des boutons, tandis
> que "Couleur" est un menu déroulant. Uniformiser en **boutons pour les
> trois groupes**, pour rester cohérent visuellement sur toute la barre
> d'outils.

---

## 5. Bug : lignes de tâches désalignées dans la colonne "Catégories / Tâches"

**Capture d'écran :**

![Lignes désalignées dans la colonne Catégories/Tâches, notamment "Commande du système de paiement", "Gestion des stocks" et "Installation technique"](captures2/lignes-desalignees-categories.png)

**Demande à donner à Claude Code :**

> Dans la colonne "Catégories / Tâches" du Gantt, certaines lignes de
> tâches ne sont pas alignées avec les autres (ex : "Commande du système
> de paiement (jetons/cashless) et éco-cups", "Gestion des stocks,
> approvisionnement des bars, comptage des caisses" dans la catégorie
> "Exploitation (Food & Beverage)", et "Installation technique,
> décoration, signalétique, arrivées boissons" dans la catégorie
> "Montage, Exploitation & Démontage"). Ces lignes semblent décalées par
> rapport aux autres tâches de la même catégorie, probablement à cause de
> la longueur du texte qui pousse la mise en page différemment.
>
> Corriger pour que toutes les lignes de tâches soient alignées de façon
> identique et cohérente, quelle que soit la longueur du nom de la tâche
> (avec un retour à la ligne ou une troncature propre si le texte est trop
> long pour la largeur de colonne, plutôt qu'un décalage).

---

## 6. Bug : impossible d'installer l'application sur Android (bloquée par Google Play Protect)

**Capture 1 — message de blocage :**

![Google Play Protect bloque l'installation, message "Appli non sécurisée bloquée", app conçue pour une version plus ancienne d'Android sans les derniers dispositifs de confidentialité](captures2/install-android-play-protect-bloque.jpeg)

**Capture 2 — notification d'échec :**

![Notification Samsung Browser "Impossible d'installer l'application Web"](captures2/install-android-notification-echec.jpeg)

**Demande à donner à Claude Code :**

> Sur un smartphone Android (Samsung, navigateur Samsung Internet),
> tentative d'installation de l'application sur l'écran d'accueil (via le
> PWA) : Google Play Protect bloque l'installation avec le message "Appli
> non sécurisée bloquée" / "Cette application a été conçue pour une
> version plus ancienne d'Android et n'inclut pas les derniers dispositifs
> de protection de la confidentialité", et une notification "Impossible
> d'installer l'application Web" apparaît juste avant.
>
> Ce comportement est inhabituel pour une simple installation PWA via
> "Ajouter à l'écran d'accueil" — ce type de blocage par Google Play
> Protect concerne normalement l'installation de vrais fichiers
> d'application (APK), pas un ajout d'écran d'accueil classique. Vérifier
> la configuration du manifeste PWA (`manifest.json`), notamment :
> - la présence et la validité de tous les champs requis (name,
>   short_name, icons aux bonnes tailles, start_url, display, etc.)
> - qu'aucun mécanisme d'installation non standard (ex : génération d'un
>   APK via un outil comme Bubblewrap/TWA) n'a été mis en place par erreur
>   à la place d'une simple PWA installable par le navigateur
> - que l'icône personnalisée "MIH" ajoutée récemment est bien intégrée
>   sans casser la validité du manifeste

---

## 7. Barre de recherche pour assigner un organisateur/bénévole à une tâche

**Capture d'écran du formulaire actuel :**

![Formulaire de tâche avec menu déroulant "Personnes assignées"](captures2/formulaire-tache-assignation-menu-deroulant.png)

**Demande à donner à Claude Code :**

> Dans le formulaire de tâche, la section "Personnes assignées
> (exécution)" utilise actuellement un simple menu déroulant, ce qui
> oblige à faire défiler toute la liste pour trouver la bonne personne.
> Remplacer par un champ de **recherche avec autocomplétion** : taper
> quelques lettres (ex : "tan") affiche directement les personnes
> correspondantes (ex : "Tanguy") dans une liste filtrée, pour cliquer
> dessus plutôt que de chercher dans un long menu déroulant. Utile dès que
> le nombre de bénévoles et organisateurs devient important (jusqu'à une
> centaine ou plus).
>
> Le même principe peut s'appliquer à la section "Responsable(s)
> (organisateur)" si elle venait à contenir beaucoup plus de noms à
> l'avenir, mais avec 5-6 organisateurs maximum prévus, ce n'est pas
> urgent pour cette liste-là.

---

## 8. Chat de la tâche intégré directement dans la fenêtre de la tâche

**Capture d'écran du formulaire actuel :**

![Formulaire de tâche avec le bouton "Chat de la tâche" en bas](captures2/formulaire-tache-bouton-chat.png)

**Capture d'écran de ce qui s'affiche actuellement en cliquant sur ce bouton :**

![Le clic ouvre la page Chat globale avec un onglet séparé pour la tâche, au lieu de rester dans la fiche de la tâche](captures2/chat-onglet-tache-separe.png)

**Précision du fonctionnement attendu :**

> Le chat par tâche existe bien techniquement (on le voit ici sous forme
> d'onglet à côté de "Général"), ce n'est donc pas à recréer. Le problème
> est uniquement que cliquer sur "Chat de la tâche" depuis la fiche de la
> tâche fait sortir vers la page "Chat" globale (avec ses onglets
> Général/tâche), plutôt que d'afficher la conversation directement dans
> la fiche elle-même.
>
> Rappel du fonctionnement voulu pour les mentions : quand quelqu'un est
> mentionné (@nom) dans le chat d'une tâche, il doit voir cette mention
> apparaître dans le chat général (section "mentions non lues", déjà
> définie), puis se rendre dans le chat de cette tâche précise pour en
> discuter — ce qui reste cohérent avec l'onglet séparé visible ici. La
> seule chose à corriger, c'est l'accès **depuis la fiche de la tâche**,
> qui doit intégrer le chat sur place plutôt que d'ouvrir cette page à
> part.

**Demande à donner à Claude Code :**

> Deux problèmes avec le bouton "Chat de la tâche" dans le formulaire de
> détail d'une tâche :
>
> 1. **Bug** : actuellement, cliquer sur ce bouton renvoie vers la page
>    "Chat" globale (avec ses onglets Général / nom de la tâche), au lieu
>    de rester sur la fiche de la tâche. Le chat par tâche fonctionne déjà
>    correctement en tant que tel (onglet dédié visible dans la page
>    Chat) — ce n'est que l'accès depuis la fiche de tâche qui est à
>    corriger.
>
> 2. **Intégrer le chat directement dans la fenêtre de la tâche** : le
>    fil de discussion de cette tâche doit s'afficher **directement en bas
>    de la fenêtre de détail de la tâche** (sous les champs financiers),
>    avec un champ pour écrire un message sans quitter la fiche. L'onglet
>    séparé dans la page "Chat" globale peut continuer d'exister en plus
>    (pour y accéder autrement, ex : depuis les mentions non lues), mais
>    l'accès depuis la fiche de tâche elle-même ne doit plus faire changer
>    de page.
