"""Isolated Windows tests for policy, specialist inventories, quarantine and restore."""

import _winapi
import json
import os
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
import duplicates  # noqa: E402
import preferences as prefs  # noqa: E402
import report  # noqa: E402
import space  # noqa: E402
import specialists as sp  # noqa: E402
import vault  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="phase-one-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "source"
        self.src.mkdir()
        self.cfg = prefs.parse({"quarantine_dir": str(self.root / "quarantine")})
        self.file = self.src / "example.tmp"
        self.file.write_bytes(b"important data")

    def cli(self, *args):
        with (
            patch("operations.home", return_value=self.root / "runtime"),
            patch.object(sys, "argv", ["space.py", *map(str, args)]),
            patch("builtins.print") as out,
        ):
            space.main()
            return json.loads(out.call_args.args[0])


class Policy(Base):
    def test_no_overwrite(self):
        path = self.root / "settings.json"
        result = self.cli("--config", path, "config", "init")
        self.assertEqual(result["settings"]["retention_days"], 30)
        with self.assertRaises(FileExistsError):
            self.cli("--config", path, "config", "init")

    def test_deny(self):
        for obj in [
            {"exclude": "one"},
            {"warn_free": False},
            {"projects": ["relative"]},
            {"auto_delete": True},
            {"retention_days": 1},
            {"top": 500},
        ]:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                prefs.parse(obj)

    def test_exclude_scans(self):
        denied = self.src / "private"
        denied.mkdir()
        (denied / "s").write_bytes(self.file.read_bytes())
        result = audit.measure(self.src, exclude=[denied])
        self.assertEqual(result["files"], 1)
        self.assertEqual(result["excluded"], 1)
        self.assertEqual(duplicates.find([self.src], 1, exclude=[denied])["group_count"], 0)
        self.assertEqual(audit.inventory({"root": denied}, [denied])[0]["status"], "excluded")

    def test_duplicate_keys(self):
        path = self.root / "settings.json"
        path.write_text('{"days":1,"days":60}')
        with self.assertRaises(ValueError):
            prefs.load(path)

    def test_cli_overrides(self):
        path = self.root / "settings.json"
        path.write_text('{"days":15,"warn_free":20}')
        with (
            patch.object(space, "locations", return_value={}),
            patch("cleanup.preview", return_value={}),
            patch.object(space, "drives", return_value=[]),
        ):
            result = self.cli("--config", path, "scan", "--days", 45)
        self.assertEqual(result["history"]["days"], 45)
        self.assertEqual(result["history"]["free_percent"], 20)

    def test_protected(self):
        self.assertTrue(prefs.protected(self.root / ".ssh/key"))
        self.assertTrue(prefs.excluded(self.root, [self.src], True))
        self.assertFalse(prefs.excluded(self.root / "src2", [self.src]))

    def test_levels(self):
        for kind, level in [
            ("预装模型", "protected"),
            ("聊天数据", "high"),
            ("日志", "low"),
            ("缓存", "medium"),
        ]:
            self.assertEqual(sp.risk(dict(status="ok", kind=kind)), level)


class Vault(Base):
    def setUp(self):
        super().setUp()
        self.clock = time.time() + 45 * 86400
        for p in (
            patch.object(cleanup, "location", return_value=self.src),
            patch.object(cleanup, "running", return_value=False),
            patch.object(time, "time", side_effect=lambda: self.clock),
        ):
            p.start()
            self.addCleanup(p.stop)

    def isolate(self, group="temp"):
        plan = vault.quarantine(group, self.cfg)
        self.assertTrue(plan["token"])
        done = vault.quarantine(group, self.cfg, plan["token"])
        self.assertEqual(done["status"], "complete")
        return done["batch"]

    def act(self, action, b):
        plan = vault.manage(action, b, self.cfg)
        return vault.manage(action, b, self.cfg, plan["token"])

    def test_round_trip_and_purge(self):
        b = self.isolate()
        self.assertFalse(self.file.exists())
        self.assertEqual(vault.batches(self.cfg)["batches"][0]["remaining"], 1)
        self.assertEqual(self.act("restore", b)["completed"], 1)
        self.assertEqual(self.file.read_bytes(), b"important data")
        self.assertEqual(self.act("purge", b)["completed"], 1)
        self.assertEqual(vault.batches(self.cfg)["batches"][0]["remaining"], 0)
        self.assertEqual(self.file.read_bytes(), b"important data")

    def test_cli_default_is_quarantine(self):
        path = self.root / "settings.json"
        path.write_text(json.dumps(self.cfg))
        plan = self.cli("--config", path, "clean", "temp")
        self.assertEqual(plan["action"], "quarantine")
        res = self.cli("--config", path, "clean", "temp", "--apply", plan["token"])
        self.assertEqual(res["moved"], 1)
        self.assertTrue(self.cli("--config", path, "batches")["batches"])

    def test_no_overwrite(self):
        b = self.isolate()
        self.file.write_bytes(b"new data")
        plan = vault.manage("restore", b, self.cfg)
        self.assertEqual(plan["conflicts"], 1)
        self.assertIsNone(plan["token"])
        self.assertEqual(self.file.read_bytes(), b"new data")

    def test_conflicting_partial_restore(self):
        (self.src / "more.tmp").write_bytes(b"also")
        b = self.isolate()
        self.file.write_bytes(b"changed")
        self.assertEqual(self.act("restore", b)["status"], "partial")
        self.assertEqual(vault.manage("purge", b, self.cfg)["original_different_or_unverified"], 1)

    def test_purge_original_changes(self):
        b = self.isolate()
        plan = vault.manage("purge", b, self.cfg)
        self.assertEqual(plan["original_absent"], 1)
        self.act("restore", b)
        with self.assertRaises(ValueError):
            vault.manage("purge", b, self.cfg, plan["token"])

    def test_recreate_missing_root(self):
        b = self.isolate()
        self.src.rmdir()
        self.assertEqual(self.act("restore", b)["status"], "complete")
        self.assertTrue(self.file.exists())

    def test_protected_descendant(self):
        (self.src / ".ssh").mkdir()
        with self.assertRaisesRegex(ValueError, "Protected"):
            vault.mg.manifest(self.src)

    def test_cross_action(self):
        b = self.isolate()
        plan = vault.manage("restore", b, self.cfg)
        with self.assertRaises(ValueError):
            vault.manage("purge", b, self.cfg, plan["token"])
        self.assertEqual(vault.batches(self.cfg)["batches"][0]["remaining"], 1)

    def test_two_directions(self):
        plan = vault.quarantine("temp", self.cfg)
        delete = cleanup.preview("temp", cfg=self.cfg)
        with self.assertRaises(ValueError):
            cleanup.clean("temp", plan["token"], self.cfg)
        with self.assertRaises(ValueError):
            vault.quarantine("temp", self.cfg, delete["token"])
        self.assertTrue(self.file.exists())

    def test_no_side_effect_preview(self):
        vault.quarantine("temp", self.cfg, details=True)
        self.assertFalse(Path(self.cfg["quarantine_dir"]).exists())

    def test_ads(self):
        with open(str(self.file) + ":extra", "wb") as f:
            f.write(b"extra bytes")
        b = self.isolate()
        self.act("restore", b)
        with open(str(self.file) + ":extra", "rb") as f:
            self.assertEqual(f.read(), b"extra bytes")

    def test_skip_credential_folder(self):
        secret = self.src / ".ssh"
        secret.mkdir()
        (secret / "s.tmp").write_bytes(b"private")
        self.assertEqual(vault.quarantine("temp-tree", self.cfg)["count"], 1)

    def test_overlap(self):
        self.cfg["quarantine_dir"] = str(self.src / "child")
        with self.assertRaises(ValueError):
            vault.quarantine("temp", self.cfg)
        self.assertTrue(self.file.exists())

    def test_no_delete_logs(self):
        for group in cleanup.LOGS:
            with self.assertRaises(ValueError):
                cleanup.clean(group, "fake")
        self.file = self.file.rename(self.src / "test.log")
        self.isolate("qq-logs")
        self.assertFalse(self.file.exists())

    def test_config_retention_and_exclusion(self):
        self.cfg["retention_days"] = 60
        self.assertIsNone(vault.quarantine("temp", self.cfg)["token"])
        self.cfg["retention_days"] = 30
        self.cfg["exclude"] = [str(self.file)]
        self.assertIsNone(vault.quarantine("temp", self.cfg)["token"])

    def test_restore_exclusion(self):
        b = self.isolate()
        self.cfg["exclude"] = [str(self.src)]
        with self.assertRaises(ValueError):
            vault.manage("restore", b, self.cfg)

    def test_locked_file(self):
        plan = vault.quarantine("temp", self.cfg)
        with self.file.open("rb"):
            result = vault.quarantine("temp", self.cfg, plan["token"])
        self.assertEqual(result["status"], "partial")
        self.assertTrue(self.file.exists())

    def test_failure_keeps_original(self):
        plan = vault.quarantine("temp", self.cfg)
        with patch.object(vault, "copy_verified", side_effect=OSError), self.assertRaises(OSError):
            vault.quarantine("temp", self.cfg, plan["token"])
        self.assertTrue(self.file.exists())

    def test_batch_escape(self):
        with self.assertRaises(ValueError):
            vault.manage("restore", "../other", self.cfg)

    def test_expiration(self):
        plan = vault.quarantine("temp", self.cfg)
        self.clock += 901
        with self.assertRaises(ValueError):
            vault.quarantine("temp", self.cfg, plan["token"])

    def test_changed(self):
        plan = vault.quarantine("temp", self.cfg)
        self.file.write_bytes(b"updated")
        with self.assertRaises(ValueError):
            vault.quarantine("temp", self.cfg, plan["token"])

    def test_damaged_copy(self):
        b = self.isolate()
        target = Path(self.cfg["quarantine_dir"]) / b / "00000000.bin"
        target.write_bytes(b"invalid")
        for action in ("restore", "purge"):
            with self.assertRaises(ValueError):
                vault.manage(action, b, self.cfg)

    def test_receipt(self):
        b = self.isolate()
        path = Path(self.cfg["quarantine_dir"]) / b / "batch.json"
        path.write_text("{}")
        with self.assertRaises(ValueError):
            vault.manage("restore", b, self.cfg)

    def test_redirected_parent(self):
        sub = self.src / "sub"
        sub.mkdir()
        self.file.rename(sub / self.file.name)
        b = self.isolate("temp-tree")
        sub.rmdir()
        _winapi.CreateJunction(str(self.root), str(sub))
        with self.assertRaises(ValueError):
            vault.manage("restore", b, self.cfg)

    @unittest.skipUnless(os.getenv("WSC_TEST_TARGET"), "optional cross-volume test")
    def test_cross_volume(self):
        with tempfile.TemporaryDirectory(dir=os.environ["WSC_TEST_TARGET"]) as parent:
            self.cfg["quarantine_dir"] = str(Path(parent) / "isolated")
            self.assertNotEqual(Path(parent).drive, self.src.drive)
            b = self.isolate()
            self.act("restore", b)
            self.assertEqual(self.file.read_bytes(), b"important data")


class Projects(Base):
    def setUp(self):
        super().setUp()
        self.f = self.src / "package.json"
        self.f.write_bytes(b"{}")
        self.art = self.src / "node_modules"
        self.art.mkdir()
        (self.art / "inner").write_bytes(b"build")

    def test_stale(self):
        result = sp.projects([self.src, self.root], [], 90, now=time.time() + 100 * 86400)
        self.assertEqual(result["projects"], 1)
        self.assertTrue(result["rows"][0]["stale"])
        self.assertEqual(result["rows"][0]["bytes"], 5)
        self.assertNotIn(str(self.src), str(result))

    def test_recent_source(self):
        os.utime(self.f, (10, 10))
        (self.src / "code.js").touch()
        self.assertFalse(sp.projects([self.src], [], 90)["rows"][0]["stale"])

    def test_wrong_marker(self):
        self.f.unlink()
        self.assertFalse(sp.projects([self.src], [], 90)["rows"])

    def test_excluded(self):
        self.assertFalse(sp.projects([self.src], [self.art], 90)["rows"])

    def test_python(self):
        (self.src / ".venv").mkdir()
        (self.src / ".venv/pyvenv.cfg").touch()
        self.assertEqual(len(sp.projects([self.src], [], 90)["rows"]), 2)

    def test_no_link(self):
        _winapi.CreateJunction(str(self.root), str(self.src / "loop"))
        self.assertGreater(sp.projects([self.src], [], 90)["skipped"], 0)

    def test_specialist_report(self):
        with patch.object(sp, "ai_locations", return_value={"Codex": [(self.src, "会话")]}):
            data = sp.ai([], True)
        self.assertEqual(data["rows"][0]["risk"], "high")
        raw = dict(
            drives={},
            cleanup={},
            folders=[],
            projects=sp.projects([self.src], [], 90, True),
            ai=data,
        )
        self.assertNotIn(self.root.name, str(report.public_data(raw)))
        self.assertIn(self.root.name, str(report.public_data(raw, True)))
