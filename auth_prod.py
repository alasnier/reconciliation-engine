import time
import webbrowser
from urllib.parse import parse_qs, urlparse

import jwt
import requests

# --- CONFIGURATION PRODUCTION ---
APP_ID = "34a1b252-4857-4926-b970-ad6df23457b9"
PRIVATE_KEY_PATH = "private_prod.key"
REDIRECT_URI = "https://localhost:8000/callback"

print("Quelle banque veux-tu authentifier ?")
print("1. Fortuneo")
print("2. Crédit Agricole de Paris et d'Ile de France")
choix = input("Choix (1 ou 2) : ")

if choix == "1":
    ASPSP = {"name": "Fortuneo", "country": "FR"}
elif choix == "2":
    ASPSP = {"name": "Crédit Agricole de Paris et d'Ile de France", "country": "FR"}
else:
    print("Choix invalide.")
    exit()


def generate_jwt():
    with open(PRIVATE_KEY_PATH, "r") as f:
        private_key = f.read()
    payload = {"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": int(time.time()), "exp": int(time.time()) + 3600}
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": APP_ID})


token = generate_jwt()
headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

print("\n[1/3] Génération du lien de connexion bancaire...")
valid_until = int(time.time()) + (90 * 24 * 3600)
payload_auth = {"access": {"valid_until": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(valid_until))}, "aspsp": ASPSP, "state": "DM_PROD_90", "redirect_url": REDIRECT_URI}

auth_response = requests.post("https://api.enablebanking.com/auth", headers=headers, json=payload_auth)
auth_url = auth_response.json().get("url")

print("\n" + "=" * 60)
print(f" ACTION REQUISE : CONNEXION {ASPSP['name'].upper()}")
print("=" * 60)
print("1. Le navigateur va s'ouvrir.")
print("2. Connecte-toi et valide avec ton téléphone.")
print("3. À la fin, le navigateur affichera une erreur 'Site inaccessible'. C'est NORMAL.")
print("4. Copie l'URL complète dans la barre d'adresse et colle-la ci-dessous.")
print("=" * 60 + "\n")

time.sleep(2)
webbrowser.open(auth_url)

url_retour = input("Colle l'URL complète ici : ")

try:
    parsed_url = urlparse(url_retour)
    auth_code = parse_qs(parsed_url.query)["code"][0]
    print(f"\n[2/3] Code intercepté avec succès : {auth_code[:8]}...")
except Exception:
    print("[ERREUR] L'URL collée ne contient pas de code valide. Recommence.")
    exit()

print("[3/3] Création de la session et extraction de l'Account ID...")
session_payload = {"code": auth_code}
session_response = requests.post("https://api.enablebanking.com/sessions", headers=headers, json=session_payload)

if session_response.status_code == 200:
    data = session_response.json()
    session_id = data.get("session_id")
    comptes = data.get("accounts", [])

    print(f"\n[SUCCES ABSOLU] Connexion établie pour {ASPSP['name']} !")
    print("\n--- COPIE CES VARIABLES DANS TON FICHIER .env ---")
    prefix = "FORTUNEO" if choix == "1" else "CA"
    print(f"{prefix}_SESSION_ID={session_id}")
    for c in comptes:
        print(f"{prefix}_ACCOUNT_ID={c.get('uid')}  # IBAN: {c.get('account_id', {}).get('iban', 'Inconnu')}")
    print("-------------------------------------------------")
else:
    print(f"\n[ERREUR HTTP {session_response.status_code}] Échec.")
    print(session_response.text)
