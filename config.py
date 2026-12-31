import os

DATABASE_PATH = os.environ.get("BANK_DB", "bank.db")
DOCUMENT_ROOT = os.environ.get("DOCUMENT_ROOT", "/srv/bank/documents")

SECRET_KEY = os.environ["FLASK_SECRET_KEY"]  # generate with: python -c "import secrets; print(secrets.token_hex(32))"
GATEWAY_USER = os.environ["GATEWAY_USER"]
GATEWAY_PASSWORD = os.environ["GATEWAY_PASSWORD"]
SIGNING_KEY = os.environ.get("SIGNING_KEY", "")

PARTNER_ENDPOINTS = {
    "cards": "https://cards.partner.internal/v1/status",
    "loans": "https://loans.partner.internal/v1/status",
}

SORT_COLUMNS = ("created_at", "amount", "id")
TRANSFER_LIMIT = 200000

SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
