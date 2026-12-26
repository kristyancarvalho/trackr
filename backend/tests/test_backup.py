from __future__ import annotations

import sqlite3
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trackr.db.backup import create_backup


class BackupTests(unittest.TestCase):
    def test_backup_does_not_use_the_system_temporary_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            media, destination = root / "media", root / "backups"
            media.mkdir()
            destination.mkdir()
            (media / "image.jpg").write_bytes(b"image")
            database = root / "trackr.sqlite3"
            connection = sqlite3.connect(database)
            connection.execute("CREATE TABLE sample (value TEXT)")
            connection.commit()
            connection.close()
            with patch.object(tempfile, "tempdir", str(root / "missing")):
                archive = create_backup(database, media, destination)
            with tarfile.open(archive) as stored:
                names = stored.getnames()
            left = [path.name for path in destination.iterdir()]
        self.assertIn("data/trackr.sqlite3", names)
        self.assertIn("media/image.jpg", names)
        self.assertEqual(left, [archive.name])
