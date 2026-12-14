"""Recoverable goals. Never enumerate the user's Downloads or real cleanup roots."""

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cleanup  # noqa: E402
import goals  # noqa: E402
import operations  # noqa: E402
import preferences  # noqa: E402
import space  # noqa: E402
import staging  # noqa: E402
import vault  # noqa: E402

M = 1024**2
G = 10**9
TARGET = os.getenv("WSC_TEST_TARGET")
SPEC = dict(source="C:", mode="extra", amount="20GB", allowed=["D:"])


class GoalTests(unittest.TestCase):
    def test_bytes(self):
        for spelling, value in [
            ("1GB", G),
            ("1 GiB", 2**30),
            ("0.000000001GiB", 2),
            ("12.25gb", 12250000000),
        ]:
            self.assertEqual(goals.amount(spelling), value)

    def test_refuse_ambiguous_amount(self):
        for v in [
            "0GB",
            "-1GiB",
            "60",
            "0.0000000001GB",
            "1G",
            "NaNGB",
            "2e3GB",
            "9999999999GB",
            None,
        ]:
            with self.assertRaises(ValueError):
                goals.amount(v)

    def test_invalid_goal(self):
        for extra in [
            dict(allowed=["C:"]),
            dict(mode="maybe"),
            dict(only="all_files"),
            dict(protect=["unknown"]),
            dict(minimum=True),
            dict(baseline=0),
            dict(volume="0"),
            dict(selected=["bbb"]),
            dict(selected=["a" * 64] * 2),
            dict(selected="yes"),
            dict(irreversible=True),
            dict(allowed=["\\\\share"]),
            dict(only=None),
        ]:
            with self.assertRaises(ValueError):
                goals.normalize({**SPEC, **extra})

    def test_fixed_protections_and_scope(self):
        s = goals.normalize(dict(SPEC, only="logs", protect=["wechat", "qq", "wecom"]))
        self.assertTrue(set(goals.DEFAULTS) <= set(s["protect"]))
        self.assertTrue(goals.permitted("npm-logs", s))
        for group in ["wechat-logs", "qq-logs", "wecom-logs", "temp", "temp-tree", "dumps"]:
            self.assertFalse(goals.permitted(group, s))
        for group in cleanup.ALL:
            self.assertFalse(
                goals.permitted(group, goals.normalize(dict(SPEC, only="temp", protect=["temp"])))
            )

    def test_priority_stop_and_capacity(self):
        rows = [
            dict(key=k, risk=r, bytes=b, destination="D:", required=b + M)
            for k, r, b in [
                ("dumps", "medium", 9 * G),
                ("npm-logs", "low", 5 * G),
                ("temp", "low", 2 * G),
            ]
        ]

        def choose(gap, free):
            return goals.allocate(
                dict(budgets={"D:": free}, total=100 * G, current=20 * G, gap=gap, warnings=[]),
                rows,
                [],
                goals.normalize(SPEC),
            )

        first = choose(G, 30 * G)
        self.assertEqual([x["key"] for x in first["steps"]], ["npm-logs"])
        self.assertFalse(first["achieved"])
        self.assertEqual(first["remaining"], 0)
        second = choose(10 * G, 7 * G)
        self.assertEqual(second["remaining"], 5 * G)
        self.assertEqual(second["skipped"][-1]["reason"], "short_space")

    def test_changing_baseline(self):
        s = goals.normalize(dict(SPEC, allowed=[]))
        with patch.object(
            space, "drives", return_value=[("C:\\", dict(total=100 * G, free=25 * G))]
        ):
            first = goals.measure(s, preferences.defaults())
        s.update(volume=first["volume"], baseline=first["baseline"])
        with patch.object(
            space, "drives", return_value=[("C:\\", dict(total=100 * G, free=33 * G))]
        ):
            self.assertEqual(goals.measure(s, preferences.defaults())["gap"], 12 * G)
            self.assertEqual(
                goals.measure(dict(s, mode="final", amount=60 * G), preferences.defaults())["gap"],
                27 * G,
            )
            for extra in [dict(volume="bad"), dict(baseline=101 * G)]:
                with self.assertRaises(ValueError):
                    goals.measure(dict(s, **extra), preferences.defaults())

    def test_met_skips_inventory(self):
        with (
            patch.object(
                space, "drives", return_value=[("C:\\", dict(total=100 * G, free=70 * G))]
            ),
            patch.object(staging, "downloads", side_effect=AssertionError),
            patch.object(cleanup, "snapshot", side_effect=AssertionError),
        ):
            r = goals.plan(dict(SPEC, mode="final", amount="60GiB"), preferences.defaults())
            self.assertTrue(r["achieved"])
            self.assertEqual(r["steps"], [])

    def test_no_looser_fallback(self):
        with patch.object(
            space, "drives", return_value=[("C:\\", dict(total=100 * G, free=95 * G))]
        ):
            r = goals.plan(
                dict(SPEC, only="downloads", protect=["downloads"]), preferences.defaults()
            )
            self.assertEqual(
                r["warnings"],
                ["unavailable_drive", "no_destination", "above_capacity", "protected_scope"],
            )
            self.assertEqual(r["remaining"], 20 * G)
            self.assertEqual(r["immediate"], 0)

    def test_required_preview(self):
        for action, token in [
            ("goal-step", None),
            ("goal-step", ""),
            ("unstage", 3),
            ("purge", "x"),
        ]:
            with self.assertRaises(ValueError):
                goals.operation(
                    action, {"goal": SPEC, "step": "temp"}, preferences.defaults(), token
                )


@unittest.skipUnless(TARGET, "Need two local NTFS volumes")
class CrossVolume(unittest.TestCase):
    def use(self, p):
        self.addCleanup(p.stop)
        return p.start()

    def temp(self, folder=None):
        tmp = tempfile.TemporaryDirectory(dir=folder)
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def setUp(self):
        self.first = self.temp()
        self.other = self.temp(TARGET)
        self.assertNotEqual(self.first.drive, self.other.drive)
        self.root = self.first / "Downloads 测试"
        self.root.mkdir()
        self.old = self.first / "Temp files"
        self.old.mkdir()
        self.use(patch.dict(os.environ, LOCALAPPDATA=str(self.first)))
        self.use(patch.object(staging, "downloads", return_value=self.root))
        self.use(
            patch.object(
                cleanup,
                "location",
                side_effect=lambda g, *a, **kw: self.old if g.startswith("temp") else None,
            )
        )
        self.use(
            patch.object(
                staging,
                "volume_root",
                side_effect=lambda d: (
                    self.other if d == self.other.drive.upper() else Path(d + "\\")
                ),
            )
        )
        self.cfg = dict(preferences.defaults(), quarantine_dir=str(self.other / "isolated"))
        self.q = dict(
            SPEC,
            source=self.first.drive.upper(),
            only="downloads",
            allowed=[self.other.drive.upper()],
            minimum=1,
        )
        self.p = self.root / "sample.zip"
        self.p.write_bytes(b"a" * M)
        self.ads = Path(str(self.p) + ":Zone.Identifier")
        self.ads.write_bytes(b"[ZoneTransfer]\r\nZoneId=3\r\n")

        self.wait_ready(self.p)

    def wait_ready(self, p):
        # Zone.Identifier can trigger a delayed background open on new NTFS fixtures.
        time.sleep(0.08)
        for _ in range(100):
            if staging.unlocked(p):
                return
            time.sleep(0.01)
        self.fail("Test fixture is still open")

    def scan(self, **changes):
        self.q.update(changes)
        r = goals.plan(self.q, self.cfg, True)
        self.q.update(volume=r["volume"], baseline=r["baseline"])
        return r

    def choose(self):
        rows = self.scan()["files"]
        self.assertTrue(rows)
        return self.scan(selected=[r["id"] for r in rows])

    def step(self, key="downloads", token=None):
        return goals.operation("goal-step", dict(step=key, goal=self.q), self.cfg, token, True)

    def stage(self):
        self.choose()
        result = self.step(token=self.step()["token"])
        self.assertEqual(result["status"], "complete", result.get("stop_reason"))
        self.assertFalse(self.p.exists())
        return result

    def restore(self, batch, token=None):
        return goals.operation("unstage", dict(batch=batch), self.cfg, token, True)

    def test_default_threshold_and_privacy(self):
        self.assertEqual(self.scan(minimum=100)["files"], [])
        a = self.scan(minimum=1)
        self.assertEqual(a["pending"], 1)
        self.assertEqual(a["immediate"], 0)
        self.assertFalse(a["files"][0]["checked"])
        self.assertNotIn(
            str(self.root), json.dumps(goals.plan(self.q, self.cfg), ensure_ascii=False)
        )
        self.assertNotIn("path", goals.plan(self.q, self.cfg)["files"][0])
        self.assertFalse(operations.home().exists())

    def test_scope_and_exclusions(self):
        for extra in [
            dict(protect=["downloads"]),
            dict(protect=["archives"]),
            dict(exclude=[str(self.root)]),
            dict(exclude=[str(self.p)]),
        ]:
            self.assertFalse(goals.plan(dict(self.q, **extra), self.cfg)["files"])
        for suffix in [".jpg", ".docx", ".gguf", ".vhdx", ".db", ".tmp", ".part"]:
            self.p.with_suffix(suffix).write_bytes(b"t" * M)
        for name in ["notes", "Pictures", "WXWork", "Projects"]:
            sub = self.root / name
            sub.mkdir()
            if name == "notes":
                (sub / "pyproject.toml").touch()
            (sub / "work.zip").write_bytes(b"z" * M)
        self.assertEqual(len(self.scan()["files"]), 1)
        self.assertFalse(goals.plan(self.q, dict(self.cfg, projects=[str(self.root)]))["files"])

    def test_hardlink_and_open(self):
        with self.p.open("rb"):
            self.assertEqual(self.scan()["files"], [])
        os.link(self.p, self.root / "other.zip")
        self.assertEqual(self.scan()["files"], [])

    def test_unavailable_or_same_target(self):
        with self.assertRaises(ValueError):
            staging.validate_destination(self.first.drive, self.root, [])
        r = self.scan(allowed=[])
        self.assertIn("no_destination", r["warnings"])
        self.assertEqual(self.choose()["immediate"], 0)

    def test_destination_short(self):
        disks = [
            (self.first.drive + "\\", dict(total=100 * G, free=30 * G)),
            (self.other.drive + "\\", dict(total=100 * G, free=10 * G + M)),
        ]
        with patch.object(space, "drives", return_value=disks):
            r = self.choose()
            self.assertFalse(r["steps"])
            self.assertEqual(r["remaining"], 20 * G)
            self.assertIn("short_space", r["warnings"])

    def test_stop_after_first_selection(self):
        p = self.root / "second.mp4"
        p.write_bytes(b"2" * (2 * M))
        self.wait_ready(p)
        self.q.update(amount="0.001GB")
        r = self.choose()
        self.assertEqual(r["immediate"], 2 * M)
        self.assertEqual([f["included"] for f in r["files"]], [True, False])
        self.assertEqual(self.step()["files"][0]["path"], str(p))
        self.assertTrue(self.p.exists())

    def test_round_trip_ads_and_measurement(self):
        old = vault.fingerprint(self.p)
        r = self.stage()
        self.assertEqual(r["net_change"], r["free_after"] - r["free_before"])
        self.assertEqual(r["remaining"], max(0, r["target"] - r["free_after"]))
        batch = r["batch"]
        self.assertEqual(staging.batches()[0]["batch"], batch)
        self.assertNotIn("destination", staging.batches()[0])
        self.assertFalse(vault.batches(self.cfg)["batches"])
        payload = staging.payload(Path(staging.batches(True)[0]["destination"]), 0)
        self.assertEqual(vault.fingerprint(payload), old)
        preview = self.restore(batch)
        self.assertFalse(self.p.exists())
        self.assertEqual(self.restore(batch, preview["token"])["completed"], 1)
        self.assertEqual(vault.fingerprint(self.p), old)
        self.assertEqual(vault.fingerprint(payload), old)
        self.assertEqual(self.restore(batch)["conflicts"], 1)
        self.assertIsNone(self.restore(batch)["token"])

    def test_interrupted_copy(self):
        self.choose()
        token = self.step()["token"]

        def interrupt(src, dst, expected):
            dst.write_bytes(src.read_bytes()[:300])
            raise OSError("Interrupted")

        with (
            patch.object(vault, "copy_verified", side_effect=interrupt),
            self.assertRaises(OSError),
        ):
            self.step(token=token)
        self.assertEqual(self.p.stat().st_size, M)
        self.assertEqual(staging.batches()[0]["status"], "interrupted")
        with self.assertRaises(ValueError):
            self.restore(staging.batches()[0]["batch"])

    def test_corrupt_on_copy(self):
        self.choose()
        token = self.step()["token"]
        copy = vault.copy_verified

        def corrupt(src, dst, expected):
            copy(src, dst, expected)
            Path(str(dst) + ":Zone.Identifier").write_bytes(b"tampered")

        with patch.object(vault, "copy_verified", side_effect=corrupt):
            self.assertEqual(self.step(token=token)["moved"], 0)
        self.assertIn(b"ZoneId=3", self.ads.read_bytes())
        self.assertTrue(self.p.exists())

    def test_changed_after_preview(self):
        self.choose()
        token = self.step()["token"]
        self.p.write_bytes(b"b" * M)
        with self.assertRaises(ValueError):
            self.step(token=token)
        self.assertTrue(self.p.exists())
        self.assertFalse(staging.batches())

    def test_change_same_size_time(self):
        self.choose()
        token = self.step()["token"]
        s = self.p.stat()
        self.ads.write_bytes(b"X" * self.ads.stat().st_size)
        os.utime(self.p, ns=(s.st_atime_ns, s.st_mtime_ns))
        self.wait_ready(self.p)
        with self.assertRaisesRegex(ValueError, "Changed download preview"):
            self.step(token=token)
        self.assertTrue(self.p.exists())

    def test_preview_bound_to_scope(self):
        self.choose()
        token = self.step()["token"]
        self.q.update(protect=["wechat"])
        with self.assertRaises(ValueError):
            self.step(token=token)
        self.assertTrue(self.p.exists())

    def test_changed_folder_or_receipt(self):
        batch = self.stage()["batch"]
        with (
            patch.object(staging, "downloads", return_value=self.old),
            self.assertRaises(ValueError),
        ):
            self.restore(batch)
        folder, _ = staging.load(batch)
        (folder / "receipt.json").write_text("{}")
        self.assertEqual(staging.batches()[0]["status"], "inspect_manually")
        with self.assertRaises(ValueError):
            self.restore(batch)
        self.assertTrue(staging.payload(folder, 0).exists())

    def test_conflict_after_preview(self):
        b = self.stage()["batch"]
        token = self.restore(b)["token"]
        self.p.write_bytes(b"new file")
        with self.assertRaises(ValueError):
            self.restore(b, token)
        self.assertEqual(self.p.read_bytes(), b"new file")

    def test_damaged_and_good_in_one_batch(self):
        other = self.root / "sub" / "second.mp4"
        other.parent.mkdir()
        other.write_bytes(b"B" * (2 * M))
        self.wait_ready(other)
        b = self.stage()["batch"]
        folder, _ = staging.load(b)
        staging.payload(folder, 0).write_bytes(b"damaged")
        result = self.restore(b)
        self.assertEqual((result["damaged"], result["count"]), (1, 1))
        self.assertEqual(self.restore(b, result["token"])["status"], "partial")
        self.assertTrue(self.ads.exists())
        self.assertFalse(other.exists())

    def test_restore_low_space(self):
        b = self.stage()["batch"]
        with patch.object(staging.shutil, "disk_usage", return_value=SimpleNamespace(free=M)):
            self.assertIsNone(self.restore(b)["token"])
            self.assertFalse(self.restore(b)["enough_space"])
        self.assertFalse(self.p.exists())

    def test_partial_removal_recoverable(self):
        other = self.root / "second.mp4"
        other.write_bytes(b"B" * (2 * M))
        self.wait_ready(other)
        self.choose()
        token = self.step()["token"]
        original = staging.mg.remove_verified

        def remove(p, expected, file_key):
            if p == self.p:
                raise OSError("busy")
            original(p, expected, file_key)

        with patch.object(staging.mg, "remove_verified", side_effect=remove):
            result = self.step(token=token)
        self.assertEqual(result["moved"], 1)
        self.assertEqual(result["retained"], 1)
        b = result["batch"]
        self.assertEqual(staging.batches()[0]["status"], "partial")
        self.assertEqual(self.restore(b, self.restore(b)["token"])["completed"], 1)
        self.assertEqual(other.stat().st_size, 2 * M)

    def old_files(self):
        self.q.update(only="temp")
        (self.old / "a.tmp").write_bytes(b"a" * 50000)
        sub = self.old / "sub"
        sub.mkdir()
        (sub / "b.tmp").write_bytes(b"b" * 80000)
        self.wait_ready(sub / "b.tmp")
        self.use(patch.object(time, "time", return_value=int(time.time()) + 32 * 86400))

    def test_same_drive_zero(self):
        self.old_files()
        self.cfg.update(quarantine_dir=str(self.first / "isolated"))
        r = self.scan()
        self.assertEqual(r["immediate"], 0)
        self.assertEqual(r["skipped"][0]["reason"], "same_drive")

    def test_avoid_double_count_and_apply(self):
        self.old_files()
        r = self.scan()
        self.assertEqual(r["immediate"], 130000)
        self.assertEqual(len(r["steps"]), 1)
        key = r["steps"][0]["key"]
        preview = self.step(key)
        self.assertEqual(preview["count"], 2)
        result = self.step(key, preview["token"])
        self.assertEqual(result["moved"], 2)
        self.assertEqual(vault.batches(self.cfg)["summary"]["bytes"], 130000)

    def test_exclusions_can_only_narrow(self):
        self.old_files()
        self.assertEqual(self.scan(exclude=[str(self.old / "sub")])["immediate"], 50000)
        self.assertEqual(self.scan(protect=["temp"])["immediate"], 0)
        self.assertEqual(self.scan(protect=[], allowed=[])["immediate"], 0)

    def test_goal_temp_never_enters_downloads_or_projects(self):
        self.old_files()
        (self.old / "sub" / "package.json").touch()
        self.assertEqual(self.scan()["immediate"], 50000)
        with patch.object(staging, "downloads", return_value=self.old):
            self.assertEqual(self.scan()["immediate"], 0)

    def test_least_risk_top_suffices(self):
        self.old_files()
        r = self.scan(amount="0.00001GB")
        self.assertEqual([s["key"] for s in r["steps"]], ["temp"])

    def test_cli_round_trip(self):
        from argparse import ArgumentParser

        parser = ArgumentParser()
        goals.register(parser.add_subparsers(dest="action"))

        def run(*words):
            return goals.cli(parser.parse_args(list(words)), self.cfg)

        args = [
            "--source-drive",
            self.first.drive,
            "--destination-drive",
            self.other.drive,
            "--extra",
            "2GB",
            "--only",
            "downloads",
            "--min-mib",
            "1",
        ]
        r = run("goal", *args)
        self.assertNotIn("path", r["files"][0])
        args += [
            "--select",
            r["files"][0]["id"],
            "--baseline",
            str(r["baseline"]),
            "--volume",
            r["volume"],
        ]
        p = run("goal-step", *args, "--step", "downloads")
        self.assertNotIn("files", p)
        b = run("goal-step", *args, "--step", "downloads", "--apply", p["token"])["batch"]
        self.assertEqual(run("holds")["holds"][0]["batch"], b)
        r = run("unstage", b)
        self.assertNotIn("files", r)
        self.assertEqual(run("unstage", b, "--apply", r["token"])["completed"], 1)

    def test_guards_reject_writers_and_replacement(self):
        fingerprint = vault.fingerprint(self.p)
        with staging.read_guard(self.p, fingerprint):
            for p in (self.p, self.ads):
                with self.assertRaises(OSError), p.open("r+b"):
                    self.fail("Verified copy allowed a writer")
        with self.assertRaises(ValueError):
            staging.mg.remove_verified(self.p, fingerprint, [0, 0])
        self.assertEqual(vault.fingerprint(self.p), fingerprint)

    def test_redirected_downloads_do_not_free_source(self):
        with patch.object(staging, "downloads", return_value=self.other):
            r = self.scan()
            self.assertEqual(r["downloads_drive"], self.other.drive)
            self.assertIn("downloads_elsewhere", r["warnings"])
            self.assertEqual(r["immediate"], 0)
