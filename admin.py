import os
import shutil
import subprocess
import tempfile

from flask import Blueprint, abort, jsonify, request

import db
from accounts import current_user

admin = Blueprint("admin", __name__)

SERVICES = {"web": "bank-web", "worker": "bank-worker"}
ALLOWED_PING_HOSTS = {"db-primary.internal", "db-replica.internal", "gateway.partner.internal"}
ALLOWED_ROLES = {"admin", "user", "readonly"}


def require_admin():
    user = current_user()
    if user["role"] != "admin":
        abort(403)
    return user


@admin.get("/users")
def list_users():
    require_admin()
    return jsonify(db.query("SELECT id, username, email, role, created_at FROM users"))


@admin.get("/audit")
def audit_log():
    require_admin()
    actor = request.args.get("actor", "")
    return jsonify(db.query("SELECT * FROM audit WHERE actor LIKE ?", (f"%{actor}%",)))


@admin.post("/ping")
def ping():
    require_admin()
    host = request.form["host"]
    if host not in ALLOWED_PING_HOSTS:
        abort(400)
    output = subprocess.check_output(["ping", "-c", "1", "--", host], shell=False)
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
    fd, target = tempfile.mkstemp(suffix=".db")
    try:
        os.close(fd)
        shutil.copy("bank.db", target)
    except Exception:
        os.unlink(target)
        raise
    return jsonify(path=os.path.basename(target))


@admin.post("/scratch")
def scratch():
    require_admin()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as handle:
        handle.write(b"id,action\n")
        tmp_path = handle.name
    return jsonify(path=os.path.basename(tmp_path))


@admin.post("/role")
def change_role():
    admin_user = require_admin()
    target_id = request.form["user_id"]
    role = request.form["role"]
    if role not in ALLOWED_ROLES:
        abort(400)
    if str(target_id) == str(admin_user["id"]) and role != "admin":
        abort(400, "cannot demote yourself")
    db.execute("UPDATE users SET role = ? WHERE id = ?", (role, target_id))
    db.record(admin_user["username"], f"role_change user={target_id} new_role={role}")
    return jsonify(updated=True)
