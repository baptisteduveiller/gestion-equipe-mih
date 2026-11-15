"""Instance Jinja2Templates partagée par tous les routeurs.

Expose aussi `ASSET_V`, une valeur qui change à chaque redémarrage du
serveur (donc à chaque déploiement) : utilisée en paramètre `?v=...` sur
les fichiers JS/CSS statiques pour forcer le navigateur à retélécharger la
version à jour plutôt que de garder une ancienne copie en cache. Un
véritable bug s'est produit en production sans ce mécanisme : un
navigateur gardait une version de gantt.js vieille de plusieurs
déploiements, provoquant des erreurs JS (éléments HTML introuvables)
qu'un simple rechargement forcé (Ctrl+Maj+R) ne suffisait pas à corriger.
"""

import time

from fastapi.templating import Jinja2Templates

from app.config import BASE_DIR, HIDDEN_TABS

templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))
templates.env.globals["ASSET_V"] = str(int(time.time()))
templates.env.globals["HIDDEN_TABS"] = HIDDEN_TABS
