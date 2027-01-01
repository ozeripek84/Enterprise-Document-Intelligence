import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = Path(os.getenv("ARCHIVE_DIR", ROOT / "data" / "archive"))

US = os.getenv("OUR_COMPANY", "Ostrava Kitchens Ltd")  # the buyer in every contract

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen3.5:4b")
LLM_TIMEOUT = 300  # seconds
MAX_TRIES = 2  # an answer that does not pass the checks is asked for once more, then a person looks at it
