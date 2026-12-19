"""Exercise the developer formatter with disposable files only."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import format_one


class FormatScope(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / "desktop" / "feature.py"
        self.path.parent.mkdir()
        self.path.write_bytes(b"x=1\n")
        self.neighbor = self.path.with_name("other.py")
        self.neighbor.write_bytes(b"private=0\n")
        self.name = "desktop/feature.py"

    def test_console_rejects_truncated_and_duplicate_operation_flags(self):
        script = Path(__file__).resolve().parents[1] / "scripts/space.py"
        for options in [
            ["clean", "temp", "--perm"],
            ["clean", "temp", "--app", "test"],
            ["clean", "temp", "--apply", "first", "--apply=second"],
            ["--delete-approved", "test"],
        ]:
            with self.subTest(options=options):
                process = subprocess.run(
                    [sys.executable, "-I", "-B", str(script), *options],
                    cwd=self.root,
                    env=dict(os.environ, LOCALAPPDATA=str(self.root)),
                    capture_output=True,
                    timeout=30,
                )
                self.assertEqual(process.returncode, 2, process.stderr[-300:])
                self.assertFalse((self.root / "WindowsSpaceCleanup").exists())

    def test_no_roots_folders_splats_or_globs(self):
        with patch.object(format_one.subprocess, "check_output") as git:
            names = [
                "",
                ".",
                "/",
                "\\",
                "D:",
                "D:\\",
                "D:/desktop/main.py",
                "desktop",
                "desktop/../other.py",
                "./desktop/feature.py",
                "desktop/*.py",
                "desktop//feature.py",
                "other/feature.py",
                "desktop/feature.py:extra",
                "desktop/profile.md",
                *self.name,
            ]
            for name in names:
                with self.subTest(name=name), self.assertRaises(ValueError):
                    format_one.target(self.root, name)
            git.assert_not_called()

    def test_no_linked_or_untracked_input(self):
        with patch.object(format_one.subprocess, "check_output", return_value=b""):
            with self.assertRaises(ValueError):
                format_one.target(self.root, self.name)
        os.link(self.path, self.root / "second.py")
        with self.assertRaises(ValueError):
            format_one.target(self.root, self.name)

    def test_formatter_gets_only_stdin_and_rechecks_selection(self):
        with (
            patch.object(format_one, "ROOT", self.root),
            patch.object(
                format_one.subprocess, "check_output", return_value=self.name.encode() + b"\0"
            ),
            patch.object(format_one.subprocess, "run") as tool,
        ):
            tool.return_value.stdout = b"x = 1\n"
            token = format_one.run(self.name)
            self.assertEqual(self.path.read_bytes(), b"x=1\n")
            self.assertEqual(tool.call_args.kwargs["input"], b"x=1\n")
            self.assertEqual(tool.call_args.args[0][-1], "-")
            self.assertNotIn(self.name, tool.call_args.args[0])
            self.path.write_bytes(b"x=2\n")
            with self.assertRaises(ValueError):
                format_one.run(self.name, token)
            self.assertEqual(self.path.read_bytes(), b"x=2\n")
            tool.return_value.stdout = b"x = 2\n"
            format_one.run(self.name, format_one.run(self.name))
            self.assertEqual(self.path.read_bytes(), b"x = 2\n")
            self.assertEqual(self.neighbor.read_bytes(), b"private=0\n")
