"""End-to-end checks on disposable NTFS fixtures, no scheduled task or real app changes."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
APP = Path(os.getenv("WSC_APP", ROOT))
sys.path.insert(0, str(APP / "desktop"))
import engine as e  # noqa: E402


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.local = self.folder / "Local"
        self.local.mkdir()
        self.data = self.folder / "test data 空间"
        self.data.mkdir()
        self.sample = self.data / "example.tmp"
        self.sample.write_bytes(b"test data")
        self.enterContextCompat(patch.dict(os.environ, LOCALAPPDATA=str(self.local)))
        self.enterContextCompat(contextlib.redirect_stderr(io.StringIO()))
        self.enterContextCompat(
            patch.object(e.space, "locations", return_value={"Downloads": self.data})
        )
        self.enterContextCompat(patch.object(e.cleanup, "location", return_value=self.data))
        self.enterContextCompat(patch.object(e.cleanup, "running", return_value=False))

    def enterContextCompat(self, patcher):
        patcher.__enter__()
        self.addCleanup(patcher.__exit__, None, None, None)

    def test_json_pipe(self):
        for q in [{"op": "overview"}, {"op": "tree", "path": str(self.data)}]:
            result = subprocess.run(
                [sys.executable, "-I", "-B", str(APP / "desktop/engine.py")],
                input=json.dumps({"request": q}, ensure_ascii=False).encode(),
                timeout=45,
                check=True,
                capture_output=True,
            )
            self.assertIn("result", json.loads(result.stdout))

    def test_overview_readonly(self):
        result = e.handle(dict(op="overview"))
        self.assertIn("C:", result["health"])
        self.assertFalse(e.operations.home().exists())
        self.assertFalse(result["folders"])

    def test_app_scan_record(self):
        data = e.handle(dict(op="inventory"))
        self.assertEqual(data["folders"][0]["bytes"], 9)
        self.assertIn("en", data["folders"][0])
        self.assertFalse(e.operations.home().exists())
        e.handle(dict(op="record"))
        raw = (e.operations.home() / "history-v1.json").read_text()
        self.assertNotIn("example", raw)
        self.assertEqual(len(json.loads(raw)["samples"]), 1)

    def test_redacted_exports_and_conflicts(self):
        for ext in ("html", "csv", "xlsx"):
            out = self.folder / ("out." + ext)
            request = dict(op="export", language="en")
            e.handle(request, output=out)
            before = out.read_bytes()
            self.assertGreater(len(before), 100)
            self.assertNotIn(self.folder.name.encode(), before)
            with self.assertRaises(ValueError):
                e.handle(request, output=out)
            self.assertEqual(out.read_bytes(), before)
        with self.assertRaises(ValueError):
            e.handle(request, output=self.folder / "run.ps1")

    def test_mapping_and_hashes(self):
        folder = self.data / "sub"
        folder.mkdir()
        (folder / "a.txt").write_bytes(b"x" * 2**20)
        (self.data / "b.txt").write_bytes(b"x" * 2**20)
        stats = e.handle(dict(op="tree", path=str(self.data)))
        self.assertEqual(stats["tree"][1]["name"], "sub")
        self.assertEqual(stats["files"], 3)
        dupes = e.handle(dict(op="duplicates", path=str(self.data), minimum=1))
        self.assertEqual(dupes["group_count"], 1)
        self.assertEqual(len(dupes["groups"][0]["paths"]), 2)
        self.assertEqual(dupes["extra_bytes"], 2**20)
        self.assertTrue((folder / "a.txt").exists())

    def test_safety_boundaries(self):
        for q in [
            dict(op="run", command="echo"),
            dict(op="apply", token="fake"),
            dict(op="preview", verb="permanent", group="temp"),
            dict(op="preview", verb="clean", group="--permanent"),
            dict(op="preview", verb="restore", batch=".."),
            dict(op="tree", path="C:\\"),
            dict(op="tree", path="\\\\host\\share"),
            dict(op="tree", path=str(self.folder / ".ssh")),
            dict(op="schedule", verb="run"),
            dict(op="schedule", verb="preview", at="25:01"),
            dict(op="appearance", value={"theme": "other", "language": "zh"}),
            dict(op="duplicates", path=str(self.data), minimum=0),
        ]:
            with self.subTest(q=q), self.assertRaises(ValueError):
                e.handle(q)
        self.assertTrue(self.sample.exists())

    def test_preferences(self):
        before = e.handle(dict(op="overview"))["options"]
        saved = dict(before, warn_free=15, days=55, quarantine_dir=str(self.folder / "quarantine"))
        req = dict(op="settings", values=saved, previous=before)
        self.assertEqual(e.handle(req), saved)
        with self.assertRaises(ValueError):
            e.handle(req)
        for change in [{"warn_free": 51}, {"days": False}, {"projects": []}, {"exclude": []}]:
            with self.assertRaises(ValueError):
                e.handle(dict(op="settings", values={**saved, **change}, previous=saved))
        val = dict(language="en", theme="dark")
        e.handle(dict(op="appearance", value=val))
        self.assertEqual(e.handle(dict(op="overview"))["appearance"], val)
        self.assertEqual(e.handle(dict(op="overview"))["options"], saved)

    def test_scheduler_preview_only(self):
        self.assertEqual(
            e.handle(dict(op="schedule", verb="preview", at="08:03")), {"status": "preview"}
        )

    def test_quarantine_recovery(self):
        req = dict(op="preview", verb="clean", group="temp")
        with patch("time.time", return_value=time.time() + 33 * 86400):
            self.assertTrue(all("token" not in r for r in e.handle(dict(op="groups"))["rows"]))
            preview = e.handle(dict(req, token="fake", permanent=True))
            self.assertEqual(preview["action"], "quarantine")
            self.assertTrue(self.sample.exists())
            with self.assertRaises(ValueError):
                e.handle(req, token="0.fake")
            result = e.handle(req, token=preview["token"])
            self.assertEqual(result["moved"], 1)
            self.assertFalse(self.sample.exists())
            batch = result["batch"]
            self.assertEqual(e.handle(dict(op="verify", batch=batch))["valid"], 1)
            before = e.handle(dict(op="overview"))["options"]
            with self.assertRaises(ValueError):
                e.handle(
                    dict(
                        op="settings",
                        previous=before,
                        values=dict(before, quarantine_dir=str(self.folder / "other")),
                    )
                )
            for verb in ("restore", "purge"):
                q = dict(op="preview", verb=verb, batch=batch)
                p = e.handle(q)
                self.assertEqual(e.handle(q, token=p["token"])["completed"], 1)
            self.assertEqual(self.sample.read_bytes(), b"test data")
            self.assertEqual(e.handle(dict(op="recovery"))["summary"]["bytes"], 0)

    @unittest.skipUnless(os.getenv("WSC_TEST_TARGET"), "second NTFS volume required")
    def test_routine_explanation_and_undo(self):
        with tempfile.TemporaryDirectory(dir=os.environ["WSC_TEST_TARGET"]) as tmp:
            cfg = dict(e.preferences.defaults(), quarantine_dir=str(Path(tmp) / "isolated"))
            self.sample.write_bytes(b"T" * 12000)
            q = dict(
                mode="routine", only="temp", source=self.folder.drive, allowed=[Path(tmp).drive]
            )
            with (
                patch.object(e.staging, "downloads", return_value=self.folder / "Other downloads"),
                patch.object(e.preferences, "load", return_value=cfg),
                patch("time.time", return_value=time.time() + 33 * 86400),
            ):
                data = e.handle(dict(op="goal", goal=q, lang="zh"))
                self.assertIsNone(data["target"])
                self.assertIn("无法确定", data["guidance"]["temp"]["meaning"])
                self.assertFalse(e.operations.home().exists())
                q.update(baseline=data["baseline"], volume=data["volume"])
                r = e.handle(dict(op="goal", goal=dict(q, protect=["temp"])))
                self.assertFalse(r["steps"])
                req = dict(op="preview", verb="goal-step", goal=q, step="temp")
                p = e.handle(req)
                self.assertTrue(self.sample.exists())
                d = e.handle(req, token=p["token"])
                self.assertEqual(d["restore_action"], "restore")
                self.assertEqual(d["net_change"], d["free_after"] - d["free_before"])
                request = dict(op="preview", verb=d["restore_action"], batch=d["batch"])
                restore = e.handle(request)
                self.assertFalse(self.sample.exists())
                restored = e.handle(request, token=restore["token"])
                self.assertEqual(restored["completed"], 1)
                self.assertIn(self.folder.anchor, restored["measured_drives"])
                self.assertEqual(self.sample.read_bytes(), b"T" * 12000)

    def test_everyday_checkup(self):
        import checkup

        goal = dict(mode="routine", source=self.folder.drive, only="all", selected=[])
        self.enterContextCompat(patch.object(e.staging, "downloads", return_value=self.data))
        self.enterContextCompat(patch.object(checkup.storage, "catalogue", return_value=(
            {self.data: [checkup.storage.describe("Downloads-registry")]}, 0
        )))
        overview = checkup.overview
        def fixture(drive, entries, exclude):
            self.assertEqual(drive.drive, self.folder.drive)
            return overview(self.folder, entries, exclude, self.folder / "users" / "current")
        with patch.object(checkup, "overview", side_effect=fixture) as scan:
            initial = e.handle(dict(op="goal", goal=goal, checkup=True))
            narrow = e.handle(dict(op="goal", goal=dict(goal, only="temp")))
            self.assertEqual(scan.call_count, 1)
        self.assertNotIn("checkup", narrow)
        self.assertEqual(initial["checkup"]["counts"]["files"], 1)
        self.assertEqual(initial["checkup"]["sections"]["move"][0]["path"], str(self.data))
        self.assertEqual(self.sample.read_bytes(), b"test data")
        self.assertFalse(e.operations.home().exists())

    def test_goal_does_not_write_or_infer_files(self):
        with patch.object(e.staging, "downloads", return_value=self.data):
            q = dict(mode="extra", amount="1GB", only="downloads", source=self.folder.drive)
            r = e.handle(dict(op="goal", goal=q))
            self.assertTrue(r["read_only"])
            self.assertEqual(r["files"], [])
            self.assertEqual(r["gap"], 10**9)
            self.assertFalse(e.operations.home().exists())

    def test_reject_injected_goal(self):
        for args in [dict(delete=True), dict(selected=["*"]), dict(protect=["none"])]:
            with self.assertRaises(ValueError):
                e.handle(dict(op="goal", goal=dict(mode="extra", amount="1GB", **args)))

    def test_goal_excludes_quarantine_on_source(self):
        self.sample.write_bytes(b"a" * 8192)
        with patch("time.time", return_value=time.time() + 33 * 86400):
            q = dict(mode="extra", amount="2GiB", only="temp", source=self.folder.drive)
            result = e.handle(dict(op="goal", goal=q))
            self.assertEqual(result["immediate"], 0)
            self.assertEqual(result["skipped"][0]["reason"], "same_drive")

    @unittest.skipUnless(os.getenv("WSC_TEST_TARGET"), "second NTFS volume required")
    def test_goal_selection_recovery(self):
        with tempfile.TemporaryDirectory(dir=os.environ["WSC_TEST_TARGET"]) as tmp:
            target = Path(tmp)
            item = self.data / "selection.mp4"
            item.write_bytes(b"G" * 1024**2)
            q = dict(
                mode="extra",
                amount="1GB",
                only="downloads",
                source=self.data.drive,
                allowed=[target.drive],
                minimum=1,
            )
            self.enterContextCompat(patch.object(e.staging, "downloads", return_value=self.data))
            self.enterContextCompat(
                patch.object(
                    e.staging,
                    "volume_root",
                    side_effect=lambda d: target if d == target.drive else Path(d + "\\"),
                )
            )
            time.sleep(0.1)
            r = e.handle(dict(op="goal", goal=q))
            self.assertFalse(r["files"][0]["checked"])
            self.assertEqual(r["immediate"], 0)
            q.update(baseline=r["baseline"], volume=r["volume"], selected=[r["files"][0]["id"]])
            self.assertEqual(e.handle(dict(op="goal", goal=q))["immediate"], 1024**2)
            req = dict(op="preview", verb="goal-step", goal=q, step="downloads")
            preview = e.handle(dict(req, token="forged"))
            self.assertTrue(item.exists())
            self.assertEqual(preview["files"][0]["path"], str(item))
            d = e.handle(req, token=preview["token"])
            self.assertIn("net_change", d)
            self.assertFalse(item.exists())
            batch = e.handle(dict(op="recovery"))["holds"][0]["batch"]
            req = dict(op="preview", verb="unstage", batch=batch)
            self.assertEqual(e.handle(req, token=e.handle(req)["token"])["completed"], 1)
            self.assertEqual(item.read_bytes(), b"G" * 1024**2)

    def test_download_changed_while_selecting(self):
        with tempfile.TemporaryDirectory(dir=os.environ["WSC_TEST_TARGET"]) as tmp:
            item = self.data / "example.mp4"
            item.write_bytes(b"A" * 1024**2)
            q = dict(
                mode="routine",
                only="downloads",
                source=self.data.drive,
                allowed=[Path(tmp).drive],
                minimum=1,
            )
            with patch.object(e.staging, "downloads", return_value=self.data):
                r = e.handle(dict(op="goal", goal=q))
                self.assertIn("downloads", r["guidance"])
                self.assertEqual(r["download_limits"]["gap"], r["total"] - r["current"])
                q.update(baseline=r["baseline"], volume=r["volume"], selected=[r["files"][0]["id"]])
                item.write_bytes(b"changed since scan")
                with self.assertRaises(ValueError):
                    e.handle(dict(op="preview", verb="goal-step", goal=q, step="downloads"))
                self.assertEqual(item.read_bytes(), b"changed since scan")

    def test_changed_preview(self):
        with patch("time.time", return_value=time.time() + 33 * 86400):
            req = dict(op="preview", verb="clean", group="temp")
            token = e.handle(req)["token"]
            self.sample.write_bytes(b"new value")
            with self.assertRaises(ValueError):
                e.handle(req, token=token)
            self.assertEqual(self.sample.read_bytes(), b"new value")

    @unittest.skipUnless(os.getenv("WSC_TEST_TARGET"), "second NTFS volume required")
    def test_real_migration_and_return(self):
        with tempfile.TemporaryDirectory(dir=os.environ["WSC_TEST_TARGET"]) as target:
            dest = Path(target) / "moved"
            for verb in ("move", "release", "rollback"):
                q = dict(op="preview", verb=verb, source=str(self.data), destination=str(dest))
                preview = e.handle(q)
                self.assertFalse(preview["same_drive"])
                self.assertEqual(e.handle(q, token=preview["token"])["status"], "completed")
                self.assertEqual(self.sample.read_bytes(), b"test data")
            self.assertTrue(e.audit.plain(self.data))
            self.assertEqual((dest / self.sample.name).read_bytes(), b"test data")


if __name__ == "__main__":
    unittest.main(verbosity=2)
