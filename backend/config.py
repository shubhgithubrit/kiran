import os

from dotenv import load_dotenv

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
GEMINI_LIVE_MODEL = os.getenv("GEMINI_LIVE_MODEL", "gemini-3.1-flash-live-preview")
DB_PATH = os.getenv("KIRAN_DB_PATH", "kiran.db")
CHROMA_PATH = os.getenv("KIRAN_CHROMA_PATH", "chroma_store")
MAX_EXTENSION_DAYS = int(os.getenv("KIRAN_MAX_EXTENSION_DAYS", "7"))
