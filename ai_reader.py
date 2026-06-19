"""
ai_reader.py - AI Vision Certificate Reader
Uses GPT-4o or Claude claude-sonnet-4-20250514 to extract structured data from certificate images.
No Tesseract / OCR required — the vision model reads the image directly.
"""

import os
import io
import json
import base64
import logging
from PIL import Image

logger = logging.getLogger(__name__)

# ── Prompt sent to the vision model ───────────────────────────────────────────
EXTRACTION_PROMPT = """You are an expert at reading student achievement certificates.
Analyze this certificate image carefully and extract all relevant information. Transcription of names must be EXACT.

Return ONLY a valid JSON object. Fill in the extracted values according to this schema:
- student_name: (string or null) The exact full name of the certificate recipient as printed on the image. Do NOT alter spelling. STRIP team/group prefixes (e.g. if 'Team D: John Doe' extract 'John Doe'). Transcribe letter-by-letter exactly.
- event_name: (string or null) Name of the event, course, or program.
- certificate_type: (string) e.g. Participation, Achievement, Completion, Winner, Merit.
- category: (string) One of: Hackathon, Workshop, Internship, Seminar, Sports, Course, Competition, Cultural, Other.
- organization: (string or null) Issuing organization or institution name.
- date: (string or null) Date on the certificate.
- description: (string) Brief description.
- confidence: (string) "high", "medium", or "low".

Example empty format to return (fill with ACTUAL extracted values):
{
  "student_name": null,
  "event_name": null,
  "certificate_type": "Participation",
  "category": "Other",
  "organization": null,
  "date": null,
  "description": "",
  "confidence": "low"
}

Rules:
- student_name must be the PERSON receiving the certificate, not an organization. Must be EXACT spelling, do NOT fix typos.
- category must be exactly one value from the allowed list.
- If a field is genuinely not present, use null.
- Do NOT wrap the JSON in code blocks. No explanations!"""


def _encode_image_to_base64(image_path: str, max_px: int = 2048) -> tuple[str, str]:
    """
    Load an image, optionally resize it to stay within max_px on the longest side,
    and return (base64_string, mime_type).
    """
    img = Image.open(image_path).convert("RGB")

    # Downscale if too large — saves API tokens
    w, h = img.size
    if max(w, h) > max_px:
        scale = max_px / max(w, h)
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return b64, "image/jpeg"


def _pdf_to_images(pdf_path: str) -> list[str]:
    """
    Convert each page of a PDF to a temporary JPEG file using PyMuPDF.
    Returns list of temporary image paths.
    """
    import tempfile
    import os
    try:
        import fitz
        doc = fitz.open(pdf_path)
        tmp_paths = []
        for i in range(len(doc)):
            page = doc[i]
            pix = page.get_pixmap(dpi=200)
            tmp_fd, tmp_name = tempfile.mkstemp(suffix=f"_p{i}.jpg")
            os.close(tmp_fd)
            pix.save(tmp_name)
            tmp_paths.append(tmp_name)
        return tmp_paths
    except Exception as e:
        logger.error(f"PDF conversion failed: {e}")
        return []


def _parse_json_response(raw: str) -> dict:
    """
    Safely parse the JSON response from the vision model.
    Handles cases where the model wraps output in ```json ... ```.
    """
    raw = raw.strip()
    # Strip markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        logger.warning(f"JSON parse error: {e} | raw={raw[:200]}")
        return {}


# ── OpenAI GPT-4o ─────────────────────────────────────────────────────────────

def extract_with_openai(image_path: str, api_key: str, model: str = "gpt-4o") -> dict:
    """
    Call OpenAI GPT-4o vision API to extract certificate data.
    """
    try:
        from openai import OpenAI
    except ImportError:
        raise RuntimeError("openai package not installed. Run: pip install openai")

    client = OpenAI(api_key=api_key)
    b64, mime = _encode_image_to_base64(image_path)

    response = client.chat.completions.create(
        model=model,
        max_tokens=800,
        temperature=0.0,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime};base64,{b64}",
                            "detail": "high"
                        }
                    },
                    {"type": "text", "text": EXTRACTION_PROMPT}
                ]
            }
        ]
    )

    raw = response.choices[0].message.content
    logger.debug(f"OpenAI raw response: {raw[:300]}")
    return _parse_json_response(raw)


# ── Anthropic Claude ───────────────────────────────────────────────────────────

def extract_with_anthropic(image_path: str, api_key: str, model: str = "claude-sonnet-4-20250514") -> dict:
    """
    Call Anthropic Claude vision API to extract certificate data.
    """
    try:
        import anthropic
    except ImportError:
        raise RuntimeError("anthropic package not installed. Run: pip install anthropic")

    client = anthropic.Anthropic(api_key=api_key)
    b64, mime = _encode_image_to_base64(image_path)

    response = client.messages.create(
        model=model,
        max_tokens=800,
        temperature=0.0,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": mime,
                            "data": b64,
                        }
                    },
                    {"type": "text", "text": EXTRACTION_PROMPT}
                ]
            }
        ]
    )

    raw = response.content[0].text
    logger.debug(f"Anthropic raw response: {raw[:300]}")
    return _parse_json_response(raw)


# ── Google Gemini ──────────────────────────────────────────────────────────────

def extract_with_gemini(image_path: str, api_key: str, model: str = "gemini-2.5-flash") -> dict:
    """
    Call Google Gemini vision API to extract certificate data.
    """
    import time
    try:
        import google.generativeai as genai
    except ImportError:
        raise RuntimeError("google-generativeai package not installed. Run: pip install google-generativeai")

    genai.configure(api_key=api_key)
    from PIL import Image
    try:
        img = Image.open(image_path)
    except Exception as e:
        return {"error": f"Failed to load image: {e}", "confidence": "low"}
    
    m = genai.GenerativeModel(model, generation_config={"temperature": 0.0, "top_k": 1, "top_p": 0.1})
    
    for attempt in range(5):
        try:
            response = m.generate_content([EXTRACTION_PROMPT, img])
            raw = response.text
            logger.debug(f"Gemini raw response: {raw[:300]}")
            return _parse_json_response(raw)
        except Exception as e:
            err_msg = str(e)
            if "429" in err_msg or "Quota" in err_msg or "ResourceExhausted" in str(type(e)):
                if attempt == 4:
                    return {"error": f"Gemini API rate limit failed after 5 attempts: {err_msg}", "confidence": "low"}
                # Quota exceeded, wait enough to refresh 1 minute quota
                logger.warning(f"Gemini rate limit hit. Sleeping 40s before retry... ({attempt + 1}/5)")
                time.sleep(40)
            else:
                if attempt == 4:
                    return {"error": f"Gemini API failed: {err_msg}", "confidence": "low"}
                logger.warning(f"Gemini error: {err_msg}. Retrying in 10s... ({attempt + 1}/5)")
                time.sleep(10)
    
    return {"error": "Failed to process image with Gemini", "confidence": "low"}

# ── Local Ollama ───────────────────────────────────────────────────────────────

def extract_with_ollama(image_path: str, api_url: str = "http://localhost:11434/api/generate", model: str = "llava") -> dict:
    """
    Call Local Ollama vision API (like llava) to extract certificate data.
    """
    import urllib.request
    import json
    
    b64, mime = _encode_image_to_base64(image_path)
    
    payload = {
        "model": model,
        "prompt": EXTRACTION_PROMPT,
        "images": [b64],
        "stream": False,
        "options": {
            "temperature": 0.0,
            "num_predict": 400
        }
    }
    
    try:
        req = urllib.request.Request(
            api_url, 
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        with urllib.request.urlopen(req) as response:
            result = json.loads(response.read().decode('utf-8'))
            raw = result.get("response", "")
            logger.debug(f"Ollama raw response: {raw[:300]}")
            return _parse_json_response(raw)
    except Exception as e:
        logger.error(f"Ollama API failed: {e}")
        return {"error": f"Ollama API failed: {e}", "confidence": "low"}


# ── Unified entry point ────────────────────────────────────────────────────────

def extract_certificate_data(image_path: str, provider: str, api_key: str,
                              model: str = None) -> dict:
    """
    Extract structured certificate data from an image using the configured AI provider.

    Args:
        image_path : Path to the certificate image (JPG/PNG). For PDFs, convert first.
        provider   : "openai" or "anthropic"
        api_key    : API key for the chosen provider
        model      : Model name override (optional)

    Returns:
        dict with keys: student_name, event_name, certificate_type, category,
                        organization, date, description, confidence
        On failure returns {"error": "...", "confidence": "low"}
    """
    if not os.path.exists(image_path):
        return {"error": f"File not found: {image_path}", "confidence": "low"}

    try:
        if provider == "openai":
            m = model or "gpt-4o"
            data = extract_with_openai(image_path, api_key, m)
        elif provider == "anthropic":
            m = model or "claude-sonnet-4-20250514"
            data = extract_with_anthropic(image_path, api_key, m)
        elif provider == "gemini":
            m = model or "gemini-2.5-flash"
            data = extract_with_gemini(image_path, api_key, m)
        elif provider == "ollama":
            m = model or "llava"
            data = extract_with_ollama(image_path, "http://localhost:11434/api/generate", m)
        else:
            return {"error": f"Unknown provider: {provider}", "confidence": "low"}

        # Ensure required keys exist with defaults
        defaults = {
            "student_name": None,
            "event_name": None,
            "certificate_type": "Participation",
            "category": "Other",
            "organization": None,
            "date": None,
            "description": "",
            "confidence": "medium",
        }
        for k, v in defaults.items():
            data.setdefault(k, v)

        # Normalise category
        from config import CATEGORIES
        if data["category"] not in CATEGORIES:
            data["category"] = "Other"

        logger.info(
            f"Extracted: name='{data['student_name']}' "
            f"category='{data['category']}' confidence='{data['confidence']}'"
        )
        return data

    except Exception as e:
        logger.error(f"AI extraction failed for {image_path}: {e}")
        return {"error": str(e), "confidence": "low"}


def process_file(file_path: str, provider: str, api_key: str, model: str = None) -> dict:
    """
    High-level entry: handles both images and PDFs.
    For PDFs, processes the first page only (most certificates are 1 page).
    """
    ext = file_path.rsplit(".", 1)[-1].lower()

    if ext == "pdf":
        tmp_images = _pdf_to_images(file_path)
        if not tmp_images:
            return {"error": "PDF conversion failed", "confidence": "low"}
        result = extract_certificate_data(tmp_images[0], provider, api_key, model)
        # Clean up temp files
        for p in tmp_images:
            try:
                os.unlink(p)
            except Exception:
                pass
        return result
    else:
        return extract_certificate_data(file_path, provider, api_key, model)
