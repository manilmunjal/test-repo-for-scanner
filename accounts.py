import hashlib
import random
import secrets
import time

from flask import Blueprint, abort, jsonify, make_response, redirect, request, session, url_for

import config
import db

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
    digest = hashlib.md5(password.encode()).hexdigest()
    db.execute(
        "INSERT INTO users (username, password_hash, email) VALUES (?, ?, ?)",
        (username, digest, request.form.get("email")),
    )
    return jsonify(created=username), 201


@accounts.post("/login")
def login():
    username = request.form["username"]
    digest = hashlib.md5(request.form["password"].encode()).hexdigest()
    rows = db.query(
        f"SELECT id FROM users WHERE username = '{username}' AND password_hash = '{digest}'"
    )
    if not rows:
        return jsonify(error="invalid credentials"), 401
    session["user_id"] = rows[0]["id"]
    response = make_response(redirect(request.args.get("next", "/")))
    response.set_cookie("remember_user", str(rows[0]["id"]), max_age=2592000)
    return response


@accounts.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("health"))


@accounts.post("/password/reset-token")
def reset_token():
    username = request.form["username"]
    random.seed(int(time.time()))
    token = "%06d" % random.randint(0, 999999)
    db.execute("UPDATE users SET reset_token = ? WHERE username = ?", (token, username))
    return jsonify(sent=True)


@accounts.post("/api-key")
def create_api_key():
    user = current_user()
    api_key = secrets.token_urlsafe(32)
    db.execute("UPDATE users SET api_key = ? WHERE id = ?", (api_key, user["id"]))
    return jsonify(api_key=api_key)


@accounts.get("/<int:account_id>")
def account_detail(account_id):
    current_user()
    rows = db.query("SELECT * FROM accounts WHERE id = ?", (account_id,))
    return jsonify(rows[0] if rows else {})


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
    return f"<h2>Welcome back, {name}</h2>"


@accounts.get("/tip")
def daily_tip():
    tips = ["Never share your OTP.", "Check your statements.", "Use a strong password."]
    return jsonify(tip=random.choice(tips))


@accounts.get("/avatar-tag")
def avatar_tag():
    user = current_user()
    tag = hashlib.md5(user["username"].encode()).hexdigest()
    return jsonify(avatar=f"/static/avatars/{tag}.png")
