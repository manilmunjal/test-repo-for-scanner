import os

from flask import Flask, jsonify
from flask_wtf.csrf import CSRFProtect

import config
import db
from accounts import accounts
from admin import admin
from documents import documents
from extensions import limiter
from payments import payments

csrf = CSRFProtect()


def create_app():
    app = Flask(__name__)
    app.secret_key = config.SECRET_KEY
    app.config.update(
        SESSION_COOKIE_SECURE=config.SESSION_COOKIE_SECURE,
        SESSION_COOKIE_HTTPONLY=config.SESSION_COOKIE_HTTPONLY,
        SESSION_COOKIE_SAMESITE=config.SESSION_COOKIE_SAMESITE,
    )
    csrf.init_app(app)
    limiter.init_app(app)
    app.register_blueprint(accounts, url_prefix="/accounts")
    app.register_blueprint(payments, url_prefix="/payments")
    app.register_blueprint(documents, url_prefix="/documents")
    app.register_blueprint(admin, url_prefix="/admin")

    @app.teardown_appcontext
    def close_connection(_error):
        db.close()

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    return app


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    create_app().run(host="0.0.0.0", port=5000, debug=debug)
