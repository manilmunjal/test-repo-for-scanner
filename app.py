from flask import Flask, jsonify

import config
import db
from accounts import accounts
from admin import admin
from documents import documents
from payments import payments


def create_app():
    app = Flask(__name__)
    app.secret_key = config.SECRET_KEY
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
    create_app().run(host="0.0.0.0", port=5000, debug=True)
