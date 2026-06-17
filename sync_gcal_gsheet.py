import json
import sys
from datetime import datetime

from google.oauth2 import service_account
from googleapiclient.discovery import build

# --- CHARGEMENT DE LA SOURCE DE VÉRITÉ CLIENTS ---
try:
    with open("clients.json", "r", encoding="utf-8") as f:
        CLIENT_DB = json.load(f)
except FileNotFoundError:
    print("[ERREUR FATALE] Le registre clients.json est introuvable.", file=sys.stderr)
    exit(1)

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly", "https://www.googleapis.com/auth/spreadsheets"]
SERVICE_ACCOUNT_FILE = "credentials.json"
CALENDAR_ID = "952e40170bed6dda5f85ccd27ce9ac458533fc98e02cf39de2359d66d836cf6c@group.calendar.google.com"
SPREADSHEET_ID = "1mZ2fZsEdY4DWn9EOd4qnB4JvmQs71EqoaUiTHkxp38g"
SHEET_RANGE = "Feuille 1!A:L"  # Ajuste le nom de l'onglet si nécessaire


def get_services():
    creds = service_account.Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE, scopes=SCOPES)
    return build("calendar", "v3", credentials=creds), build("sheets", "v4", credentials=creds)


def fetch_existing_event_ids(sheet_service):
    try:
        result = sheet_service.spreadsheets().values().get(spreadsheetId=SPREADSHEET_ID, range=SHEET_RANGE).execute()
        rows = result.get("values", [])
        # On suppose que event_id est dans la colonne A (index 0)
        return {row[0] for row in rows if row}
    except Exception as e:
        print(f"[ERREUR] Impossible de lire le GSheet : {e}", file=sys.stderr)
        return set()


def sync_calendar_to_sheet():
    calendar_service, sheet_service = get_services()
    existing_ids = fetch_existing_event_ids(sheet_service)

    debut_annee = "2025-10-01T00:00:00Z"
    events_result = calendar_service.events().list(calendarId=CALENDAR_ID, timeMin=debut_annee, singleEvents=True, orderBy="startTime").execute()
    events = events_result.get("items", [])

    new_rows = []

    for event in events:
        event_id = event["id"]
        if event_id in existing_ids:
            continue  # Déjà présent dans le registre

        summary = event.get("summary", "")
        start_str = event.get("start", {}).get("dateTime")
        end_str = event.get("end", {}).get("dateTime")

        if not start_str or not end_str:
            continue

        parts = [p.strip() for p in summary.split("|")]
        if len(parts) < 2:
            print(f"[REJET] Syntaxe invalide GCal : {summary}", file=sys.stderr)
            continue

        client_name = parts[0]
        start_dt = datetime.fromisoformat(start_str.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(end_str.replace("Z", "+00:00"))
        duree_minutes = int((end_dt - start_dt).total_seconds() / 60)
        date_intervention = start_dt.strftime("%Y-%m-%d")

        client_data = CLIENT_DB.get(client_name, {"nom_officiel": client_name + " (INCONNU)", "siret": "SIRET_INCONNU"})
        montant_ht = round((duree_minutes / 60) * (500 / 7), 2)
        verification_requise = "FALSE" if client_data["siret"] != "SIRET_INCONNU" else "TRUE"

        # Ligne formatée pour GSheet (Ordre de tes colonnes)
        new_row = [event_id, client_data["nom_officiel"], client_data["siret"], date_intervention, duree_minutes, montant_ht, "", "", "En attente", "", "", verification_requise]
        new_rows.append(new_row)

    if new_rows:
        body = {"values": new_rows}
        sheet_service.spreadsheets().values().append(spreadsheetId=SPREADSHEET_ID, range=SHEET_RANGE, valueInputOption="USER_ENTERED", body=body).execute()
        print(f"[SUCCES] {len(new_rows)} nouvelles interventions ajoutées au GSheet.", file=sys.stderr)
    else:
        print("[INFO] Aucun nouvel événement à synchroniser.", file=sys.stderr)


if __name__ == "__main__":
    sync_calendar_to_sheet()
