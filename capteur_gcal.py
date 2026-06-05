import json
from datetime import datetime

from google.oauth2 import service_account
from googleapiclient.discovery import build

# --- CONFIGURATION INFRASTRUCTURE ---
SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]
SERVICE_ACCOUNT_FILE = "credentials.json"
CALENDAR_ID = "952e40170bed6dda5f85ccd27ce9ac458533fc98e02cf39de2359d66d836cf6c@group.calendar.google.com"

# --- MATRICE DE CORRESPONDANCE STATIQUE ---
CLIENT_DB = {
    "Baxter": {"nom_officiel": "Baxter Factory", "siret": "88783534600016"},
    "Fabien": {
        "nom_officiel": "Fabien FZ",
        "siret": "98765432100012",  # À remplacer par le vrai SIRET
    },
}


def get_gcal_service():
    """Authentification via le Compte de Service (Robot)"""
    creds = service_account.Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE, scopes=SCOPES
    )
    return build("calendar", "v3", credentials=creds)


def fetch_and_parse_events():
    service = get_gcal_service()

    # Appel API : On récupère les événements (ex: sur les 30 derniers jours, ou tout)
    # Pour le test, on prend les 10 derniers événements modifiés ou créés
    events_result = (
        service
        .events()
        .list(
            calendarId=CALENDAR_ID,
            maxResults=10,
            singleEvents=True,
            orderBy="startTime",
        )
        .execute()
    )

    events = events_result.get("items", [])
    duckdb_payload = []

    for event in events:
        # 1. Extraction brute
        event_id = event["id"]
        summary = event.get("summary", "")
        start_str = event["start"].get("dateTime")
        end_str = event["end"].get("dateTime")

        # Ignorer les événements d'une journée entière (sans heure précise)
        if not start_str or not end_str:
            continue

        # 2. Parsing du standard de saisie : "Client | Objectif"
        parts = [p.strip() for p in summary.split("|")]
        if len(parts) < 2:
            print(f"[REJET] Syntaxe invalide pour l'événement : {summary}")
            continue

        client_name = parts[0]

        # 3. Calculs et Enrichissement
        start_dt = datetime.fromisoformat(start_str.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(end_str.replace("Z", "+00:00"))
        duree_minutes = int((end_dt - start_dt).total_seconds() / 60)

        date_intervention = start_dt.strftime("%Y-%m-%d")

        # On cherche le client saisi dans la base. Si inconnu, on crée un objet par défaut.
        client_data = CLIENT_DB.get(
            client_name,
            {"nom_officiel": client_name + " (INCONNU)", "siret": "SIRET_INCONNU"},
        )

        montant_ht = round((duree_minutes / 60) * (500 / 7), 2)

        # 4. Formatage du Contrat de Données (DuckDB Payload)
        payload = {
            "event_id": event_id,
            "client": client_data["nom_officiel"],
            "siret": client_data["siret"],
            "date_intervention": date_intervention,
            "duree_minutes": duree_minutes,
            "montant_ht": montant_ht,
            "invoice_id": None,
            "status_facturation": None,
            "status_paiement": "En attente",
            "date_paiement": None,
            "verification_requise": False
            if client_data["siret"] != "SIRET_INCONNU"
            else True,
        }
        duckdb_payload.append(payload)

    return duckdb_payload


if __name__ == "__main__":
    data = fetch_and_parse_events()
    print(json.dumps(data, indent=4, ensure_ascii=False))
