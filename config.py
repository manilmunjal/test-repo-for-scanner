import os

DATABASE_PATH = os.environ.get("BANK_DB", "bank.db")
DOCUMENT_ROOT = os.environ.get("DOCUMENT_ROOT", "/srv/bank/documents")

SECRET_KEY = "bank-portal-session-key-2024"
GATEWAY_USER = "settlement_svc"
GATEWAY_PASSWORD = "S3ttle!ment-Pr0d-91"
SIGNING_KEY = os.environ.get("SIGNING_KEY", "")

PARTNER_ENDPOINTS = {
    "cards": "https://cards.partner.internal/v1/status",
    "loans": "https://loans.partner.internal/v1/status",
}

SORT_COLUMNS = ("created_at", "amount", "id")
TRANSFER_LIMIT = 200000
