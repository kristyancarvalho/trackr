import os
import sqlite3
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path


def create_backup(database: Path, media: Path, destination: Path) -> Path:
    name = f"trackr-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.tar.gz"
    archive_path = destination / name
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=destination) as directory:
        snapshot = Path(directory) / "trackr.sqlite3"
        source = sqlite3.connect(database)
        target = sqlite3.connect(snapshot)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
        partial = Path(directory) / name
        with tarfile.open(partial, "w:gz") as archive:
            archive.add(snapshot, arcname="data/trackr.sqlite3")
            archive.add(media, arcname="media")
        partial.chmod(0o660)
        partial.replace(archive_path)
    return archive_path


def main() -> None:
    data = Path(os.environ.get("TRACKR_DATA_DIR", "/data"))
    media = Path(os.environ.get("TRACKR_MEDIA_DIR", "/media"))
    destination = Path(os.environ.get("TRACKR_BACKUP_DIR", "/backup"))
    print(create_backup(data / "trackr.sqlite3", media, destination).name)


if __name__ == "__main__":
    main()
