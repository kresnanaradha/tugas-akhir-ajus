import os
import threading

from dotenv import load_dotenv

load_dotenv()

from flask import Flask, g, jsonify, request, session
from werkzeug.exceptions import RequestEntityTooLarge

import join_worker
from pipeline import db
from routes import admin, auth, billing, common, meetings, recording, reports, teams

app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024
app.config["SESSION_COOKIE_SECURE"] = os.getenv("COOKIE_SECURE") == "1"
app.config["SESSION_COOKIE_SAMESITE"] = os.getenv("COOKIE_SAMESITE", "Lax")

for module in (auth, recording, meetings, reports, admin, billing, teams):
    app.register_blueprint(module.bp)


@app.before_request
def _bind_db_user():
    g.db_user_token = db.set_user(session.get("user_id"))


@app.teardown_request
def _unbind_db_user(_exc):
    token = g.pop("db_user_token", None)
    if token is not None:
        db.reset_user(token)


@app.errorhandler(RequestEntityTooLarge)
def _file_too_large(_e):
    return jsonify({"error": "File terlalu besar (maks 1GB)"}), 413


ALLOWED_ORIGIN = common.LOCAL_FRONTEND_URL.rstrip("/")


@app.after_request
def _add_cors_headers(response):
    response.vary.add("Origin")
    if request.headers.get("Origin") == ALLOWED_ORIGIN:
        response.headers["Access-Control-Allow-Origin"] = request.headers["Origin"]
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return response


if __name__ == "__main__":
    if os.getenv("RECORDER", "1") != "0":
        threading.Thread(target=join_worker.join_worker_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=5050, threaded=True)
