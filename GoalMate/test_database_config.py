"""Force the test process onto a throwaway SQLite database before app imports."""

import atexit
import os
import shutil
import tempfile
from pathlib import Path

TEST_DATABASE_DIRECTORY = Path(tempfile.mkdtemp(prefix="goalmate-tests-"))
TEST_DATABASE_PATH = TEST_DATABASE_DIRECTORY / "isolated.sqlite"
os.environ.pop("VERCEL", None)
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DATABASE_PATH.as_posix()}"
atexit.register(shutil.rmtree, TEST_DATABASE_DIRECTORY, ignore_errors=True)
