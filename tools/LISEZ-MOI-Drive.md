# Brancher le Drive du festival (à faire une seule fois)

Résultat : le planning crée tout seul, dans le Drive du festival, un dossier par
édition, par catégorie, par tâche et par sous-tâche. Chaque fiche de tâche montre
le contenu de son dossier. Les dossiers sont renommés avec le planning, jamais
supprimés. À faire une fois que le compte `madeinhautrage@gmail.com` est prêt.

## 1. Créer l'accès chez Google (≈ 10 minutes)

1. Aller sur https://console.cloud.google.com et se connecter avec `madeinhautrage@gmail.com`.
2. En haut : **Sélectionner un projet → Nouveau projet** → nom « MIH Gestion » → Créer.
3. Menu **API et services → Bibliothèque** → chercher **Google Drive API** → **Activer**.
4. **API et services → Écran de consentement OAuth** :
   - type d'utilisateur : **Externe** ; nom de l'application « MIH Gestion » ; e-mail d'assistance = le Gmail du festival ;
   - ajouter le Gmail du festival comme utilisateur de test ;
   - puis **Publier l'application** (statut « En production »). C'est indispensable :
     en mode « Test », l'autorisation expire au bout de 7 jours.
5. **API et services → Identifiants → Créer des identifiants → ID client OAuth** →
   type **Application de bureau** → noter l'**ID client** et le **code secret**.

## 2. Donner l'autorisation (sur ton ordinateur)

```powershell
venv\Scripts\python.exe tools\drive_authorize.py
```

Le script demande l'ID client et le code secret, ouvre une page Google (connexion
avec le compte du festival ; si Google affiche « application non vérifiée »,
choisir **Paramètres avancés → Accéder à MIH Gestion**, c'est normal : c'est notre
propre application), puis affiche trois lignes à copier.

## 3. Les saisir dans Render

Render → le service de l'application → **Environment** → ajouter :

| Variable | Valeur |
|---|---|
| `GOOGLE_CLIENT_ID` | affichée par le script |
| `GOOGLE_CLIENT_SECRET` | affichée par le script |
| `GOOGLE_REFRESH_TOKEN` | affichée par le script |
| `DRIVE_ROOT_FOLDER_ID` | (facultatif) identifiant d'un dossier du Drive qui contiendra les dossiers d'édition : on le voit à la fin de son adresse, `drive.google.com/drive/folders/XXXX` |

Ces valeurs ne se mettent jamais dans un document, un message ou le code.

## 4. Créer les dossiers

Dans l'application : **Planning → ⋯ Plus → 📁 Créer les dossiers dans le Drive**.
Les nouvelles tâches créent ensuite leur dossier automatiquement. Pour que
l'équipe voie les dossiers, partager le dossier racine avec les organisateurs
depuis le Drive (clic droit → Partager).

## Si ça ne marche plus

Si Google retire l'autorisation (mot de passe du compte changé, accès révoqué),
l'application continue de fonctionner sans le Drive ; relancer l'étape 2 et
remplacer `GOOGLE_REFRESH_TOKEN`.

---

# Sauvegardes de nuit dans TON Drive personnel (recommandé)

Chaque nuit (entre 2 h et 6 h), l'application envoie une copie complète (base de
données + photos) dans un dossier « MIH – Sauvegardes ». On garde les 30
dernières ; les plus anciennes vont à la corbeille du Drive (récupérables 30 jours).

Pourquoi ton Drive personnel : personne côté festival (organisateurs, ni même le
compte du festival) ne peut y toucher. Cette 2e autorisation est limitée aux
seuls fichiers que l'application y crée : elle ne voit rien d'autre dans ton Drive.

1. Même « ID client » que ci-dessus (rien de nouveau à créer chez Google).
2. Lancer à nouveau l'outil et choisir **2** :

```powershell
venv\Scripts\python.exe tools\drive_authorize.py
```

   Connecte-toi avec **ton compte personnel**. Google affichera « application non
   vérifiée » : **Paramètres avancés → Accéder à MIH Gestion**.
3. Le jeton n'est jamais affiché : l'outil le copie dans le presse-papiers. Dans Render → Environment, crée la variable et colle-le (Ctrl+V) :

| Variable | Valeur |
|---|---|
| `BACKUP_GOOGLE_REFRESH_TOKEN` | affichée par le script (choix 2) |
| `BACKUP_KEEP` | (facultatif) nombre de copies gardées, 30 par défaut |

`GOOGLE_CLIENT_ID` et `GOOGLE_CLIENT_SECRET` doivent aussi être saisis (mêmes
valeurs que pour les dossiers du planning). La première sauvegarde part quelques
minutes après le redémarrage. Le bouton « Sauvegarder maintenant » (administrateurs)
et l'état de la dernière copie sont sur la page **Sauvegarde** de l'application.

Si `BACKUP_GOOGLE_REFRESH_TOKEN` est absent mais que le Drive du festival est
branché, les sauvegardes vont dans un dossier du Drive du festival (moins protégé).
