"""Synthetic phase two checks. No real scheduling or desktop notifications."""

import csv
import json
import os
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit  # noqa: E402
import monitoring  # noqa: E402
import preferences  # noqa: E402
import report  # noqa: E402
import sheets  # noqa: E402
import space  # noqa: E402
import trends  # noqa: E402
import views  # noqa: E402


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.raw = dict(drives={"C:\\": dict(total=100, used=90, free=10)}, cleanup={}, folders=[])
        self.path = self.root / "before.json"
        self.cfg = preferences.defaults()
        self.cfg["projects"] = []
        self.now = datetime(2026, 3, 31, 9, 0)
        self.args = SimpleNamespace(
            operation="preview", at="09:05", backup_reminder=False, config=None
        )

    def cli(self, *args):
        with (
            patch.object(sys, "argv", ["space.py", *map(str, args)]),
            patch.object(space, "locations", return_value={}),
            patch("cleanup.preview", return_value={}),
            patch.object(space, "drives", return_value=self.raw["drives"]),
            patch("preferences.load", return_value=self.cfg),
            patch("builtins.print") as out,
        ):
            space.main()
            return json.loads(out.call_args.args[0])


class Tree(Fixture):
    def setUp(self):
        super().setUp()
        self.child = self.root / "private-dir"
        self.sub = self.child / "sub"
        self.sub.mkdir(parents=True)
        for i, folder in enumerate((self.root, self.child, self.sub)):
            (folder / "sample").write_bytes(b"x" * (i + 1))

    def test_total(self):
        result = audit.measure(self.root, tree=True)
        self.assertEqual(result["bytes"], 6)
        rows = result["tree"]
        self.assertEqual([r["parent"] for r in rows], [-1, 0, 1])
        self.assertEqual([r["size"] for r in rows], [6, 5, 3])
        self.assertEqual([r["own"] for r in rows], [1, 2, 3])

    def test_excluded(self):
        data = audit.measure(self.root, tree=True, exclude=[self.child])
        self.assertEqual(data["tree"][0]["size"], 1)
        self.assertEqual(data["skipped"], 1)

    def test_hardlink(self):
        os.link(self.child / "sample", self.root / "hard")
        result = audit.measure(self.root, tree=True)
        self.assertEqual(result["tree"][0]["size"], 6)
        self.assertEqual(result["hardlink_duplicates"], 1)

    def test_limit(self):
        t = views.Tree(self.root)
        for i in range(12):
            t.finish(self.root / str(i), i)
        t.finish(self.root, 8)
        rows = t.render(3)
        self.assertEqual([r["size"] for r in rows], [74, 11, 10])
        self.assertEqual(rows[0]["other"], 45)

    def test_privacy(self):
        self.raw["tree"] = audit.measure(self.root, tree=True)
        self.assertNotIn("private-dir", str(report.public_data(self.raw)))
        self.assertIn("private-dir", str(report.public_data(self.raw, True)))

    def test_empty(self):
        empty = self.root / "empty"
        empty.mkdir()
        self.assertEqual(audit.measure(empty, tree=True)["tree"][0]["size"], 0)

    def test_cli(self):
        self.cli("snapshot", "--output", self.path)
        path = self.root / "report.html"
        self.cli("report", "--tree", self.child, "--compare", self.path, "--output", path)
        html = path.read_text(encoding="utf8")
        self.assertIn('"tree":', html)
        self.assertIn('"comparison":', html)
        self.assertNotIn("private-dir", html)

    def test_missing(self):
        with self.assertRaises(ValueError):
            self.cli("report", "--tree", self.root / "none", "--output", self.root / "report.html")


class Compare(Fixture):
    def test_signed(self):
        views.snapshot(self.raw, self.path)
        for free in (7, 10, 42):
            self.raw["drives"]["C:\\"]["free"] = free
            self.assertEqual(views.compare(self.raw, self.path)["rows"][0]["gain"], free - 10)

    def test_changed_volume(self):
        views.snapshot(self.raw, self.path)
        with patch.object(trends, "disk_id", return_value="other"):
            self.assertFalse(views.compare(self.raw, self.path)["rows"][0]["matched"])

    def test_unplugged(self):
        views.snapshot(self.raw, self.path)
        self.raw["drives"] = {}
        self.assertNotIn("gain", views.compare(self.raw, self.path)["rows"][0])

    def test_malformed(self):
        self.path.write_text("{}")
        with self.assertRaises(ValueError):
            views.compare(self.raw, self.path)

    def test_preserve(self):
        views.snapshot(self.raw, self.path)
        with self.assertRaises(FileExistsError):
            views.snapshot(self.raw, self.path)

    def test_folders(self):
        row = dict(drive="C:", status="ok", path="C:/private", bytes=5, app="demo", kind="cache")
        self.raw["folders"] = [row]
        views.snapshot(self.raw, self.path)
        self.assertNotIn("private", self.path.read_text())
        row["bytes"] = 3
        self.assertEqual(views.compare(self.raw, self.path)["rows"][0]["changes"][0]["delta"], -2)

    def test_period(self):
        series = [
            (i * 86400, dict(total=100, free=30, folders={"a": size}))
            for i, size in enumerate([8, 4, 6])
        ]
        self.assertEqual(
            trends.summarize(series, {"a": ("demo", "cache")}, 10)["changes"][0]["delta"], -2
        )


class Sheets(Fixture):
    def setUp(self):
        super().setUp()
        self.raw["tree"] = dict(
            files=1, skipped=0, tree=[dict(name="=private", size=5, own=5, parent=-1, other=0)]
        )

    def test_csv(self):
        dest = self.root / "out.csv"
        report.export(self.raw, dest, True)
        with dest.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        self.assertIn("'=private", rows[-1])
        self.assertTrue(all(len(r) == 18 for r in rows))

    def test_formula(self):
        for s in ["@cmd", "  +abc", "-x", "\t=1", "\n＝1"]:
            self.assertTrue(sheets.safe(s).startswith("'"))
        self.assertEqual(sheets.safe(-1), -1)

    def test_excel(self):
        dest = self.root / "out.xlsx"
        report.export(self.raw, dest, True)
        with zipfile.ZipFile(dest) as z:
            for name in z.namelist():
                ElementTree.fromstring(z.read(name))
            sheet = z.read("xl/worksheets/sheet1.xml")
            self.assertNotIn(b"<f>", sheet)
            self.assertIn(b"=private", sheet)

    def test_default_private(self):
        for ext in (".xlsx", ".csv"):
            dest = self.root / ("out" + ext)
            report.export(self.raw, dest)
            if ext == ".xlsx":
                with zipfile.ZipFile(dest) as z:
                    self.assertNotIn(b"=private", z.read("xl/worksheets/sheet1.xml"))
            else:
                self.assertNotIn(b"=private", dest.read_bytes())
            with self.assertRaises(FileExistsError):
                report.export(self.raw, dest)


class Monitor(Fixture):
    def check_run(self, now=None, remind=True):
        return monitoring.run(self.raw, self.cfg, remind, directory=self.root, now=now or self.now)

    def test_calendar(self):
        with patch.object(monitoring, "powershell") as notify:
            first = self.check_run()
            self.assertEqual(len(first["reports"]), 3)
            self.assertEqual(len(first["alerts"]), 2)
            self.assertEqual(self.check_run()["reports"], ["latest.html"])
            self.assertEqual(len(self.check_run(datetime(2026, 4, 1))["reports"]), 2)
            self.assertEqual(len(self.check_run(datetime(2026, 4, 6))["reports"]), 2)
            self.assertEqual(notify.call_count, 4)
            self.assertEqual(len(trends.load(self.root / "history-v1.json")), 3)

    def test_quiet(self):
        self.raw["drives"]["C:\\"]["free"] = 75
        with patch.object(monitoring, "powershell") as notify:
            self.assertEqual(self.check_run(remind=False)["alerts"], [])
            notify.assert_not_called()

    def test_failed_notify(self):
        with patch.object(monitoring, "powershell", side_effect=OSError):
            result = self.check_run()
            self.assertFalse(result["notification_requested"])
            self.assertTrue((Path(result["folder"]) / "latest.html").is_file())

    def test_unrelated_report(self):
        part = self.root / "monitor"
        part.mkdir()
        target = part / "latest.html"
        target.write_text("private")
        with self.assertRaisesRegex(ValueError, "Unexpected file"):
            self.check_run()
        self.assertEqual(target.read_text(), "private")

    def test_no_overwrite_hardlink(self):
        part = self.root / "monitor"
        part.mkdir()
        self.path.write_text("mine")
        os.link(self.path, part / "latest.html")
        with self.assertRaises(ValueError):
            self.check_run()
        self.assertEqual(self.path.read_text(), "mine")

    def test_schedule_arguments(self):
        self.args.config = self.root / "sp ace & 更多.json"
        self.args.backup_reminder = True
        for op in ("preview", "install", "pause", "resume", "uninstall", "status"):
            self.args.operation = op
            with patch.object(monitoring, "powershell", return_value="{}") as command:
                monitoring.schedule(self.args)
                kw = command.call_args.kwargs
                self.assertEqual(kw["WSC_OP"], op)
                self.assertIn("monitor run --backup-reminder", kw["WSC_ARGS"])
                self.assertIn(str(self.args.config), kw["WSC_ARGS"])
                self.assertNotIn(str(self.args.config), command.call_args.args[0])

    def test_broken_config_allows_stop(self):
        with (
            patch.object(preferences, "load", side_effect=ValueError),
            patch.object(monitoring, "schedule", return_value={"status": "paused"}),
            patch.object(sys, "argv", ["space.py", "monitor", "pause"]),
            patch("builtins.print") as out,
        ):
            space.main()
            self.assertEqual(json.loads(out.call_args.args[0])["status"], "paused")

    def test_invalid_schedule(self):
        for at in ("24:00", "1:00", "09:60", "03:45;"):
            self.args.at = at
            with self.assertRaises(ValueError):
                monitoring.schedule(self.args)
