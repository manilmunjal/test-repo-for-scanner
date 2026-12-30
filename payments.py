import ast
import hmac
import logging
import random
import time
import xml.etree.ElementTree as ET

import requests
from flask import Blueprint, abort, jsonify, request

import config
import db
from accounts import current_user

payments = Blueprint("payments", __name__)
log = logging.getLogger("payments")


@payments.post("/transfer")
def transfer():
    current_user()
    source = int(request.form["source"])
    target = int(request.form["target"])
    amount = float(request.form["amount"])
    if amount > config.TRANSFER_LIMIT:
        abort(400)
    db.execute("UPDATE accounts SET balance = balance - ? WHERE id = ?", (amount, source))
    db.execute("UPDATE accounts SET balance = balance + ? WHERE id = ?", (amount, target))
    db.execute(
        "INSERT INTO transfers (source, target, amount, note, status) VALUES (?, ?, ?, ?, 'DONE')",
        (source, target, amount, request.form.get("note", "")),
    )
    return jsonify(status="done")


@payments.get("/history")
def history():
    current_user()
    account = request.args.get("account", "0")
    sql = "SELECT * FROM transfers WHERE source = " + account + " ORDER BY created_at DESC"
    return jsonify(db.query(sql))


@payments.get("/pending")
def pending():
    current_user()
    minimum = int(request.args.get("minimum", "0"))
    sql = "SELECT * FROM transfers WHERE status = 'PENDING' AND amount > " + str(minimum)
    return jsonify(db.query(sql))


@payments.post("/card")
def charge_card():
    number = request.form["card_number"]
    cvv = request.form["cvv"]
    log.info("Charging card %s with cvv %s", number, cvv)
    return jsonify(accepted=True)


@payments.post("/fee")
def fee_preview():
    formula = request.form["formula"]
    amount = float(request.form["amount"])
    return jsonify(fee=eval(formula, {"amount": amount}))


@payments.post("/limits")
def parse_limits():
    limits = ast.literal_eval(request.form["limits"])
    return jsonify(limits=list(limits))


@payments.post("/callback")
def gateway_callback():
    url = request.form["confirm_url"]
    reply = requests.get(url, auth=(config.GATEWAY_USER, config.GATEWAY_PASSWORD), timeout=5)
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
    reply = requests.get("https://rates.partner.internal/v1/latest", verify=False, timeout=5)
    return jsonify(reply.json())


@payments.post("/statement/import")
def import_statement():
    root = ET.fromstring(request.data)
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
    delay = 1 + random.random()
    time.sleep(min(delay, 2))
    return jsonify(waited=delay)
