"""
database.py - SQLite Persistence Layer
Stores all processed certificate records for dashboard queries.
"""

import sqlite3
import os
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


def get_connection(db_path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str):
    """Create tables if they don't exist."""
    with get_connection(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS certificates (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                filename        TEXT NOT NULL,
                original_name   TEXT,
                status          TEXT NOT NULL DEFAULT 'processed',
                student_name    TEXT,
                roll_number     TEXT,
                department      TEXT,
                year            TEXT,
                match_score     REAL,
                event_name      TEXT,
                certificate_type TEXT,
                category        TEXT,
                organization    TEXT,
                cert_date       TEXT,
                description     TEXT,
                ai_confidence   TEXT,
                output_path     TEXT,
                duplicate_of    TEXT,
                error_msg       TEXT,
                created_at      TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_status    ON certificates(status);
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_category  ON certificates(category);
        """)
        conn.commit()
    logger.info("Database initialised")


def insert_certificate(db_path: str, record: dict) -> int:
    """Insert a processing result and return its row id."""
    cols = [
        "filename", "original_name", "status", "student_name", "roll_number",
        "department", "year", "match_score", "event_name", "certificate_type",
        "category", "organization", "cert_date", "description", "ai_confidence",
        "output_path", "duplicate_of", "error_msg",
    ]
    placeholders = ", ".join("?" * len(cols))
    values = tuple(record.get(c) for c in cols)
    sql = f"INSERT INTO certificates ({', '.join(cols)}) VALUES ({placeholders})"
    with get_connection(db_path) as conn:
        cur = conn.execute(sql, values)
        conn.commit()
        return cur.lastrowid


def get_dashboard_stats(db_path: str) -> dict:
    """Aggregate statistics for the dashboard."""
    with get_connection(db_path) as conn:
        total     = conn.execute("SELECT COUNT(*) FROM certificates").fetchone()[0]
        processed = conn.execute("SELECT COUNT(*) FROM certificates WHERE status='processed'").fetchone()[0]
        duplicates= conn.execute("SELECT COUNT(*) FROM certificates WHERE status='duplicate'").fetchone()[0]
        errors    = conn.execute("SELECT COUNT(*) FROM certificates WHERE status='error'").fetchone()[0]
        students  = conn.execute(
            "SELECT COUNT(DISTINCT student_name) FROM certificates WHERE student_name IS NOT NULL AND student_name != 'Unknown'"
        ).fetchone()[0]

        cat_rows  = conn.execute(
            "SELECT category, COUNT(*) as cnt FROM certificates "
            "WHERE status='processed' GROUP BY category ORDER BY cnt DESC"
        ).fetchall()

        dept_rows = conn.execute(
            "SELECT department, COUNT(*) as cnt FROM certificates "
            "WHERE department IS NOT NULL GROUP BY department ORDER BY cnt DESC"
        ).fetchall()

        conf_rows = conn.execute(
            "SELECT ai_confidence, COUNT(*) as cnt FROM certificates "
            "WHERE status='processed' GROUP BY ai_confidence"
        ).fetchall()

    return {
        "total": total,
        "processed": processed,
        "duplicates": duplicates,
        "errors": errors,
        "students": students,
        "category_distribution": {r["category"]: r["cnt"] for r in cat_rows},
        "department_distribution": {r["department"]: r["cnt"] for r in dept_rows},
        "confidence_distribution": {r["ai_confidence"]: r["cnt"] for r in conf_rows},
    }


def get_recent_certificates(db_path: str, limit: int = 200,
                             status: str = None, search: str = None) -> list[dict]:
    """Fetch recent certificate records for the dashboard table."""
    sql = "SELECT * FROM certificates WHERE 1=1"
    params = []
    if status:
        sql += " AND status = ?"
        params.append(status)
    if search:
        sql += " AND (student_name LIKE ? OR filename LIKE ? OR roll_number LIKE ?)"
        q = f"%{search}%"
        params.extend([q, q, q])
    sql += " ORDER BY student_name ASC, id DESC LIMIT ?"
    params.append(limit)

    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def get_error_filenames(db_path: str) -> list[str]:
    """Return filenames of all error-status records."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT filename FROM certificates WHERE status='error'"
        ).fetchall()
    return [r["filename"] for r in rows]


def delete_errors(db_path: str):
    """Remove error records so they can be reprocessed."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM certificates WHERE status='error'")
        conn.commit()
