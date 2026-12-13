"""Release privacy and restore checks with disposable data only."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import report  # noqa: E402

import setup_skill  # noqa: E402
from examples.demo import sample  # noqa: E402


class ReleaseSafety(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def test_bilingual_exports_omit_private_fields(self):
        data = sample()
        marker = "PRIVATE_CANARY_327"
        data["folders"][0].update(path="C:/" + marker, target="D:/" + marker)
        data["cleanup"]["temp"].update(path=marker, token=marker)
        data["duplicates"]["groups"][0]["paths"] = [marker]
        data["ai"]["rows"][0]["path"] = marker
        data["projects"]["rows"][0]["path"] = marker
        data["performance"]["extra"] = marker
        for language in ("zh", "en"):
            for suffix in ("html", "xlsx", "csv"):
                with self.subTest(language=language, suffix=suffix):
                    path = self.home / (language + "." + suffix)
                    report.export(data, path, language=language)
                    if suffix == "xlsx":
                        with ZipFile(path) as book:
                            content = b"".join(book.read(n) for n in book.namelist())
                    else:
                        content = path.read_bytes()
                    self.assertNotIn(marker.encode(), content)
                    self.assertNotIn(b"C:/Example/", content)
                    if suffix == "html":
                        self.assertIn(b"default-src 'none'", content)
                        self.assertNotIn(b"<script src=", content)

    def test_rollback_preserves_external_state(self):
        dest = setup_skill.manage("install", self.home, True)
        state = self.home / "settings.json"
        state.write_text(json.dumps({"setting": "preserve"}))
        (dest / "VERSION").write_text("0.2.0")
        old = setup_skill.manage("upgrade", self.home, True)
        (old / "scripts/space.py").write_text("changed")
        with self.assertRaises(ValueError):
            setup_skill.manage("rollback", self.home, True, old.name)
        self.assertEqual(json.loads(state.read_text()), {"setting": "preserve"})
        self.assertEqual(
            (dest / "scripts/space.py").read_bytes(), (ROOT / "scripts/space.py").read_bytes()
        )

    def test_unmanaged_report_stays_intact(self):
        for suffix in ("html", "csv", "xlsx"):
            path = self.home / ("personal." + suffix)
            path.write_bytes(b"private")
            with self.assertRaises(FileExistsError):
                report.export(sample(), path, language="en")
            self.assertEqual(path.read_bytes(), b"private")
