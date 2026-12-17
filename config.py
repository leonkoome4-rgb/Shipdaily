"""Settings, read from .env."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
MODEL = os.getenv("SHIPDAILY_MODEL", "claude-sonnet-5-5")           # writes the sites
FAST_MODEL = os.getenv("SHIPDAILY_FAST_MODEL", "claude-haiku-5-5")  # reads and scores complaints (cheaper)

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
VERCEL_TOKEN = os.getenv("VERCEL_TOKEN", "").strip()             # optional: live preview links
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()             # optional: more GitHub searches
REDDIT_CLIENT_ID = os.getenv("REDDIT_CLIENT_ID", "").strip()     # optional: Reddit blocks anonymous scripts
REDDIT_CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET", "").strip()

ACCENT = os.getenv("SHIPDAILY_ACCENT", "")                           # empty = let each site pick its own
MIN_QUALITY = float(os.getenv("SHIPDAILY_MIN_QUALITY", "7"))        # review score a site needs (out of 10)
MAX_FIX_ROUNDS = int(os.getenv("SHIPDAILY_MAX_FIX_ROUNDS", "2"))
DEBUG_DIR = None                                                 # set per run: saves Claude's raw replies
MOCK = os.getenv("SHIPDAILY_MOCK", "") == "1"                       # offline test mode (no API calls)

DATA = ROOT / "data"
RUNS = ROOT / "runs"
DATA.mkdir(exist_ok=True)
RUNS.mkdir(exist_ok=True)
