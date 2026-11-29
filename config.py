"""Application configuration."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


class Config:
    SECRET_KEY = os.environ.get(
        "SPLITORA_SECRET_KEY",
        os.environ.get("MEALMATE_SECRET_KEY", "local-development-key-change-me"),
    )
    DATABASE = os.environ.get(
        "SPLITORA_DATABASE",
        os.environ.get("MEALMATE_DATABASE", str(BASE_DIR / "mealmate.sqlite3")),
    )
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024
