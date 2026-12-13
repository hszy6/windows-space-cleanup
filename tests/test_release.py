"""Packaging and installer regression tests. Never use the actual Codex home."""

import _winapi
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import package_skill as package  # noqa: E402
from check_bundle import check  # noqa: E402

import setup_skill as setup  # noqa: E402


class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "中文 Home"

    def test_tag(self):
        with self.assertRaises(ValueError):
            package.build(self.root, "v0.0.0-invalid")
        self.assertFalse(list(self.root.iterdir()))

    def test_checksum(self):
        z = package.build(self.root, package.version())
        digest = hashlib.sha256(z.read_bytes()).hexdigest()
        self.assertEqual(z.with_suffix(".zip.sha256").read_text().split(), [digest, z.name])
        with self.assertRaises(FileExistsError):
            package.build(self.root)

    def test_reproducible(self):
        a = package.build(self.root / "a")
        b = package.build(self.root / "b")
        self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_bundle(self):
        z = package.build(self.root)
        with ZipFile(z) as archive:
            self.assertEqual(len(archive.namelist()), len(set(setup.FILES)))
            self.assertFalse(any(n.endswith((".json", ".log", ".pyc")) for n in archive.namelist()))
        check(self.root)

    def test_tamper(self):
        package.build(self.root).write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "Checksum"):
            check(self.root)

    def test_redirected_output_western_codepage(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                ROOT / "setup_skill.py",
                "install",
                "--home",
                self.home,
                "--apply",
            ],
            capture_output=True,
            env={**os.environ, "PYTHONIOENCODING": "cp1252"},
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.home / "skills" / setup.NAME / "VERSION").is_file())
        self.assertIn(b"Applied", result.stdout)

    def test_preview(self):
        dest = setup.manage("install", self.home)
        self.assertFalse(self.home.exists())
        self.assertEqual(dest.name, setup.NAME)

    def test_backup(self):
        dest = setup.manage("install", self.home, True)
        marker = dest / "private.txt"
        marker.write_text("keep")
        with self.assertRaises(FileExistsError):
            setup.manage("install", self.home, True)
        setup.manage("uninstall", self.home)
        self.assertTrue(marker.exists())
        backup = setup.manage("uninstall", self.home, True)
        self.assertEqual((backup / marker.name).read_text(), "keep")
        self.assertFalse(dest.exists())

    def test_foreign(self):
        dest = self.home / "skills" / setup.NAME
        dest.mkdir(parents=True)
        with self.assertRaises(ValueError):
            setup.manage("uninstall", self.home, True)
        self.assertTrue(dest.exists())

    def test_junction(self):
        target = self.root / "real"
        target.mkdir()
        _winapi.CreateJunction(str(target), str(self.home))
        with self.assertRaises(ValueError):
            setup.manage("install", self.home, True)
        self.assertFalse(list(target.iterdir()))

    def test_partial(self):
        with patch("setup_skill.shutil.copyfile", side_effect=OSError):
            with self.assertRaises(OSError):
                setup.manage("install", self.home, True)
        self.assertFalse((self.home / "skills" / setup.NAME).exists())

    def test_release_docs(self):
        self.assertIn(package.version(), (ROOT / "CHANGELOG.md").read_text(encoding="utf8"))
        for name in ("SECURITY.md", "README.en.md", "NOTICE.md", "docs/testing.md"):
            self.assertIn(name, setup.FILES)
