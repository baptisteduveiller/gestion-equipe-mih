import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

DATABASE_PATH = DATA_DIR / "app.db"
DATABASE_URL = f"sqlite:///{DATABASE_PATH}"

# Clé de session : persistée dans un fichier local pour rester stable entre
# redémarrages (sinon toutes les sessions seraient invalidées à chaque reboot).
_SECRET_FILE = DATA_DIR / "secret.key"
if _SECRET_FILE.exists():
    SECRET_KEY = _SECRET_FILE.read_text().strip()
else:
    SECRET_KEY = secrets.token_hex(32)
    _SECRET_FILE.write_text(SECRET_KEY)

# Fonctions masquées dans l'interface (décision de Baptiste, 15/11/2026).
# Rien n'est supprimé : les données restent en base et le code reste en place.
# Pour réafficher une fonction, la retirer de cet ensemble.
#   "finances" : onglet Finances + champs coût/revenu de la fiche de tâche
#   "reunion"  : onglet Réunion (ordre du jour, compte-rendu, export PDF)
HIDDEN_TABS = {"finances", "reunion"}

# Inscription libre (/register) : désactivée. Les comptes sont créés par un
# administrateur (page Membres), qui transmet un lien de connexion à usage
# unique. Exception : tant qu'aucun compte n'existe, la première inscription
# reste possible (elle devient administrateur).
OPEN_REGISTRATION = False

# Envoi d'e-mails (codes de confirmation, mot de passe oublié) via SMTP.
# Les identifiants ne sont JAMAIS dans le code : ils se saisissent dans les
# variables d'environnement de Render (SMTP_USER, SMTP_PASSWORD). Pour Gmail,
# SMTP_PASSWORD est un « mot de passe d'application », pas le mot de passe du
# compte. Sans ces variables, l'envoi est désactivé (le lien généré par un
# administrateur reste disponible en secours).
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "").strip()
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "").replace(" ", "")
MAIL_FROM_NAME = os.environ.get("MAIL_FROM_NAME", "Made in Hautrage – Organisation")
# Adresse publique de l'application, utilisée pour les liens placés dans les e-mails.
APP_URL = os.environ.get("APP_URL", "https://gestion-equipe.onrender.com").strip().rstrip("/")
# Développement local uniquement : affiche le code dans la console au lieu
# de l'envoyer (ne JAMAIS activer en production).
MAIL_CONSOLE = os.environ.get("MAIL_CONSOLE") == "1"

# Sites autorisés à envoyer le formulaire « Devenir bénévole » à l'application
# (CORS). Ajouter ici l'adresse du site quand elle change.
PUBLIC_FORM_ORIGINS = [
    "https://madeinhautrage.be",
    "https://www.madeinhautrage.be",
    "https://mih.waltec.be",
]
extra = os.environ.get("PUBLIC_FORM_ORIGINS")
if extra:
    PUBLIC_FORM_ORIGINS += [o.strip() for o in extra.split(",") if o.strip()]

# Adresse affichée dans le texte de confidentialité pour exercer ses droits
# (accès, correction, suppression). Par défaut : l'adresse d'envoi des mails.
PRIVACY_CONTACT_EMAIL = os.environ.get("PRIVACY_CONTACT_EMAIL", "").strip() or SMTP_USER

# Google Drive : les dossiers du planning (catégories > tâches > sous-tâches)
# sont créés dans le Drive du festival. Les identifiants ne sont JAMAIS dans le
# code : ils se saisissent dans les variables d'environnement de Render. Sans
# elles, la fonction est simplement inactive. Voir tools/drive_authorize.py.
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
GOOGLE_REFRESH_TOKEN = os.environ.get("GOOGLE_REFRESH_TOKEN", "").strip()
# Dossier du Drive qui contiendra un dossier par édition (identifiant visible
# dans l'adresse du dossier). Vide = à la racine du Drive.
DRIVE_ROOT_FOLDER_ID = os.environ.get("DRIVE_ROOT_FOLDER_ID", "").strip()
# Sauvegardes automatiques de nuit. Décision de Baptiste : elles partent dans son
# Drive PERSONNEL, pour que personne côté festival (organisateurs, ni même le
# compte du festival) ne puisse les toucher. Pour cela, une 2e autorisation Google
# est donnée avec son compte, limitée aux seuls fichiers que l'application y crée
# (portée « drive.file »). Sans ce jeton, les sauvegardes vont dans un dossier
# « MIH – Sauvegardes » du Drive du festival (moins protégé). On garde les
# BACKUP_KEEP dernières copies.
BACKUP_GOOGLE_REFRESH_TOKEN = os.environ.get("BACKUP_GOOGLE_REFRESH_TOKEN", "").strip()
BACKUP_KEEP = int(os.environ.get("BACKUP_KEEP", "30"))

# Organisateurs à préencoder au premier démarrage
INITIAL_ORGANIZERS = [
    {"name": "François", "email": "francois@example.com"},
    {"name": "Baptiste", "email": "baptiste@example.com"},
    {"name": "Marina", "email": "marina@example.com"},
]
DEFAULT_ADMIN_PASSWORD = "changeme123"

# Compte protégé : ne peut jamais perdre son rôle admin ni être supprimé
# (voir app/services/bootstrap.py: ensure_protected_account)
PROTECTED_ACCOUNT_EMAIL = "baptiste@example.com"

VAPID_PRIVATE_KEY_FILE = DATA_DIR / "vapid_private.pem"
VAPID_PUBLIC_KEY_FILE = DATA_DIR / "vapid_public.txt"
