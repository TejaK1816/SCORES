"""
run.py  —  Score AI launcher
Place this in the certvision/ root folder and run:
    python run.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))

# Optional: set keys via environment before importing app
# os.environ["OPENAI_API_KEY"] = "sk-..."
# os.environ["AI_PROVIDER"]    = "openai"

from app import app

if __name__ == "__main__":
    print("\n" + "=" * 62)
    print("      SCORES - AI-Powered Certificate Segregation")
    print("=" * 62)
    print("  Upload    -> http://127.0.0.1:5001/upload")
    print("  Dashboard -> http://127.0.0.1:5001/dashboard")
    print("  Logs      -> http://127.0.0.1:5001/logs")
    print("=" * 62)
    print("  TIP: Set your API key in backend/config.py")
    print("       or via the UI at /upload\n")
    app.run(debug=True, host="0.0.0.0", port=5001, use_reloader=False)
