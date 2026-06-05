import time

import jwt
import requests

# --- CONFIGURATION ---
APP_ID = "da7b44fd-fa7c-43c5-af80-a36f55a16512"
PRIVATE_KEY_PATH = "private.key"

# 1. Lecture de la clé privée
try:
    with open(PRIVATE_KEY_PATH, "r") as f:
        private_key = f.read()
except FileNotFoundError:
    print(f"[ERREUR FATALE] Le fichier {PRIVATE_KEY_PATH} est introuvable.")
    print("Vérifie que la clé téléchargée est bien dans ce dossier et renommée.")
    exit()


# 2. Le Moteur de Signature (JWT RS256)
def generate_jwt():
    payload = {
        "iss": "enablebanking.com",
        "aud": "api.enablebanking.com",
        "iat": int(time.time()),
        "exp": int(time.time()) + 3600,  # Valide 1 heure
    }
    headers = {"kid": APP_ID}

    # Encodage asymétrique avec ta clé RSA
    return jwt.encode(payload, private_key, algorithm="RS256", headers=headers)


# 3. Le Test de Frappe API
def tester_connexion():
    print("[INFO] Génération du jeton cryptographique...")
    token = generate_jwt()

    print("[INFO] Interrogation de l'API Enable Banking (Liste des banques)...")
    url = "https://api.enablebanking.com/aspsps"
    headers = {"Authorization": f"Bearer {token}"}

    response = requests.get(url, headers=headers)

    if response.status_code == 200:
        banques = response.json().get("aspsps", [])
        print(
            f"\n[SUCCES TOTAL] Connexion établie ! {len(banques)} banques disponibles dans la Sandbox."
        )
        print("Voici les 3 premières banques trouvées :")
        for b in banques[:3]:
            print(f" -> {b['name']} (Pays: {b['country']})")
    else:
        print(f"\n[ECHEC] Erreur {response.status_code} rejetée par le serveur.")
        print(response.text)


if __name__ == "__main__":
    tester_connexion()
