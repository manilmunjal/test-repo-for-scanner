import hashlib
import json
import os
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
    name = secure_filename(request.form["name"])
    input_path = os.path.join(config.DOCUMENT_ROOT, name)
    if not os.path.isfile(input_path):
        abort(404)
    subprocess.run(["libreoffice", "--headless", "--convert-to", "pdf", input_path], check=False)
    return jsonify(converted=name)


@documents.get("/disk-usage")
def disk_usage():
    current_user()
    folder = secure_filename(request.args.get("folder", "statements")) or "statements"
    result = subprocess.run(
        ["du", "-sh", os.path.join(config.DOCUMENT_ROOT, folder)],
        capture_output=True, text=True
    )
    return jsonify(usage=result.stdout)


@documents.post("/preferences")
def load_preferences():
    current_user()
    try:
        prefs = json.loads(request.form["data"])
    except (json.JSONDecodeError, KeyError):
        abort(400)
    return jsonify(prefs)


@documents.post("/layout")
def load_layout():
    current_user()
    layout = yaml.load(request.data, Loader=yaml.SafeLoader)
    return jsonify(layout=layout)


@documents.post("/layout/safe")
def load_layout_safe():
    current_user()
    if request.content_length and request.content_length > 65536:
        abort(413)
    data = request.get_data(cache=False)
    if len(data) > 65536:
        abort(413)
    layout = yaml.load(data, Loader=yaml.SafeLoader)
    return jsonify(layout=layout)


@documents.post("/archive")
def unpack_archive():
    current_user()
    if request.content_length and request.content_length > 10 * 1024 * 1024:
        abort(413)
    upload = request.files["archive"]
    MAX_EXTRACT_BYTES = 50 * 1024 * 1024
    total_extracted = 0
    # 'r:' disables transparent decompression to prevent decompression bombs
    with tarfile.open(fileobj=upload.stream, mode="r:") as archive:
        doc_root = os.path.realpath(config.DOCUMENT_ROOT)
        for member in archive.getmembers():
            if member.issym() or member.islnk():
                abort(400)
            dest = os.path.realpath(os.path.join(doc_root, member.name))
            if not dest.startswith(doc_root + os.sep):
                abort(400)
            total_extracted += member.size
            if total_extracted > MAX_EXTRACT_BYTES:
                abort(413)
            archive.extract(member, config.DOCUMENT_ROOT)
            if not os.path.realpath(dest).startswith(doc_root + os.sep):
                abort(400)
    return jsonify(unpacked=True)


@documents.get("/receipt")
def receipt():
    current_user()
    return render_template_string(
        RECEIPT_TEMPLATE, name=request.args.get("name"), amount=request.args.get("amount")
    )


@documents.get("/banner")
def banner():
    current_user()
    title = request.args.get("title", "Statement")
    return render_template_string("<h1>{{ title }}</h1>", title=title)


@documents.get("/checksum")
def checksum():
    current_user()
    name = secure_filename(request.args["name"])
    with open(os.path.join(config.DOCUMENT_ROOT, name), "rb") as handle:
        return jsonify(etag=hashlib.sha256(handle.read()).hexdigest())


@documents.get("/schema")
def schema():
    with open(os.path.join(os.path.dirname(__file__), "schema.json")) as handle:
        return jsonify(json.load(handle))
