import json
import sys

from google.oauth2 import service_account
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
SERVICE_ACCOUNT_FILE = "credentials.json"
SPREADSHEET_ID = "1mZ2fZsEdY4DWn9EOd4qnB4JvmQs71EqoaUiTHkxp38g"
SHEET_RANGE = "Feuille 1!A:L"  # Ajuste le nom de l'onglet si nécessaire


def fetch_gsheet_data():
    creds = service_account.Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE, scopes=SCOPES)
    service = build("sheets", "v4", credentials=creds)

    try:
        result = service.spreadsheets().values().get(spreadsheetId=SPREADSHEET_ID, range=SHEET_RANGE).execute()
        rows = result.get("values", [])
    except Exception as e:
        print(f"[ERREUR FATALE] Impossible de lire le GSheet : {e}", file=sys.stderr)
        exit(1)

    if not rows:
        return []

    headers = rows[0]
    duckdb_payload = []

    for row in rows[1:]:
        # Protection contre les lignes incomplètes
        row_data = row + [""] * (len(headers) - len(row))

        # On ne garde que les factures dont l'event_id existe
        if not row_data[0]:
            continue

        payload = {
            "event_id": row_data[0],
            "client": row_data[1],
            "siret": row_data[2],
            "date_intervention": row_data[3],
            "duree_minutes": int(row_data[4]) if row_data[4].isdigit() else 0,
            "montant_ht": float(row_data[5].replace(",", ".")) if row_data[5] else 0.0,
            "invoice_id": row_data[6] if row_data[6] else None,
            "status_facturation": row_data[7] if row_data[7] else None,
            "status_paiement": row_data[8],
            "date_paiement": row_data[9] if row_data[9] else None,
            "verification_requise": row_data[11] == "TRUE",
        }
        duckdb_payload.append(payload)

    return duckdb_payload


if __name__ == "__main__":
    clean_data = fetch_gsheet_data()
    print(json.dumps(clean_data, indent=4, ensure_ascii=False))
