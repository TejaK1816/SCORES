"""
student_matcher.py - Student Database & Fuzzy Matching
Loads the student CSV and matches extracted names using RapidFuzz.
"""

import csv
import logging
from rapidfuzz import fuzz, process

logger = logging.getLogger(__name__)


def load_students(csv_path: str) -> list[dict]:
    """
    Load student records from CSV.
    Expected columns: name, roll_number, department, year
    """
    students = []
    try:
        with open(csv_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                row["name"] = " ".join(row["name"].strip().split())
                students.append(row)
        logger.info(f"Loaded {len(students)} students from {csv_path}")
    except FileNotFoundError:
        logger.error(f"Students CSV not found: {csv_path}")
    return students


def match_student(extracted_name: str | None, students: list[dict],
                  threshold: int = 60) -> dict | None:
    """
    Fuzzy-match an extracted name against the student database.

    Uses token_sort_ratio so word-order differences (e.g. "Sharma Rahul" vs
    "Rahul Sharma") still match correctly.

    Returns the best-matching student dict, or None if below threshold.
    Also injects 'match_score' into the returned dict.
    """
    if not extracted_name or not students:
        return None

    names = [s["name"] for s in students]

    result = process.extractOne(
        extracted_name,
        names,
        scorer=fuzz.token_sort_ratio,
        score_cutoff=threshold,
    )

    if result is None:
        logger.info(f"No match for '{extracted_name}' (threshold={threshold})")
        return None

    matched_name, score, idx = result
    student = dict(students[idx])
    student["match_score"] = round(score, 1)
    logger.info(
        f"Matched '{extracted_name}' → '{matched_name}' "
        f"({student['roll_number']}, score={score:.1f})"
    )
    return student
