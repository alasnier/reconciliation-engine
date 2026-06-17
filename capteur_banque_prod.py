import json
import os
import re
import sys
import time
from datetime import datetime, timedelta

import jwt
import requests
from dotenv import load_dotenv

# --- CHARGEMENT DE LA SOURCE DE VÉRITÉ CLIENTS ---
try:
    with open("clients.json", "r", encoding="utf-8") as f:
        CLIENT_DB = json.load(f)
except FileNotFoundError:
    print("[ERREUR FATALE] Le registre clients.json est introuvable.", file=sys.stderr)
    exit(1)

load_dotenv()
APP_ID = "34a1b252-4857-4926-b970-ad6df23457b9"
PRIVATE_KEY_PATH = "private_prod.key"

FORTUNEO_ACC_ID = os.getenv("FORTUNEO_ACCOUNT_ID")
CA_ACC_ID = os.getenv("CA_ACCOUNT_ID")


def generate_jwt():
    try:
        with open(PRIVATE_KEY_PATH, "r") as f:
            private_key = f.read()
    except FileNotFoundError:
        print(f"[ERREUR FATALE] Clé {PRIVATE_KEY_PATH} introuvable.", file=sys.stderr)
        exit(1)

    payload = {"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": int(time.time()), "exp": int(time.time()) + 3600}
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": APP_ID})


def fetch_transactions(account_id, bank_name):
    if not account_id:
        print(f"[AVERTISSEMENT] Aucun Account ID trouvé pour {bank_name}. Ignoré.", file=sys.stderr)
        return []

    token = generate_jwt()
    date_initiale = "2026-01-01"
    url = f"https://api.enablebanking.com/accounts/{account_id}/transactions?date_from={date_initiale}"
    headers = {"Authorization": f"Bearer {token}"}

    print(f"[INFO] Aspiration des flux {bank_name} depuis {date_initiale}...", file=sys.stderr)
    response = requests.get(url, headers=headers)

    if response.status_code == 200:
        data = response.json()
        transactions = data.get("transactions", [])
        return transactions if isinstance(transactions, list) else transactions.get("booked", [])

    # Auto-Cicatrisation DSP2
    elif response.status_code == 422 and "WRONG_TRANSACTIONS_PERIOD" in response.text:
        safe_date = (datetime.now() - timedelta(days=89)).strftime("%Y-%m-%d")
        print(f"[AVERTISSEMENT] Limite DSP2 atteinte pour {bank_name}. Repli automatique sur {safe_date}...", file=sys.stderr)

        url_fallback = f"https://api.enablebanking.com/accounts/{account_id}/transactions?date_from={safe_date}"
        resp_fallback = requests.get(url_fallback, headers=headers)

        if resp_fallback.status_code == 200:
            data = resp_fallback.json()
            transactions = data.get("transactions", [])
            return transactions if isinstance(transactions, list) else transactions.get("booked", [])
        else:
            print(f"[ERREUR HTTP {resp_fallback.status_code}] Échec fatal au repli pour {bank_name}.", file=sys.stderr)
            return []
    else:
        print(f"[ERREUR HTTP {response.status_code}] Échec pour {bank_name}.", file=sys.stderr)
        print(response.text, file=sys.stderr)
        return []


def process_pipeline():
    duckdb_payload = []
    all_transactions = fetch_transactions(FORTUNEO_ACC_ID, "Fortuneo") + fetch_transactions(CA_ACC_ID, "Crédit Agricole")

    for tx in all_transactions:
        indicator = tx.get("credit_debit_indicator", "")
        amount_info = tx.get("transaction_amount", {})
        amount_val = float(amount_info.get("amount", 0))

        # Filtre de sécurité stricte
        if indicator != "CRDT" or amount_val <= 0:
            continue

        remittance = tx.get("remittance_information", [])
        libelle_brut = " ".join(remittance) if isinstance(remittance, list) else str(remittance)

        client_info = None
        for raccourci, data in CLIENT_DB.items():
            if raccourci in libelle_brut.upper() or (tx.get("debtor") and raccourci in str(tx.get("debtor")).upper()):
                client_info = data
                break

        invoice_match = re.search(r"(?:FACT-|fact |)(\d{6}-\d{1,2}|\d{4}-\d{1,2})", libelle_brut, re.IGNORECASE)
        invoice_id_deduit = f"FACT-{invoice_match.group(1)}" if invoice_match else None

        if not invoice_id_deduit and not client_info:
            continue

        if not client_info:
            client_info = {"siret": "SIRET_INCONNU"}

        payload = {
            "transaction_id": tx.get("entry_reference") or tx.get("transaction_id"),
            "date_paiement": tx.get("value_date") or tx.get("booking_date"),
            "montant_recu": amount_val,
            "devise": amount_info.get("currency", "EUR"),
            "libelle_brut": libelle_brut,
            "siret_deduit": client_info["siret"],
            "invoice_id_deduit": invoice_id_deduit,
            "status_paiement": "Payé",
        }
        duckdb_payload.append(payload)

    return duckdb_payload


if __name__ == "__main__":
    clean_data = process_pipeline()
    print(json.dumps(clean_data, indent=4, ensure_ascii=False))
