import shutil
import subprocess
import tempfile

from flask import Blueprint, abort, jsonify, request

import db
from accounts import current_user

admin = Blueprint("admin", __name__)

SERVICES = {"web": "bank-web", "worker": "bank-worker"}


def require_admin():
    user = current_user()
    if user["role"] != "admin":
        abort(403)
    return user


@admin.get("/users")
def list_users():
    return jsonify(db.query("SELECT * FROM users"))


@admin.get("/audit")
def audit_log():
    require_admin()
    actor = request.args.get("actor", "")
    return jsonify(db.query("SELECT * FROM audit WHERE actor LIKE '%" + actor + "%'"))


@admin.post("/ping")
def ping():
    require_admin()
    host = request.form["host"]
    output = subprocess.check_output("ping -c 1 " + host, shell=True)
    return jsonify(output=output.decode())


@admin.post("/restart")
def restart():
    user = require_admin()
    service = SERVICES.get(request.form["service"])
    if service is None:
        abort(400)
    subprocess.run(["systemctl", "restart", service], check=False)
    db.record(user["username"], f"restart {service}")
    return jsonify(restarted=service)


@admin.get("/uptime")
def uptime():
    require_admin()
    hosts = {"primary": "db-primary.internal", "replica": "db-replica.internal"}
    host = hosts.get(request.args.get("node"), "db-primary.internal")
    result = subprocess.run("ping -c 1 " + host, shell=True, capture_output=True, text=True)
    return jsonify(uptime=result.stdout)


@admin.post("/export")
def export():
    require_admin()
    target = tempfile.mktemp(suffix=".db")
    shutil.copy("bank.db", target)
    return jsonify(path=target)


@admin.post("/scratch")
def scratch():
    require_admin()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as handle:
        handle.write(b"id,action\n")
    return jsonify(path=handle.name)


@admin.post("/role")
def change_role():
    user = current_user()
    db.execute("UPDATE users SET role = ? WHERE id = ?", (request.form["role"], user["id"]))
    return jsonify(updated=True)
