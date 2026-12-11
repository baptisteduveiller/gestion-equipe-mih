r"""Autorise l'application à créer des dossiers dans le Drive du festival.

À lancer UNE FOIS, sur ton ordinateur, par la personne qui gère le compte Google
du festival. Le mot de passe Google se saisit uniquement dans la page de Google,
jamais ici. Le script affiche à la fin un « jeton de rafraîchissement » à copier
dans les variables d'environnement de Render (GOOGLE_REFRESH_TOKEN). Il ne
l'enregistre nulle part.

Avant : créer dans console.cloud.google.com un « ID client OAuth » de type
« Application de bureau » (voir le guide fourni par Claude), activer l'API Google
Drive, et publier l'écran de consentement « en production » (sinon le jeton
expire au bout de 7 jours).

    venv\Scripts\python.exe tools\drive_authorize.py
"""

import getpass
import http.server
import subprocess
import threading
import urllib.parse
import webbrowser

import requests

PORT = 8766
SCOPE_PLANNING = "https://www.googleapis.com/auth/drive"            # dossiers du planning (Drive du festival)
SCOPE_BACKUP = "https://www.googleapis.com/auth/drive.file"        # sauvegardes : seulement les fichiers créés par l'application


def main():
    print("Que veux-tu autoriser ?")
    print("  1 = les dossiers du planning (à faire avec le compte du FESTIVAL)")
    print("  2 = les sauvegardes de nuit (à faire avec le Drive PERSONNEL de Baptiste)")
    backup = input("Choix (1 ou 2) : ").strip() == "2"
    client_id = input("ID client Google : ").strip()
    client_secret = getpass.getpass("Code secret du client Google (rien ne s'affiche quand tu colles, c'est normal) : ").strip()
    redirect = f"http://127.0.0.1:{PORT}/"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPE_BACKUP if backup else SCOPE_PLANNING, "access_type": "offline", "prompt": "consent",
    })
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result["code"] = (q.get("code") or [None])[0]
            result["error"] = (q.get("error") or [None])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>C'est bon, tu peux fermer cette page et revenir au terminal.</h2>".encode("utf-8"))
            threading.Thread(target=self.server.shutdown, daemon=True).start()

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", PORT), Handler)
    print("\nUne page Google va s'ouvrir. Connecte-toi avec le compte du festival et accepte.")
    webbrowser.open(url)
    server.serve_forever()

    if not result.get("code"):
        raise SystemExit(f"Autorisation refusée ou annulée ({result.get('error')}).")
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "code": result["code"], "client_id": client_id, "client_secret": client_secret,
        "redirect_uri": redirect, "grant_type": "authorization_code",
    }, timeout=30)
    data = r.json()
    if "refresh_token" not in data:
        raise SystemExit(f"Google n'a pas donné de jeton : {data.get('error_description') or data}")
    token = data["refresh_token"]
    # Le jeton n'est JAMAIS affiché à l'écran (pour éviter qu'il se retrouve dans une
    # capture d'écran) : il est copié dans le presse-papiers, à coller dans Render.
    try:
        subprocess.run(["clip"], input=token.encode("ascii"), check=True)
    except (OSError, subprocess.CalledProcessError):
        raise SystemExit("Impossible de copier le jeton dans le presse-papiers : relance l'outil.")
    name = "BACKUP_GOOGLE_REFRESH_TOKEN" if backup else "GOOGLE_REFRESH_TOKEN"
    print(f"\nLe jeton est dans ton presse-papiers (il commence par {token[:4]}…). Aucune valeur n'est affichée.")
    print(f"Dans Render > Environment, crée la variable {name} et colle (Ctrl+V) comme valeur.")
    if not backup:
        print("Ajoute aussi GOOGLE_CLIENT_ID et GOOGLE_CLIENT_SECRET : ce sont les valeurs que tu viens de saisir ici")
        print("(tu les as dans ton gestionnaire de mots de passe).")
    print("Puis efface ton presse-papiers en copiant n'importe quel autre texte.")


if __name__ == "__main__":
    main()
