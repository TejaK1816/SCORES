"""
app.py - CertVision Flask Application
Handles upload, background batch processing, progress API, and dashboard API.
"""

import os
import sys
import json
import logging
import threading
from datetime import datetime
from pathlib import Path

import zipfile
import tempfile
from flask import Flask, render_template, request, jsonify, redirect, url_for, send_file
from werkzeug.utils import secure_filename

# Make backend imports work from any working directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (
    UPLOAD_FOLDER, OUTPUT_FOLDER, LOG_FILE, RESULTS_DB_PATH,
    ALLOWED_EXTENSIONS, AI_PROVIDER, OPENAI_API_KEY, ANTHROPIC_API_KEY,
    GEMINI_API_KEY, CATEGORIES,
)
from database import init_db, get_dashboard_stats, get_recent_certificates, get_error_filenames, delete_errors
from processor import process_certificate, reload_students

# ── Setup ─────────────────────────────────────────────────────────────────────
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)

TEMPLATES = os.path.dirname(__file__)
STATIC    = os.path.dirname(__file__)

app = Flask(__name__, template_folder=TEMPLATES, static_folder=STATIC)
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024  # 500 MB

# Initialise SQLite database
init_db(RESULTS_DB_PATH)

# ── Thread-safe batch state ───────────────────────────────────────────────────
_state = {
    "running": False,
    "total": 0,
    "done": 0,
    "errors": 0,
    "duplicates": 0,
    "log": [],        # last N result summaries shown in UI
}
_lock = threading.Lock()


def allowed(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def _batch_worker(paths: list[str]):
    """Background thread: process each file and update shared state."""
    with _lock:
        _state["running"]    = True
        _state["total"]      = len(paths)
        _state["done"]       = 0
        _state["errors"]     = 0
        _state["duplicates"] = 0
        _state["log"]        = []

    for p in paths:
        result = process_certificate(p)
        with _lock:
            _state["done"] += 1
            if result["status"] == "error":
                _state["errors"] += 1
            elif result["status"] == "duplicate":
                _state["duplicates"] += 1
            # Keep last 50 results in memory for live feed
            _state["log"].insert(0, {
                "filename":     os.path.basename(p),
                "status":       result["status"],
                "student_name": result.get("student_name") or "—",
                "category":     result.get("category") or "—",
                "confidence":   result.get("ai_confidence") or "—",
            })
            if len(_state["log"]) > 50:
                _state["log"].pop()

    with _lock:
        _state["running"] = False
    logger.info(f"Batch complete: {len(paths)} files processed")


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return redirect(url_for("upload_page"))


@app.route("/upload")
def upload_page():
    api_ok = (
        (AI_PROVIDER == "openai"    and OPENAI_API_KEY != "YOUR_OPENAI_API_KEY_HERE") or
        (AI_PROVIDER == "anthropic" and ANTHROPIC_API_KEY != "YOUR_ANTHROPIC_API_KEY_HERE") or
        (AI_PROVIDER == "gemini"    and GEMINI_API_KEY != "YOUR_GEMINI_API_KEY_HERE") or
        (AI_PROVIDER == "ollama")
    )
    return render_template("upload.html", provider=AI_PROVIDER, api_ok=api_ok)


@app.route("/dashboard")
def dashboard_page():
    return render_template("dashboard.html")


@app.route("/api/upload", methods=["POST"])
def api_upload():
    """Receive batch of files, save to input folder, start processing thread."""
    if "certificates" not in request.files:
        return jsonify({"error": "No files field in request"}), 400

    files = request.files.getlist("certificates")
    saved, skipped = [], []

    for f in files:
        if not f.filename:
            continue
        if not allowed(f.filename):
            skipped.append(f.filename)
            continue
        fname = secure_filename(f.filename)
        ts = datetime.now().strftime("%Y%m%d%H%M%S%f")
        dest = os.path.join(UPLOAD_FOLDER, f"{ts}_{fname}")
        f.save(dest)
        saved.append(dest)

    if not saved:
        return jsonify({"error": "No valid files uploaded", "skipped": skipped}), 400

    # Check API key is configured
    if (AI_PROVIDER == "openai"    and OPENAI_API_KEY == "YOUR_OPENAI_API_KEY_HERE") or \
       (AI_PROVIDER == "anthropic" and ANTHROPIC_API_KEY == "YOUR_ANTHROPIC_API_KEY_HERE") or \
       (AI_PROVIDER == "gemini"    and GEMINI_API_KEY == "YOUR_GEMINI_API_KEY_HERE"):
        return jsonify({
            "error": "API key not configured. Edit backend/config.py and set your API key."
        }), 400

    t = threading.Thread(target=_batch_worker, args=(saved,), daemon=True)
    t.start()

    return jsonify({
        "message": f"{len(saved)} files uploaded — AI processing started",
        "total":   len(saved),
        "skipped": skipped,
        "provider": AI_PROVIDER,
    })


@app.route("/api/progress")
def api_progress():
    """Live processing progress — polled by frontend."""
    with _lock:
        s = dict(_state)
    pct = int(s["done"] / s["total"] * 100) if s["total"] > 0 else 0
    return jsonify({**s, "percent": pct})


@app.route("/api/dashboard")
def api_dashboard():
    """Aggregated stats for dashboard charts."""
    stats = get_dashboard_stats(RESULTS_DB_PATH)
    stats["categories"] = CATEGORIES
    stats["provider"] = AI_PROVIDER
    return jsonify(stats)


@app.route("/api/results")
def api_results():
    """Filterable certificate records table."""
    status = request.args.get("status")
    search = request.args.get("q")
    limit  = int(request.args.get("limit", 200))
    rows   = get_recent_certificates(RESULTS_DB_PATH, limit=limit, status=status, search=search)
    return jsonify(rows)


@app.route("/api/reprocess", methods=["POST"])
def api_reprocess():
    """Re-run AI processing on all error records."""
    error_names = get_error_filenames(RESULTS_DB_PATH)
    delete_errors(RESULTS_DB_PATH)

    # Find matching files in upload folder
    paths = []
    for fname in error_names:
        for f in os.listdir(UPLOAD_FOLDER):
            if fname in f or f.endswith(fname):
                paths.append(os.path.join(UPLOAD_FOLDER, f))
                break

    if not paths:
        return jsonify({"message": "No error files found to reprocess."})

    t = threading.Thread(target=_batch_worker, args=(paths,), daemon=True)
    t.start()
    return jsonify({"message": f"Reprocessing {len(paths)} failed certificates."})


@app.route("/api/reset", methods=["POST"])
def api_reset():
    """Reset the entire system (DB, Output, Input, Hashes)."""
    import shutil
    from database import get_connection
    
    with get_connection(RESULTS_DB_PATH) as conn:
        conn.execute("DELETE FROM certificates")
        conn.commit()
        
    if os.path.exists(OUTPUT_FOLDER):
        shutil.rmtree(OUTPUT_FOLDER)
        os.makedirs(OUTPUT_FOLDER, exist_ok=True)
        
    if os.path.exists(UPLOAD_FOLDER):
        shutil.rmtree(UPLOAD_FOLDER)
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)
        
    if os.path.exists(HASH_DB_PATH):
        with open(HASH_DB_PATH, "w") as f:
            f.write("{}")
            
    return jsonify({"message": "Successfully reset all certificates and database."})


@app.route("/api/config", methods=["GET", "POST"])
def api_config():
    """Read or update API key / provider at runtime (no restart needed)."""
    from config import (AI_PROVIDER as prov, OPENAI_API_KEY as okey,
                        ANTHROPIC_API_KEY as akey)
    import config as cfg

    if request.method == "POST":
        data = request.json or {}
        if "provider" in data:
            cfg.AI_PROVIDER = data["provider"]
        if "api_key" in data:
            if cfg.AI_PROVIDER == "openai":
                cfg.OPENAI_API_KEY = data["api_key"]
            elif cfg.AI_PROVIDER == "gemini":
                cfg.GEMINI_API_KEY = data["api_key"]
            else:
                cfg.ANTHROPIC_API_KEY = data["api_key"]
        return jsonify({"ok": True, "provider": cfg.AI_PROVIDER})

    return jsonify({
        "provider":    cfg.AI_PROVIDER,
        "openai_set":  cfg.OPENAI_API_KEY != "YOUR_OPENAI_API_KEY_HERE",
        "anthropic_set": cfg.ANTHROPIC_API_KEY != "YOUR_ANTHROPIC_API_KEY_HERE",
        "categories":  CATEGORIES,
    })


@app.route("/api/download")
def api_download():
    """Download all processed certificates grouped by student, sorted alphabetically."""
    if not os.path.exists(OUTPUT_FOLDER):
        return jsonify({"error": "No output folder found."}), 404

    # Create a temporary file to hold the zip
    temp_dir = tempfile.gettempdir()
    zip_path = os.path.join(temp_dir, f"score_export_{datetime.now().strftime('%Y%m%d%H%M%S')}.zip")

    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        # Sort folders alphabetically to ensure they're added in order
        folders = sorted(os.listdir(OUTPUT_FOLDER))
        for item in folders:
            item_path = os.path.join(OUTPUT_FOLDER, item)
            if os.path.isdir(item_path):
                # Walk through the folder
                for root, _, files in os.walk(item_path):
                    # Sort files alphabetically inside too
                    files = sorted(files)
                    for file in files:
                        file_path = os.path.join(root, file)
                        # Add file keeping relative structure matching OUTPUT_FOLDER
                        arcname = os.path.relpath(file_path, OUTPUT_FOLDER)
                        zf.write(file_path, arcname)
            else:
                # Add standalone files in Output Folder directly
                zf.write(item_path, item)

    return send_file(zip_path, as_attachment=True, download_name="student_certificates.zip")


@app.route("/logs")
def view_logs():
    if not os.path.exists(LOG_FILE):
        return "No log file yet.", 404
    with open(LOG_FILE) as f:
        lines = f.readlines()[-300:]
    return "<pre style='background:#0a0a0f;color:#ccc;padding:2rem;font-size:12px'>" + "".join(lines) + "</pre>"


# ── Entry ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("      Score - AI Certificate Processing System")
    print("=" * 60)
    print(f"  Provider : {AI_PROVIDER.upper()}")
    print(f"  Upload   : http://127.0.0.1:5001/upload")
    print(f"  Dashboard: http://127.0.0.1:5001/dashboard")
    print(f"  Logs     : http://127.0.0.1:5001/logs")
    print("=" * 60 + "\n")
    app.run(debug=True, host="0.0.0.0", port=5001, use_reloader=False)
