# Déploiement

## En local (déjà fonctionnel)

```bash
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

L'application est ensuite accessible sur `http://localhost:8000` (ou
`http://<IP-de-la-machine>:8000` depuis un autre appareil du même réseau,
téléphone compris).

## Sur Render.com (plan payant "Starter" + disque persistant)

Choix retenu : le plan gratuit de Render n'offrant pas de disque persistant
(la base SQLite serait réinitialisée à chaque redéploiement), on utilise le
plan **Starter** (~7$/mois) avec un disque persistant de 1 Go (~1$/mois)
attaché au dossier `data/`, qui contient la base SQLite.

1. Créez un compte sur render.com et renseignez un moyen de paiement (requis
   à partir du plan Starter).
2. Poussez ce dossier sur un dépôt GitHub/GitLab.
3. Sur Render : "New +" → "Blueprint" → sélectionnez le dépôt. Le fichier
   `render.yaml` fourni configure automatiquement le service : plan
   `starter`, disque persistant de 1 Go monté sur `data/`, build et commande
   de démarrage.
4. Le premier déploiement prend quelques minutes. L'app sera accessible sur
   une URL du type `https://gestion-equipe.onrender.com`.
5. Vérifiez dans l'onglet "Disks" du service Render que le disque `data`
   est bien attaché avant de considérer les données comme sûres.

Avec cette configuration, le fichier `data/app.db` survit aux redéploiements
et aux redémarrages du service. Le bouton "Sauvegarde" de l'application
reste recommandé pour des copies de sécurité ponctuelles (avant une
manipulation importante, par exemple), mais n'est plus le seul rempart
contre la perte de données.
