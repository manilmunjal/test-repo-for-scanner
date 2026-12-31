import hashlib
import os
import random
import secrets
import time

from flask import Blueprint, abort, jsonify, make_response, redirect, request, session, url_for
from markupsafe import escape

import config
import db
from extensions import limiter

accounts = Blueprint("accounts", __name__)


def current_user():
    user_id = session.get("user_id")
    if user_id is None:
        abort(401)
    rows = db.query("SELECT id, username, role FROM users WHERE id = ?", (user_id,))
    if not rows:
        abort(401)
    return rows[0]


@accounts.post("/register")
def register():
    username = request.form["username"]
    password = request.form["password"]
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    stored = salt.hex() + ":" + digest.hex()
    db.execute(
        "INSERT INTO users (username, password_hash, email) VALUES (?, ?, ?)",
        (username, stored, request.form.get("email")),
    )
    return jsonify(created=username), 201


@accounts.post("/login")
@limiter.limit("5 per minute")
def login():
    username = request.form["username"]
    password = request.form["password"]
    rows = db.query(
        "SELECT id, password_hash FROM users WHERE username = ?", (username,)
    )
    if not rows:
        return jsonify(error="invalid credentials"), 401
    stored = rows[0]["password_hash"]
    try:
        salt_hex, hash_hex = stored.split(":", 1)
        candidate = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1)
        if not hashlib.compare_digest(candidate, bytes.fromhex(hash_hex)):
            return jsonify(error="invalid credentials"), 401
    except (ValueError, Exception):
        return jsonify(error="invalid credentials"), 401
    session.clear()
    session["user_id"] = rows[0]["id"]
    from urllib.parse import urlparse, urljoin
    def _is_safe_url(target):
        ref = urlparse(request.host_url)
        test = urlparse(urljoin(request.host_url, target))
        return test.scheme in ("http", "https") and ref.netloc == test.netloc
    next_url = request.args.get("next", "/")
    if not _is_safe_url(next_url):
        next_url = "/"
    response = make_response(redirect(next_url))
    remember_token = secrets.token_urlsafe(32)
    db.execute("UPDATE users SET remember_token = ? WHERE id = ?", (remember_token, rows[0]["id"]))
    response.set_cookie(
        "remember_user",
        remember_token,
        max_age=2592000,
        httponly=True,
        secure=True,
        samesite="Lax",
    )
    return response


@accounts.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("health"))


@accounts.post("/password/reset-token")
@limiter.limit("3 per hour")
def reset_token():
    username = request.form["username"]
    token = secrets.token_urlsafe(32)
    expiry = int(time.time()) + 3600
    stored = f"{token}|{expiry}"
    db.execute("UPDATE users SET reset_token = ? WHERE username = ?", (stored, username))
    return jsonify(sent=True)


@accounts.post("/password/reset")
def password_reset():
    token = request.form.get("token", "")
    new_password = request.form.get("new_password", "")
    username = request.form.get("username", "")
    if not token or not new_password or not username:
        return jsonify(error="missing fields"), 400
    rows = db.query("SELECT id, reset_token FROM users WHERE username = ?", (username,))
    if not rows:
        return jsonify(error="invalid or expired token"), 400
    stored_value = rows[0]["reset_token"] or ""
    if "|" not in stored_value:
        return jsonify(error="invalid or expired token"), 400
    stored_token, expiry_str = stored_value.rsplit("|", 1)
    try:
        expiry = int(expiry_str)
    except ValueError:
        return jsonify(error="invalid or expired token"), 400
    if int(time.time()) > expiry:
        db.execute("UPDATE users SET reset_token = NULL WHERE id = ?", (rows[0]["id"],))
        return jsonify(error="invalid or expired token"), 400
    if not secrets.compare_digest(stored_token, token):
        return jsonify(error="invalid or expired token"), 400
    salt = os.urandom(16)
    digest = hashlib.scrypt(new_password.encode(), salt=salt, n=2**14, r=8, p=1)
    new_hash = salt.hex() + ":" + digest.hex()
    db.execute(
        "UPDATE users SET password_hash = ?, reset_token = NULL WHERE id = ?",
        (new_hash, rows[0]["id"]),
    )
    return jsonify(reset=True)


@accounts.post("/api-key")
def create_api_key():
    user = current_user()
    api_key = secrets.token_urlsafe(32)
    db.execute("UPDATE users SET api_key = ? WHERE id = ?", (api_key, user["id"]))
    return jsonify(api_key=api_key)


@accounts.get("/<int:account_id>")
def account_detail(account_id):
    user = current_user()
    rows = db.query(
        "SELECT * FROM accounts WHERE id = ? AND user_id = ?",
        (account_id, user["id"]),
    )
    if not rows:
        abort(404)
    return jsonify(rows[0])


@accounts.get("/mine")
def my_accounts():
    user = current_user()
    sort = request.args.get("sort", "id")
    if sort not in config.SORT_COLUMNS:
        sort = "id"
    sql = f"SELECT * FROM accounts WHERE user_id = ? ORDER BY {sort}"
    return jsonify(db.query(sql, (user["id"],)))


@accounts.get("/greeting")
def greeting():
    name = request.args.get("name", "customer")
    return f"<h2>Welcome back, {escape(name)}</h2>"


@accounts.get("/tip")
def daily_tip():
    tips = ["Never share your OTP.", "Check your statements.", "Use a strong password."]
    return jsonify(tip=random.choice(tips))


@accounts.get("/avatar-tag")
def avatar_tag():
    user = current_user()
    tag = hashlib.sha256(user["username"].encode()).hexdigest()
    return jsonify(avatar=f"/static/avatars/{tag}.png")
