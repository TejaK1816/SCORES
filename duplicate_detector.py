"""
duplicate_detector.py - Perceptual Hash Duplicate Detection
Uses dHash (difference hash) + MD5 to catch both exact and near-duplicate certificates.
No external imagehash library required — implemented with Pillow + hashlib.
"""

import os
import io
import json
import hashlib
import logging
from PIL import Image

logger = logging.getLogger(__name__)

PHASH_THRESHOLD = 10   # Hamming distance; 0=exact, higher=more lenient


def _compute_dhash(image_path: str, hash_size: int = 16) -> str | None:
    """
    Compute a difference hash (dHash) for an image.
    Robust to minor resizing, JPEG compression, brightness changes.
    Returns a hex string.
    """
    try:
        img = Image.open(image_path).convert("L")          # grayscale
        img = img.resize((hash_size + 1, hash_size), Image.LANCZOS)
        pixels = list(img.getdata())
        bits = []
        for row in range(hash_size):
            for col in range(hash_size):
                left  = pixels[row * (hash_size + 1) + col]
                right = pixels[row * (hash_size + 1) + col + 1]
                bits.append("1" if left > right else "0")
        hash_int = int("".join(bits), 2)
        return format(hash_int, f"0{hash_size * hash_size // 4}x")
    except Exception as e:
        logger.error(f"dHash failed for {image_path}: {e}")
        return None


def _compute_md5(file_path: str) -> str | None:
    """Raw file MD5 — catches identical file uploads."""
    try:
        h = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception as e:
        logger.error(f"MD5 failed: {e}")
        return None


def _hamming(h1: str, h2: str) -> int:
    try:
        return bin(int(h1, 16) ^ int(h2, 16)).count("1")
    except Exception:
        return 9999


def load_db(path: str) -> dict:
    if os.path.exists(path):
        try:
            with open(path) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_db(db: dict, path: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(db, f, indent=2)


def is_duplicate(file_path: str, db_path: str) -> tuple[bool, str | None]:
    """
    Check if file_path is a duplicate of any previously registered certificate.
    Returns (True, original_filename) or (False, None).
    """
    db = load_db(db_path)
    md5   = _compute_md5(file_path)
    dhash = _compute_dhash(file_path)

    for key, entry in db.items():
        # Exact match
        if md5 and entry.get("md5") == md5:
            logger.info(f"Exact duplicate (MD5): {file_path} == {key}")
            return True, key
        # Near-duplicate
        stored_hash = entry.get("dhash", "")
        if dhash and stored_hash:
            dist = _hamming(dhash, stored_hash)
            if dist <= PHASH_THRESHOLD:
                logger.info(f"Near-duplicate (dHash dist={dist}): {file_path} ~ {key}")
                return True, key

    return False, None


def register(file_path: str, db_path: str, db: dict | None = None) -> dict:
    """Add image hashes to the database after successful processing."""
    if db is None:
        db = load_db(db_path)
    key = os.path.basename(file_path)
    db[key] = {
        "md5":   _compute_md5(file_path),
        "dhash": _compute_dhash(file_path),
        "path":  file_path,
    }
    save_db(db, db_path)
    return db
