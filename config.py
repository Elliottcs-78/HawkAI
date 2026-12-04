import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
WRITABLE = Path("/tmp/hawkai") if os.getenv("VERCEL") else BASE_DIR
LOG_DIR = Path(os.getenv("HAWKAI_LOG_DIR", WRITABLE / "logs"))
CACHE_DIR = Path(os.getenv("HAWKAI_CACHE_DIR", WRITABLE / "cache"))
DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")

# Live app: explanations and chat (GEN), choosing narratives (FAST), reading the student's query (LITE).
GEN_MODEL = os.getenv("HAWKAI_GEN_MODEL", "claude-haiku-5-5")
FAST_MODEL = os.getenv("HAWKAI_FAST_MODEL", "claude-haiku-5-5")
LITE_MODEL = os.getenv("HAWKAI_LITE_MODEL", "claude-haiku-5-5")
# One-off index building: chunking, cataloguing and checking the narratives.
BUILD_MODEL = os.getenv("HAWKAI_BUILD_MODEL", "claude-sonnet-5-5")
# How hard Claude thinks before answering: low, medium or high.
LIVE_EFFORT = os.getenv("HAWKAI_LIVE_EFFORT", "low")
BUILD_EFFORT = os.getenv("HAWKAI_BUILD_EFFORT", "medium")

NUM_OPTIONS = int(os.getenv("HAWKAI_NUM_OPTIONS", "5"))
# 25 (not 14) because the free embedding model needs a wider net to catch what Gemini's found in 14.
NUM_CANDIDATES = int(os.getenv("HAWKAI_NUM_CANDIDATES", "25"))
MIN_RELEVANCE = int(os.getenv("HAWKAI_MIN_RELEVANCE", "5"))

SUGGESTIONS = os.getenv("HAWKAI_SUGGESTIONS", "on").lower() != "off"

MAX_MESSAGE_CHARS = 2000
MAX_HISTORY_TURNS = 24
