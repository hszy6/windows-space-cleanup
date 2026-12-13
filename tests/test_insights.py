"""Regression tests use an isolated folder and synthetic disk counters."""

import _winapi
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import duplicates as dup  # noqa: E402
import report  # noqa: E402
import space  # noqa: E402
import trends as tr  # noqa: E402

NOW = 1_800_000_000
G = tr.GIB


def reading(free=80, total=100, folder=1):
    return dict(
        drives={"C:\\": dict(free=free * G, total=total * G, used=(total - free) * G)},
        folders=[
            dict(
                drive="C:",
                status="ok",
                bytes=folder * G,
                path="C:/PRIVATE-NAME",
                labels=["Chrome"],
                app="Chrome",
                kind="缓存",
            )
        ],
        cleanup={},
    )


class Local(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "history"
        self.store = self.folder / "history-v1.json"

    def scan(self, day, free=80, save=True, **kw):
        return tr.history(
            reading(free), record=save, directory=self.folder, now=NOW + day * tr.DAY, **kw
        )["volumes"]["C:"]


class Trends(Local):
    def test_readonly(self):
        self.assertEqual(self.scan(0, save=False)["alerts"], [])
        self.assertFalse(self.folder.exists())

    def test_coalesce_day_and_keep_private(self):
        self.scan(0, 80)
        self.scan(0, 79)
        self.assertEqual(len(tr.load(self.store)), 1)
        self.assertEqual(self.scan(1, 78)["delta"], G)
        data = self.store.read_text()
        for secret in ("PRIVATE-NAME", "Chrome", "token"):
            self.assertNotIn(secret, data)

    def test_window(self):
        self.scan(0)
        self.scan(80)
        result = self.scan(91, days=7)
        self.assertEqual(len(result["points"]), 1)
        self.assertEqual(len(tr.load(self.store)), 2)

    def test_low_first_sample(self):
        current = self.scan(0, 15, free_percent=15)
        self.assertIn("low_free", current["alerts"])
        self.assertIsNone(current["rate"])
        self.assertIsNone(current["days_to_reserve"])

    def test_rate_and_reserve(self):
        for day in range(4):
            result = self.scan(day, 21 - day)
        self.assertEqual(result["rate"], G)
        self.assertEqual(result["days_to_reserve"], 8)
        self.assertIn("reserve_soon", result["alerts"])
        self.assertEqual(result["delta"], 3 * G)

    def test_recovery_stops_prediction(self):
        for day, free in enumerate([21, 20, 19, 18, 19]):
            result = self.scan(day, free)
        self.assertIsNone(result["days_to_reserve"])

    def test_short_interval(self):
        self.scan(0, 80)
        self.assertIn("sudden_growth", self.scan(1, 76)["alerts"])
        self.assertNotIn("sudden_growth", self.scan(8, 60)["alerts"])

    def test_robust_rate_irregular_dates(self):
        for day in [0, 2, 4, 8, 9]:
            r = self.scan(day, 80 - day)
        self.assertEqual(r["rate"], G)
        self.assertIn("above_baseline", self.scan(10, 67)["alerts"])

    def test_capacity_change(self):
        self.scan(0)
        result = tr.history(reading(total=200), directory=self.folder, now=NOW + tr.DAY)
        self.assertEqual(len(result["volumes"]["C:"]["points"]), 1)

    def test_identity_change(self):
        self.scan(0)
        with patch.object(tr, "disk_id", return_value="changed"):
            result = tr.history(reading(), directory=self.folder, now=NOW + tr.DAY)
        self.assertEqual(len(result["volumes"]["C:"]["points"]), 1)

    def test_intraday(self):
        self.scan(0, 80)
        result = tr.history(reading(65), directory=self.folder, now=NOW + 60)["volumes"]["C:"]
        self.assertEqual(result["intraday_delta"], 15 * G)
        self.assertIn("sudden_growth", result["alerts"])
        self.assertEqual(len(result["points"]), 1)
        self.assertIsNone(result["rate"])

    def test_cli_export(self):
        raw = reading()
        first = self.root / "copyA"
        first.mkdir()
        for name in ("very-private.bin", "second.bin"):
            (first / name).write_bytes(b"x" * 1024**2)
        out = self.root / "test.html"
        with (
            patch.dict(os.environ, {"LOCALAPPDATA": str(self.root)}),
            patch.object(space, "drives", return_value=raw["drives"].items()),
            patch.object(space, "locations", return_value={}),
            patch("cleanup.preview", return_value={"token": "sensitive-token"}),
            patch.object(
                sys,
                "argv",
                [
                    "space.py",
                    "report",
                    "--record",
                    "--duplicates",
                    str(first),
                    "--output",
                    str(out),
                ],
            ),
            patch("builtins.print"),
        ):
            space.main()
        html = out.read_text(encoding="utf8")
        for private in ["very-private.bin", "sensitive-token", str(first), self.root.name]:
            self.assertNotIn(private, html)
        self.assertIn('"group_count":1', html)
        self.assertIn('"recorded":true', html)

    def test_no_forecast_after_gap(self):
        for day in range(3):
            self.scan(day, 80 - day)
        self.assertIsNone(self.scan(45, 40, days=90)["rate"])

    def test_corrupted_history(self):
        self.scan(0)
        self.store.write_bytes(b"not-json")
        view = tr.history(reading(), directory=self.folder, now=NOW + 1)
        self.assertIn("error", view)
        with self.assertRaises(ValueError):
            self.scan(1)
        self.assertEqual(self.store.read_bytes(), b"not-json")

    def test_change_and_overlap(self):
        self.scan(0)
        raw = reading(folder=4)
        raw["history"] = tr.history(raw, directory=self.folder, now=NOW + tr.DAY)
        c = raw["history"]["volumes"]["C:"]["changes"]
        self.assertEqual(c, [dict(app="Chrome", kind="缓存", delta=3 * G)])
        raw["folders"][0]["also_under"] = "private"
        self.assertFalse(
            tr.history(raw, directory=self.folder, now=NOW + tr.DAY)["volumes"]["C:"]["changes"]
        )

    def test_failed_replace(self):
        self.scan(0)
        before = self.store.read_bytes()
        with patch.object(tr.os, "replace", side_effect=OSError):
            with self.assertRaises(ValueError):
                self.scan(1)
        self.assertEqual(self.store.read_bytes(), before)

    def test_future_rejected(self):
        self.scan(1)
        with self.assertRaises(ValueError):
            self.scan(0)

    def test_cli_record(self):
        raw = reading()
        with (
            patch.dict(os.environ, {"LOCALAPPDATA": str(self.root)}),
            patch.object(space, "drives", return_value=raw["drives"].items()),
            patch.object(space, "locations", return_value={}),
            patch("cleanup.preview", return_value={}),
            patch.object(sys, "argv", ["space.py", "scan", "--record"]),
            patch("builtins.print") as out,
        ):
            space.main()
            self.assertTrue(json.loads(out.call_args.args[0])["history"]["recorded"])
            self.assertTrue((self.root / "WindowsSpaceCleanup/history-v1.json").is_file())


class Duplicates(Local):
    def setUp(self):
        super().setUp()
        self.src = self.root / "files"
        self.src.mkdir()
        self.a = self.src / "private-first"
        self.b = self.src / "other"
        self.a.write_bytes(b"same")
        self.b.write_bytes(b"same")

    def find(self, **kw):
        return dup.find([self.src], minimum=1, **kw)

    def test_equal_content(self):
        found = self.find()
        self.assertEqual(found["group_count"], 1)
        self.assertEqual(found["extra_bytes"], 4)
        self.assertNotIn("private-first", str(found))
        self.assertEqual(self.a.read_bytes(), b"same")
        self.assertEqual(self.b.read_bytes(), b"same")

    def test_same_size_different_middle(self):
        edge = b"0" * 65536
        self.a.write_bytes(edge + b"a" + edge)
        self.b.write_bytes(edge + b"b" + edge)
        result = self.find()
        self.assertEqual(result["hashed"], 2)
        self.assertEqual(result["group_count"], 0)

    def test_different_samples(self):
        self.b.write_bytes(b"diff")
        self.assertEqual(self.find()["hashed"], 0)

    def test_multiple_roots(self):
        p = self.root / "more"
        p.mkdir()
        (p / "third").write_bytes(b"same")
        result = dup.find([self.src, p], minimum=1)
        self.assertEqual(result["extra_bytes"], 8)
        self.assertEqual(result["groups"][0]["count"], 3)

    def test_nested(self):
        self.assertEqual(dup.find([self.root, self.src, self.root], minimum=1)["roots"], 1)

    def test_links(self):
        os.link(self.a, self.src / "hard")
        _winapi.CreateJunction(str(self.src), str(self.src / "loop"))
        found = self.find()
        self.assertFalse(found["groups"])
        self.assertEqual(found["hardlinks"], 2)
        self.assertEqual(found["skipped"], 1)

    def test_threshold(self):
        self.assertEqual(dup.find([self.src])["eligible"], 0)

    def test_limit(self):
        for name in ("x", "y"):
            (self.src / name).write_bytes(b"larger")
        found = self.find(limit=1)
        self.assertEqual(found["group_count"], 2)
        self.assertEqual(found["extra_bytes"], 10)
        self.assertEqual(len(found["groups"]), 1)
        self.assertEqual(found["groups"][0]["size"], 6)

    def test_file_changes(self):
        key = dup.signature(self.a.stat())
        self.a.write_bytes(b"not same")
        with self.assertRaises(OSError):
            dup.hash_file(self.a, key, False)

    def test_denied(self):
        with patch.object(dup, "hash_file", side_effect=PermissionError):
            self.assertEqual(self.find()["errors"], 2)

    def test_reject_volume(self):
        with self.assertRaises(ValueError):
            dup.find([Path(self.root.anchor)])

    def test_hide_private(self):
        raw = reading()
        raw["duplicates"] = self.find(show_paths=True)
        raw["history"] = tr.history(raw, directory=self.folder)
        self.assertIn("private-first", str(report.public_data(raw, True)))
        snapshot = str(report.public_data(raw))
        for value in ("PRIVATE-NAME", "private-first", tr.identifier("C:/PRIVATE-NAME")):
            self.assertNotIn(value, snapshot)
