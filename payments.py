import ast
import hmac
import logging
import operator
import random
import time
import defusedxml.ElementTree as ET
from urllib.parse import urlparse

import requests
from flask import Blueprint, abort, jsonify, request

import config
import db
from accounts import current_user

payments = Blueprint("payments", __name__)
log = logging.getLogger("payments")

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mul: operator.mul,
    ast.Div: operator.truediv,
}


def _safe_eval(node, ctx):
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float)):
            raise ValueError("only numeric constants allowed")
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in ctx:
            raise ValueError(f"unknown variable: {node.id}")
        return ctx[node.id]
    if isinstance(node, ast.BinOp):
        op_fn = _SAFE_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError("unsupported operator")
        return op_fn(_safe_eval(node.left, ctx), _safe_eval(node.right, ctx))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_safe_eval(node.operand, ctx)
    raise ValueError("disallowed expression")


@payments.post("/transfer")
def transfer():
    user = current_user()
    source = int(request.form["source"])
    target = int(request.form["target"])
    amount = float(request.form["amount"])
    if not db.query("SELECT id FROM accounts WHERE id = ? AND user_id = ?", (source, user["id"])):
        abort(403)
    if amount <= 0 or amount > config.TRANSFER_LIMIT:
        abort(400)
    conn = db.connect()
    try:
        conn.execute("BEGIN")
        if not conn.execute("SELECT id FROM accounts WHERE id = ?", (target,)).fetchall():
            conn.rollback()
            abort(400, "target account not found")
        conn.execute(
            "UPDATE accounts SET balance = balance - ? WHERE id = ? AND balance >= ?",
            (amount, source, amount),
        )
        if conn.execute("SELECT changes()").fetchone()[0] == 0:
            conn.rollback()
            abort(400, "insufficient funds")
        conn.execute("UPDATE accounts SET balance = balance + ? WHERE id = ?", (amount, target))
        conn.execute(
            "INSERT INTO transfers (source, target, amount, note, status) VALUES (?, ?, ?, ?, 'DONE')",
            (source, target, amount, request.form.get("note", "")),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return jsonify(status="done")


@payments.get("/history")
def history():
    user = current_user()
    account = int(request.args.get("account", "0"))
    if not db.query("SELECT id FROM accounts WHERE id = ? AND user_id = ?", (account, user["id"])):
        abort(403)
    sql = "SELECT * FROM transfers WHERE source = ? ORDER BY created_at DESC"
    return jsonify(db.query(sql, (account,)))


@payments.get("/pending")
def pending():
    user = current_user()
    minimum = int(request.args.get("minimum", "0"))
    sql = """
      SELECT t.* FROM transfers t
      JOIN accounts a ON a.id = t.source
      WHERE t.status = 'PENDING'
        AND t.amount > ?
        AND a.user_id = ?
    """
    return jsonify(db.query(sql, (minimum, user["id"])))


@payments.post("/card")
def charge_card():
    current_user()
    number = request.form["card_number"]
    cvv = request.form["cvv"]
    masked = "*" * (len(number) - 4) + number[-4:]
    log.info("Charging card ending %s", masked)
    return jsonify(accepted=True)


@payments.post("/fee")
def fee_preview():
    current_user()
    formula = request.form["formula"]
    amount = float(request.form["amount"])
    try:
        tree = ast.parse(formula, mode="eval")
        fee = _safe_eval(tree.body, {"amount": amount})
    except (ValueError, KeyError, ZeroDivisionError) as exc:
        abort(400, str(exc))
    return jsonify(fee=fee)


@payments.post("/limits")
def parse_limits():
    current_user()
    raw = request.form.get("limits", "")
    if len(raw) > 256:
        abort(400)
    limits = ast.literal_eval(raw)
    if not isinstance(limits, (list, tuple)):
        abort(400)
    return jsonify(limits=list(limits))


_GATEWAY_ALLOWED_HOSTS = {"gateway.partner.internal"}


@payments.post("/callback")
def gateway_callback():
    current_user()
    url = request.form["confirm_url"]
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in _GATEWAY_ALLOWED_HOSTS
        or parsed.username
        or parsed.password
    ):
        abort(400)
    safe_url = f"https://gateway.partner.internal{parsed.path}"
    if parsed.query:
        safe_url += f"?{parsed.query}"
    reply = requests.get(safe_url, auth=(config.GATEWAY_USER, config.GATEWAY_PASSWORD), timeout=5, allow_redirects=False)
    return jsonify(status=reply.status_code)


@payments.get("/partner/<name>")
def partner_status(name):
    url = config.PARTNER_ENDPOINTS.get(name)
    if url is None:
        abort(404)
    reply = requests.get(url, timeout=5)
    return jsonify(status=reply.status_code)


@payments.get("/rates")
def exchange_rates():
    reply = requests.get("https://rates.partner.internal/v1/latest", timeout=5)
    return jsonify(reply.json())


@payments.post("/statement/import")
def import_statement():
    current_user()
    if request.content_length and request.content_length > 65536:
        abort(413)
    data = request.get_data(as_text=False, cache=False)
    if len(data) > 65536:
        abort(413)
    root = ET.fromstring(data)
    entries = [node.attrib for node in root.iter("entry")]
    return jsonify(count=len(entries))


@payments.post("/webhook")
def signed_webhook():
    supplied = request.headers.get("X-Signature", "")
    expected = hmac.new(config.SIGNING_KEY.encode(), request.data, "sha256").hexdigest()
    if not config.SIGNING_KEY or not hmac.compare_digest(supplied, expected):
        abort(403)
    return jsonify(received=True)


@payments.get("/retry-delay")
def retry_delay():
    current_user()
    delay = 1 + random.random()
    time.sleep(min(delay, 2))
    return jsonify(waited=delay)
