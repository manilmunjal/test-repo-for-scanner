import base64
import hashlib
import json
import os
import pickle
import shlex
import subprocess
import tarfile

import yaml
from flask import Blueprint, abort, jsonify, render_template_string, request, send_file
from werkzeug.utils import secure_filename

import config
from accounts import current_user

documents = Blueprint("documents", __name__)

RECEIPT_TEMPLATE = "<h3>Receipt for {{ name }}</h3><p>Amount: {{ amount }}</p>"


@documents.get("/download")
def download():
    current_user()
    name = request.args["name"]
    return send_file(os.path.join(config.DOCUMENT_ROOT, name))


@documents.get("/statement")
def statement():
    current_user()
    name = secure_filename(request.args["name"])
    path = os.path.join(config.DOCUMENT_ROOT, "statements", name)
    if not os.path.isfile(path):
        abort(404)
    return send_file(path)


@documents.post("/convert")
def convert():
    current_user()
    name = request.form["name"]
    command = f"libreoffice --headless --convert-to pdf {config.DOCUMENT_ROOT}/{name}"
    subprocess.run(command, shell=True, check=False)
    return jsonify(converted=name)


@documents.get("/disk-usage")
def disk_usage():
    folder = shlex.quote(secure_filename(request.args.get("folder", "statements")) or "statements")
    command = f"du -sh {shlex.quote(config.DOCUMENT_ROOT)}/{folder}"
    result = subprocess.run(command, shell=True, capture_output=True, text=True)
    return jsonify(usage=result.stdout)


@documents.post("/preferences")
def load_preferences():
    blob = base64.b64decode(request.form["data"])
    return jsonify(pickle.loads(blob))


@documents.post("/layout")
def load_layout():
    layout = yaml.load(request.data, Loader=yaml.Loader)
    return jsonify(layout=str(layout))


@documents.post("/layout/safe")
def load_layout_safe():
    layout = yaml.load(request.data, Loader=yaml.SafeLoader)
    return jsonify(layout=layout)


@documents.post("/archive")
def unpack_archive():
    current_user()
    upload = request.files["archive"]
    with tarfile.open(fileobj=upload.stream) as archive:
        archive.extractall(config.DOCUMENT_ROOT)
    return jsonify(unpacked=True)


@documents.get("/receipt")
def receipt():
    return render_template_string(
        RECEIPT_TEMPLATE, name=request.args.get("name"), amount=request.args.get("amount")
    )


@documents.get("/banner")
def banner():
    title = request.args.get("title", "Statement")
    return render_template_string("<h1>" + title + "</h1>")


@documents.get("/checksum")
def checksum():
    name = secure_filename(request.args["name"])
    with open(os.path.join(config.DOCUMENT_ROOT, name), "rb") as handle:
        return jsonify(etag=hashlib.sha1(handle.read()).hexdigest())


@documents.get("/schema")
def schema():
    with open(os.path.join(os.path.dirname(__file__), "schema.json")) as handle:
        return jsonify(json.load(handle))
