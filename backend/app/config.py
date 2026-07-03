from pathlib import Path
import os


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = PROJECT_ROOT.parent / "frontend"
DATA_ROOT = PROJECT_ROOT / "data"
RAW_DOCS_DIR = DATA_ROOT / "raw"
DB_PATH = Path(os.getenv("LEGAL_CHAT_DB", DATA_ROOT / "legal_chat.db"))

SEARCH_INCLUDE_EXPIRED = os.getenv("SEARCH_INCLUDE_EXPIRED", "1") == "1"
TOP_K = int(os.getenv("TOP_K", "5"))
SCORE_THRESHOLD = float(os.getenv("SCORE_THRESHOLD", "2.0"))
SNIPPET_LENGTH = int(os.getenv("SNIPPET_LENGTH", "400"))
