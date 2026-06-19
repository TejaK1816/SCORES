# CertVision AI — Intelligent Certificate Segregation System

Processes student certificates using **AI Vision (GPT-4o or Claude)** — no Tesseract OCR required.
The AI reads the certificate image directly, extracts structured data, matches students, classifies,
deduplicates, and organises files into folders automatically.

---

## Architecture

```
certvision/
├── backend/
│   ├── app.py               ← Flask web server & API routes
│   ├── config.py            ← API keys, paths, thresholds
│   ├── ai_reader.py         ← GPT-4o / Claude vision extraction
│   ├── student_matcher.py   ← CSV loader + RapidFuzz matching
│   ├── duplicate_detector.py← dHash + MD5 duplicate detection
│   ├── database.py          ← SQLite persistence layer
│   └── processor.py         ← Full pipeline orchestrator
│
├── frontend/
│   └── templates/
│       ├── upload.html      ← Batch upload portal
│       └── dashboard.html   ← Analytics dashboard
│
├── data/
│   ├── students.csv         ← Your student database
│   ├── hash_database.json   ← Auto-generated hash store
│   └── certvision.db        ← SQLite results database
│
├── certificates_input/      ← Uploaded files (temporary)
├── certificates_output/     ← Organised output (Student/Category/)
├── logs/app.log
├── requirements.txt
└── run.py
```

---

## Installation

### Step 1 — Python (3.10+ required)

Check: `python --version`

### Step 2 — Install dependencies

```cmd
cd certvision
pip install -r requirements.txt
```

**For PDF support on Windows** (optional):
Download Poppler for Windows from https://github.com/oschwartz10612/poppler-windows/releases
Extract and add the `bin/` folder to your system PATH.

### Step 3 — Configure API key

**Option A — Edit config.py** (recommended for permanent setup):
```python
# backend/config.py
AI_PROVIDER    = "openai"          # or "anthropic"
OPENAI_API_KEY = "sk-your-key-here"
```

**Option B — Environment variable** (no file edits needed):
```cmd
set OPENAI_API_KEY=sk-your-key-here
python run.py
```

**Option C — Set via the web UI** at http://localhost:5000/upload (paste key, click Save)

### Step 4 — Configure your students

Edit `data/students.csv`:
```csv
name,roll_number,department,year
Rahul Sharma,22CS101,CSE,3
Priya Patel,22CS102,ECE,2
```

---

## Running

```cmd
cd certvision
python run.py
```

Open browser → **http://127.0.0.1:5000**

---

## How It Works

```
Upload → AI Vision (GPT-4o/Claude) → Structured JSON
      → Fuzzy Student Match (RapidFuzz)
      → Duplicate Check (dHash + MD5)
      → Save to certificates_output/<Student>/<Category>/
      → Write to SQLite
      → Dashboard update
```

### AI Extraction Prompt
The system sends each certificate image to the vision model with a structured prompt
requesting these fields:
- `student_name` — recipient name
- `event_name` — event or program name  
- `certificate_type` — Participation / Achievement / Winner / Completion
- `category` — Hackathon / Workshop / Internship / Seminar / Sports / Course / Competition / Cultural / Other
- `organization` — issuing body
- `date` — certificate date
- `confidence` — high / medium / low

### Output Folder Structure
```
certificates_output/
├── Rahul Sharma/
│   ├── Hackathon/
│   │   └── 20240115_103045_cert1.jpg
│   └── Workshop/
│       └── 20240115_103102_cert2.png
├── Priya Patel/
│   └── Internship/
│       └── 20240115_103210_cert3.pdf
└── Unknown/
    └── Other/
        └── 20240115_103300_cert4.jpg
```

---

## Dashboard Features

- **Total processed / students / duplicates / errors** — live stats
- **Category distribution** — bar chart
- **Status breakdown** — doughnut chart
- **AI Confidence** — high/medium/low distribution bars
- **Department distribution** — per-branch breakdown
- **Searchable table** — filter by status, search by name/roll/file
- **Retry errors** — one-click reprocess all failed certificates
- **Auto-refresh** every 30 seconds

---

## API Endpoints

| Method | URL | Description |
|--------|-----|-------------|
| GET | `/upload` | Upload portal |
| GET | `/dashboard` | Dashboard |
| POST | `/api/upload` | Upload files & start processing |
| GET | `/api/progress` | Live batch progress |
| GET | `/api/dashboard` | Aggregated stats JSON |
| GET | `/api/results` | Certificate records (filterable) |
| POST | `/api/reprocess` | Retry all error records |
| GET/POST | `/api/config` | Read / update AI provider & key |
| GET | `/logs` | Application log tail |

---

## Supported Models

| Provider | Model | Notes |
|----------|-------|-------|
| OpenAI | `gpt-4o` | Best accuracy, higher cost |
| Anthropic | `claude-sonnet-4-20250514` | Excellent vision, competitive cost |

Switch provider live via the upload UI or `backend/config.py`.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `API key not configured` | Set key in config.py or via the UI |
| PDFs not processing | Install Poppler, add to PATH |
| Poor student matching | Lower `FUZZY_THRESHOLD` in config.py (default 60) |
| Duplicates not caught | Adjust `PHASH_THRESHOLD` in config.py (default 10) |
| Port 5000 busy | Change `port=5000` in run.py |
| Module not found | Run `pip install -r requirements.txt` from the certvision/ folder |
