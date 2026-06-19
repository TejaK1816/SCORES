"""
config.py - Central configuration for CertVision
Edit OPENAI_API_KEY before running, or set it as an environment variable.
"""

import os

# ── AI Vision Model ────────────────────────────────────────────────────────────
# Provider: "openai" (GPT-4o), "anthropic" (Claude), "gemini" (Gemini), or "ollama" (Local)
AI_PROVIDER = "gemini"

# OpenAI API key (required if AI_PROVIDER = "openai")
OPENAI_API_KEY = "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"

# Anthropic API key (required if AI_PROVIDER = "anthropic")
ANTHROPIC_API_KEY = "YOUR_ANTHROPIC_API_KEY_HERE"

# Gemini API key (required if AI_PROVIDER = "gemini")
GEMINI_API_KEY = "AIzaSyDCGt-TVVoLPZ37o0Dv1k1Ih9IUtzpNp5A"

# Model names
OPENAI_MODEL     = "gpt-4o"
ANTHROPIC_MODEL  = "claude-sonnet-4-20250514"
GEMINI_MODEL     = "gemini-2.5-flash"
OLLAMA_MODEL     = "llava"

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE_DIR          = os.path.dirname(os.path.abspath(__file__))
STUDENTS_CSV      = os.path.join(BASE_DIR, "students.csv")
HASH_DB_PATH      = os.path.join(BASE_DIR, "hash_database.json")
RESULTS_DB_PATH   = os.path.join(BASE_DIR, "certvision.db")
UPLOAD_FOLDER     = os.path.join(BASE_DIR, "certificates_input")
OUTPUT_FOLDER     = os.path.join(BASE_DIR, "certificates_output")
LOG_FILE          = os.path.join(BASE_DIR, "app.log")

# ── Processing ────────────────────────────────────────────────────────────────
FUZZY_THRESHOLD   = 60        # Minimum similarity score for student name matching
PHASH_THRESHOLD   = 0         # Hamming distance for near-duplicate detection
MAX_IMAGE_SIZE_PX = 2048      # Resize large images before sending to vision API
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "pdf"}

# ── Certificate Categories ────────────────────────────────────────────────────
CATEGORIES = [
    "Hackathon", "Workshop", "Internship", "Seminar",
    "Sports", "Course", "Competition", "Cultural", "Other"
]
