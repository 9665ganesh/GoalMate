"""Vercel entry point for the GoalMate FastAPI app."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
GOALMATE_DIR = PROJECT_ROOT / "GoalMate"
if str(GOALMATE_DIR) not in sys.path:
    sys.path.insert(0, str(GOALMATE_DIR))

from GoalMate.app import app  # noqa: E402
