"""
processor.py - Certificate Processing Pipeline
Orchestrates: AI extraction → student match → duplicate check → file save → DB write
"""

import os
import shutil
import logging
from datetime import datetime

from config import (
    AI_PROVIDER, OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY,
    OPENAI_MODEL, ANTHROPIC_MODEL, GEMINI_MODEL, OLLAMA_MODEL,
    STUDENTS_CSV, HASH_DB_PATH, RESULTS_DB_PATH,
    OUTPUT_FOLDER, FUZZY_THRESHOLD,
)
from ai_reader import process_file
from student_matcher import load_students, match_student
from duplicate_detector import is_duplicate, register
from database import init_db, insert_certificate

logger = logging.getLogger(__name__)

# Preload students once at startup
_students = None


def get_students():
    global _students
    if _students is None:
        _students = load_students(STUDENTS_CSV)
    return _students


def reload_students():
    global _students
    _students = load_students(STUDENTS_CSV)
    return _students


def _safe_folder(name: str) -> str:
    """Strip characters unsafe for directory names."""
    return "".join(c if c.isalnum() or c in " _-." else "_" for c in (name or "")).strip() or "Unknown"


def _get_api_key() -> str:
    if AI_PROVIDER == "openai":
        return OPENAI_API_KEY
    elif AI_PROVIDER == "gemini":
        return GEMINI_API_KEY
    elif AI_PROVIDER == "ollama":
        return "ollama_key"
    return ANTHROPIC_API_KEY


def _get_model() -> str:
    if AI_PROVIDER == "openai":
        return OPENAI_MODEL
    elif AI_PROVIDER == "gemini":
        return GEMINI_MODEL
    elif AI_PROVIDER == "ollama":
        return OLLAMA_MODEL
    return ANTHROPIC_MODEL


def process_certificate(file_path: str) -> dict:
    """
    Full pipeline for a single certificate file.

    1. AI Vision → extract structured fields
    2. Student fuzzy match
    3. Duplicate detection
    4. Save to organised folder
    5. Write to SQLite
    6. Return result dict

    Args:
        file_path: Absolute path to the uploaded certificate

    Returns:
        Result dict describing what happened (status, student, category, etc.)
    """
    filename = os.path.basename(file_path)
    result = {
        "filename": filename,
        "original_name": filename,
        "status": "processed",
        "student_name": None,
        "roll_number": None,
        "department": None,
        "year": None,
        "match_score": None,
        "event_name": None,
        "certificate_type": None,
        "category": "Other",
        "organization": None,
        "cert_date": None,
        "description": "",
        "ai_confidence": "low",
        "output_path": None,
        "duplicate_of": None,
        "error_msg": None,
    }

    # ── Step 1: Duplicate check HAS BEEN DISABLED per user request ─────────────
    # dup, dup_of = is_duplicate(file_path, HASH_DB_PATH)
    # if dup:
    #     result["status"] = "duplicate"
    #     result["duplicate_of"] = dup_of
    #     logger.info(f"[{filename}] Duplicate of {dup_of} — skipped")
    #     insert_certificate(RESULTS_DB_PATH, result)
    #     return result

    # ── Step 2: AI Vision extraction ──────────────────────────────────────────
    try:
        ai_data = process_file(file_path, AI_PROVIDER, _get_api_key(), _get_model())
    except Exception as e:
        result["status"] = "error"
        result["error_msg"] = f"AI extraction error: {e}"
        logger.error(f"[{filename}] {result['error_msg']}")
        insert_certificate(RESULTS_DB_PATH, result)
        return result

    if "error" in ai_data and not ai_data.get("student_name"):
        result["status"] = "error"
        result["error_msg"] = ai_data.get("error", "Unknown AI error")
        logger.error(f"[{filename}] {result['error_msg']}")
        insert_certificate(RESULTS_DB_PATH, result)
        return result

    # Map AI fields into result
    result["student_name"]    = ai_data.get("student_name")
    result["event_name"]      = ai_data.get("event_name")
    result["certificate_type"]= ai_data.get("certificate_type")
    result["category"]        = ai_data.get("category", "Other")
    result["organization"]    = ai_data.get("organization")
    result["cert_date"]       = ai_data.get("date")
    result["description"]     = ai_data.get("description", "")
    result["ai_confidence"]   = ai_data.get("confidence", "low")

    # ── Step 3: Student fuzzy match ───────────────────────────────────────────
    students = get_students()
    matched = match_student(result["student_name"], students, FUZZY_THRESHOLD)
    if matched:
        # Overwrite the name with the canonical database name so folders and files are grouped perfectly
        result["student_name"] = matched["name"]
        result["roll_number"]  = matched["roll_number"]
        result["department"]   = matched["department"]
        result["year"]         = matched["year"]
        result["match_score"]  = matched["match_score"]

    # ── Step 4: Save to organised folder ─────────────────────────────────────
    folder_name = _safe_folder(result["student_name"] or "Unknown")
    dest_dir = os.path.join(OUTPUT_FOLDER, folder_name, result["category"])
    os.makedirs(dest_dir, exist_ok=True)

    # Use the exact student name for the file name
    base_name = _safe_folder(result["student_name"] or "Unknown")
    ext = filename.rsplit(".", 1)[-1] if "." in filename else ""
    ext_str = f".{ext}" if ext else ""
    dest_name = f"{base_name}{ext_str}"
    
    # Handle duplicates in the same category folder
    counter = 1
    while os.path.exists(os.path.join(dest_dir, dest_name)):
        dest_name = f"{base_name}_{counter}{ext_str}"
        counter += 1
        
    dest_path = os.path.join(dest_dir, dest_name)
    shutil.copy2(file_path, dest_path)
    result["output_path"] = dest_path
    result["filename"] = dest_name   # store saved name

    # ── Step 5: Register hash ─────────────────────────────────────────────────
    register(file_path, HASH_DB_PATH)

    # ── Step 6: Persist to DB ─────────────────────────────────────────────────
    insert_certificate(RESULTS_DB_PATH, result)

    logger.info(
        f"[{filename}] ✓ student='{result['student_name']}' "
        f"category='{result['category']}' confidence='{result['ai_confidence']}'"
    )
    return result
