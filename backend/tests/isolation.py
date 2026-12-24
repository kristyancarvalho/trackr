import atexit
import os
import tempfile
from pathlib import Path

STORAGE = tempfile.TemporaryDirectory(prefix="trackr-tests-")
atexit.register(STORAGE.cleanup)

os.environ.pop("TRACKR_DATABASE_URL", None)
os.environ["TRACKR_DATA_DIR"] = STORAGE.name
os.environ["TRACKR_MEDIA_DIR"] = str(Path(STORAGE.name) / "media")
os.environ["TRACKR_CONFIG_PATH"] = str(Path(STORAGE.name) / "trackr.toml")
Path(os.environ["TRACKR_CONFIG_PATH"]).write_text("", encoding="utf-8")
