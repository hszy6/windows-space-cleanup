"""Run only against fresh, temporary fixtures on Windows."""

import _winapi
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit  # noqa: E402
import cleanup  # noqa: E402
import migration as mg  # noqa: E402


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(
            prefix="wsc-test-", dir=Path.home() / "AppData/Local/Temp"
        )
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.src = self.base / "模拟 聊天数据"
        self.src.mkdir()
        self.sub = self.src / "空目录"
        self.sub.mkdir()
        self.file = self.src / "数据.txt"
        self.file.write_bytes(b"hello")
        self.dst = self.base / "new"


class Inventory(Fixture):
    def test_deep(self):
        os.link(self.file, self.sub / "second")
        (self.sub / "other.dat").write_bytes(b"data")
        result = audit.measure(self.src, 2)
        self.assertEqual(result["bytes"], 9)
        self.assertEqual(result["hardlink_duplicates"], 1)
        self.assertEqual(sum(result["by_directory"].values()), 9)
        self.assertNotIn("path", result["largest_files"][0])
        self.assertEqual(audit.measure(self.src, 1, True)["largest_files"][0]["bytes"], 5)

    def test_link(self):
        _winapi.CreateJunction(str(self.src), str(self.dst))
        self.assertEqual(audit.measure(self.dst)["target"], str(self.src))
        self.assertEqual(audit.measure(self.base, 2)["bytes"], 5)

    def test_partial(self):
        with patch("audit.os.scandir", side_effect=PermissionError):
            result = audit.measure(self.src)
        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["status"], "partial")

    def test_alias(self):
        rows = audit.inventory(
            {"one": self.src, "two": self.src, "nested": self.sub, "missing": self.dst}
        )
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["labels"], ["one", "two"])
        self.assertEqual(rows[1]["also_under"], str(self.src))
        self.assertEqual(rows[2]["status"], "missing")


class Cleanup(Fixture):
    def setUp(self):
        super().setUp()
        self.tmp = self.src / "sample.tmp"
        self.tmp.write_bytes(b"old")
        self.clock = time.time() + 32 * 86400
        for p in (
            patch.object(cleanup, "location", return_value=self.src),
            patch.object(cleanup.time, "time", side_effect=lambda: self.clock),
        ):
            p.start()
            self.addCleanup(p.stop)

    def test_apply(self):
        plan = cleanup.preview("temp")
        self.assertEqual(plan["count"], 1)
        self.assertTrue(self.tmp.exists())
        self.assertNotIn("files", plan)
        result = cleanup.clean("temp", plan["token"])
        self.assertEqual(result["removed"], 1)
        self.assertTrue(self.file.exists())
        self.assertFalse(self.tmp.exists())

    def test_recent(self):
        self.clock -= 31 * 86400
        self.assertFalse(cleanup.preview("temp")["count"])

    def test_nested_and_hardlinks(self):
        os.link(self.tmp, self.src / "alias.tmp")
        (self.sub / "ok.tmp").write_bytes(b"other")
        self.assertEqual(cleanup.preview("temp")["count"], 0)
        self.assertEqual(cleanup.preview("temp-tree")["count"], 1)

    def test_link_escape(self):
        self.dst.mkdir()
        outside = self.dst / "protected.tmp"
        outside.write_bytes(b"data")
        _winapi.CreateJunction(str(self.dst), str(self.sub / "link"))
        plan = cleanup.preview("temp-tree")
        self.assertEqual(plan["count"], 1)
        self.assertEqual(cleanup.clean("temp-tree", plan["token"])["removed"], 1)
        self.assertFalse(self.tmp.exists())
        self.assertTrue(outside.exists())

    def test_expired(self):
        token = cleanup.preview("temp")["token"]
        self.clock += 901
        with self.assertRaises(ValueError):
            cleanup.clean("temp", token)
        self.assertTrue(self.tmp.exists())

    def test_locked(self):
        token = cleanup.preview("temp")["token"]
        with self.tmp.open("rb"):
            self.assertEqual(cleanup.clean("temp", token)["skipped"], 1)
        self.assertTrue(self.tmp.exists())

    def test_wrong_group(self):
        with self.assertRaises(ValueError):
            cleanup.clean("temp-tree", cleanup.preview("temp")["token"])

    def test_changed(self):
        token = cleanup.preview("temp")["token"]
        self.tmp.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            cleanup.clean("temp", token)
        self.assertTrue(self.tmp.exists())

    def test_excluded(self):
        self.tmp.chmod(0o444)
        self.addCleanup(self.tmp.chmod, 0o666)
        (self.src / "empty.tmp").touch()
        self.assertEqual(cleanup.preview("temp")["count"], 0)

    def test_unavailable(self):
        with patch.object(cleanup, "location", return_value=None):
            self.assertFalse(cleanup.preview("temp")["enabled"])
            with self.assertRaises(ValueError):
                cleanup.clean("temp", str(int(self.clock)) + ".invented")

    def test_preview_explicit_list(self):
        self.assertEqual(
            cleanup.preview("temp", True)["files"], [{"path": str(self.tmp), "bytes": 3}]
        )

    def test_dumps(self):
        (self.src / "app.dmp").write_bytes(b"dump")
        self.assertEqual(cleanup.preview("dumps")["count"], 1)
        with patch.object(cleanup, "running", return_value=True):
            self.assertFalse(cleanup.preview("npm-logs")["enabled"])


class Move(Fixture):
    def setUp(self):
        super().setUp()
        self.engine = mg.Migration(self.src, self.dst)

    def apply(self, action):
        plan = self.engine.run(action)
        return self.engine.run(action, plan["token"])

    def test_roundtrip(self):
        with open(str(self.file) + ":extra", "wb") as f:
            f.write(b"named")
        expected = mg.manifest(self.src)
        self.apply("move")
        self.assertTrue(os.path.samefile(self.src, self.dst))
        self.assertEqual(mg.manifest(self.dst), expected)
        self.assertEqual(mg.manifest(self.engine.backup), expected)
        self.apply("rollback")
        self.assertTrue(audit.plain(self.src))
        self.assertEqual(mg.manifest(self.src), expected)
        self.assertTrue(self.dst.exists())

    def test_active_changes_after_release(self):
        self.apply("move")
        self.file.write_bytes(b"new data")
        self.apply("release")
        self.assertFalse(self.engine.old.exists())
        self.apply("rollback")
        self.assertTrue(audit.plain(self.src))
        self.assertEqual(self.file.read_bytes(), b"new data")
        self.assertTrue(self.sub.exists())
        self.assertEqual((self.engine.backup / self.file.name).read_bytes(), b"hello")

    def test_different_live_tree(self):
        self.apply("move")
        self.file.write_bytes(b"updated")
        self.apply("rollback")
        self.assertEqual(self.file.read_bytes(), b"updated")
        self.assertTrue(self.engine.old.exists())

    def test_changed_source(self):
        plan = self.engine.run("move")
        self.assertFalse(self.dst.exists())
        self.file.write_bytes(b"updated")
        with self.assertRaises(ValueError):
            self.engine.run("move", plan["token"])
        self.assertFalse(self.dst.exists())

    def test_release_uses_original(self):
        self.apply("move")
        self.file.write_bytes(b"more recent changes")
        (self.src / "newfile").write_bytes(b"more")
        plan = self.engine.run("release")
        self.assertEqual((plan["files"], plan["bytes"]), (1, 5))
        self.engine.run("release", plan["token"])
        self.assertEqual(self.file.read_bytes(), b"more recent changes")

    def test_incomplete_release(self):
        (self.src / "another").write_bytes(b"extra")
        self.apply("move")
        (self.engine.old / "another").unlink()
        plan = self.engine.run("release")
        self.assertTrue(plan["partial_original"])
        self.engine.run("release", plan["token"])
        self.assertTrue((self.engine.backup / "another").exists())

    def test_release_race(self):
        self.apply("move")
        old = self.engine.old / self.file.name
        snapshot = mg.manifest(self.engine.old)
        mtime = old.stat().st_mtime_ns
        old.write_bytes(b"other")
        os.utime(old, ns=(mtime, mtime))
        with self.assertRaisesRegex(ValueError, "no longer matches"):
            self.engine.release(snapshot)
        self.assertEqual(old.read_bytes(), b"other")

    def test_stream_release(self):
        with open(str(self.file) + ":Zone.Identifier", "wb") as f:
            f.write(b"test")
        self.apply("move")
        self.apply("release")
        self.apply("rollback")
        with open(str(self.file) + ":Zone.Identifier", "rb") as f:
            self.assertEqual(f.read(), b"test")

    def test_bad_backup(self):
        self.apply("move")
        (self.engine.backup / self.file.name).write_bytes(b"bad")
        with self.assertRaises(ValueError):
            self.engine.run("release")
        self.assertTrue(self.engine.old.exists())

    def test_foreign_target(self):
        self.dst.mkdir()
        with self.assertRaises(ValueError):
            self.engine.run("move")

    def test_nested(self):
        with self.assertRaises(ValueError):
            mg.Migration(self.src, self.src / "new")

    def test_short_space(self):
        with patch.object(shutil, "disk_usage", return_value=shutil._ntuple_diskusage(1, 1, 0)):
            with self.assertRaises(ValueError):
                self.engine.run("move")

    def test_protected(self):
        with self.assertRaises(ValueError):
            mg.Migration(Path.home(), self.dst)

    def test_linked_child(self):
        self.dst.mkdir()
        _winapi.CreateJunction(str(self.dst), str(self.src / "link"))
        with self.assertRaises(ValueError):
            mg.manifest(self.src)

    def test_process(self):
        (self.base / "WXWork").mkdir()
        with patch.object(mg, "running", return_value=True):
            with self.assertRaisesRegex(ValueError, "Close WXWork"):
                mg.Migration(self.base / "WXWork", self.dst).run("move")

    def test_interrupt(self):
        self.apply("move")
        self.src.rename(self.engine.pending)
        self.apply("recover")
        self.assertEqual(self.file.read_bytes(), b"hello")

    def test_wrong_token_no_writes(self):
        with self.assertRaisesRegex(ValueError, "Preview changed"):
            self.engine.run("move", str(int(time.time())) + ".invalid")
        self.assertFalse(self.dst.exists())
        self.assertFalse(self.engine.state.exists())

    def test_no_release_if_old_changes(self):
        self.apply("move")
        (self.engine.old / "unique").write_bytes(b"keep")
        with self.assertRaisesRegex(ValueError, "Original changed"):
            self.engine.run("release")
        self.assertTrue((self.engine.old / "unique").exists())

    def test_conflicting_recovery(self):
        self.apply("move")
        self.file.write_bytes(b"new data")
        self.src.rename(self.engine.pending)
        with self.assertRaisesRegex(ValueError, "diverged"):
            self.engine.run("recover")
        self.assertTrue(self.engine.old.exists())

    def test_refuse_hardlink(self):
        os.link(self.file, self.src / "copy")
        with self.assertRaisesRegex(ValueError, "Hard link"):
            self.engine.run("move")

    def test_switch_failure(self):
        with self.assertRaises(FileNotFoundError):
            mg.swap(self.src, self.dst, self.engine.old)
        self.assertTrue(self.file.exists())

    def test_copy_failure(self):
        token = self.engine.run("move")["token"]
        with patch.object(mg, "copy_tree", side_effect=OSError):
            with self.assertRaises(OSError):
                self.engine.run("move", token)
        self.assertTrue(self.file.exists())

    def test_actual_cli(self):
        def cli(*args):
            command = [sys.executable, "-B", str(SCRIPTS / "space.py"), *map(str, args)]
            return json.loads(
                subprocess.check_output(command, env={**os.environ, "LOCALAPPDATA": str(self.base)})
            )

        for verb in ("move", "release", "rollback"):
            args = (verb, self.src, self.dst)
            plan = cli(*args)
            self.assertEqual(cli(*args, "--apply", plan["token"])["status"], "completed")

    @unittest.skipUnless(os.getenv("WSC_TEST_TARGET"), "optional cross-volume test")
    def test_cross_volume(self):
        with tempfile.TemporaryDirectory(dir=os.environ["WSC_TEST_TARGET"]) as tmp:
            self.dst = Path(tmp) / "跨盘测试"
            self.assertNotEqual(self.dst.drive, self.src.drive)
            self.engine = mg.Migration(self.src, self.dst)
            self.apply("move")
            self.apply("release")
            self.apply("rollback")
            self.assertEqual(self.file.read_bytes(), b"hello")


if __name__ == "__main__":
    unittest.main()
