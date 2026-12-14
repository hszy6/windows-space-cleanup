"""Synthetic plans, offline localization and isolated installer fault injection."""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import english  # noqa: E402
import planner  # noqa: E402
import preferences  # noqa: E402
import report  # noqa: E402
import sheets  # noqa: E402
import space  # noqa: E402

import setup_skill as setup  # noqa: E402
from examples.demo import GIB, sample  # noqa: E402


class Planning(unittest.TestCase):
    def test_budgets(self):
        data = sample()
        plan = data["plan"]
        options = plan["options"]
        self.assertEqual(options["conservative"]["gain"], GIB + GIB // 16)
        self.assertEqual(options["balanced"]["immediate"], 3 * GIB + GIB // 16)
        self.assertEqual(options["balanced"]["remaining"], 4 * GIB - GIB // 16)
        self.assertEqual(options["deep"]["remaining"], 0)
        self.assertEqual(options["deep"]["gain"], 38 * GIB + GIB // 16)
        self.assertNotIn("Example", json.dumps(plan))
        self.assertNotIn("token", json.dumps(plan))
        self.assertEqual(planner.build(data, goal=60 * GIB)["options"]["deep"]["immediate"], 0)
        self.assertEqual(planner.build(data)["options"]["deep"]["gain"], 0)

    def test_capacity(self):
        data = sample()
        data["drives"]["D:\\"]["free"] = 102 * GIB
        plan = planner.build(data, goal=60 * GIB, destination="d", quarantine="D:/Q")
        deep = plan["options"]["deep"]
        self.assertLessEqual(deep["required"]["D:"], 52 * GIB)
        self.assertIn("short_space", [s["reason"] for s in deep["steps"]])
        del data["drives"]["D:\\"]
        self.assertIn(
            "no_destination",
            [s["reason"] for s in planner.build(data, goal=60 * GIB)["options"]["deep"]["steps"]],
        )
        for kwargs in [
            dict(source="xx"),
            dict(source="E:"),
            dict(destination="C:"),
            dict(goal=0),
            dict(goal=201 * GIB),
            dict(strategy="unknown"),
        ]:
            with self.assertRaises(ValueError):
                planner.build(data, **kwargs)

    def test_filter(self):
        data = sample()
        data["folders"][0]["path"] = "C:/Example/Temp/inner"
        data["folders"][1]["path"] = "C:/Example/.ssh"
        data["folders"][2]["status"] = "partial"
        data["folders"][3]["risk"] = "protected"
        data["cleanup"]["dumps"]["errors"] = 1
        data["cleanup"]["vscode-logs"].update(enabled=False)
        deep = planner.build(data, goal=60 * GIB)["options"]["deep"]
        self.assertEqual(deep["gain"], 2 * GIB)
        self.assertEqual(len(deep["steps"]), 2)
        data["cleanup"]["temp-tree"]["bytes"] = 200 * GIB
        self.assertIn(
            "logical_only",
            [
                s["reason"]
                for s in planner.build(data, goal=60 * GIB, quarantine="D:/Q")["options"]["deep"][
                    "steps"
                ]
            ],
        )

    def test_score(self):
        disk = dict(total=200, free=40)
        self.assertEqual(planner.score(disk, {})["score"], 100)
        self.assertEqual(planner.score(disk, dict(alerts=["sudden_growth"] * 2))["score"], 90)
        self.assertEqual(planner.score(dict(total=200, free=10), {})["level"], "critical")

    def test_cli(self):
        data = sample()
        with (
            patch.object(
                sys, "argv", ["space.py", "plan", "--goal-gib", "60", "--strategy", "deep"]
            ),
            patch("preferences.load", return_value=preferences.defaults()),
            patch("space.drives", return_value=data["drives"]),
            patch("space.locations", return_value={}),
            patch("space.inventory", return_value=data["folders"]),
            patch("cleanup.preview", side_effect=lambda key, **kw: data["cleanup"].get(key, {})),
            patch("vault.batches", return_value=dict(summary={})),
            patch("trends.history", return_value=data["history"]) as history,
            patch("sys.stdout", new_callable=io.StringIO) as stdout,
        ):
            space.main()
            plan = json.loads(stdout.getvalue())
            self.assertEqual(plan["strategy"], "deep")
            self.assertEqual(plan["target"], 60 * GIB)
            self.assertFalse(history.call_args.args[1])

    def test_english(self):
        data = report.public_data(sample())
        table = list(sheets.rows(dict(data, language="en")))
        self.assertEqual(table[0][0], "Generated")
        self.assertIn("Plan step", [r[1] for r in table])
        self.assertNotRegex(str(table), "[一-鿿]")
        private = dict(name="下载", path="下载", app="下载")
        self.assertEqual(
            english.localized(private, True), dict(name="下载", path="下载", app="Downloads")
        )


class Upgrade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.dest = setup.manage("install", self.home, True)
        (self.dest / "VERSION").write_text("0.2.0")
        self.marker = self.dest / "extra.txt"
        self.marker.write_text("original")

    def test_roundtrip(self):
        setup.manage("upgrade", self.home)
        self.assertFalse((self.home / "skill-backups").exists())
        old = setup.manage("upgrade", self.home, True)
        self.assertEqual(setup.manage("versions", self.home), [(old.name, "0.2.0", True)])
        with self.assertRaises(ValueError):
            setup.manage("upgrade", self.home, True)
        self.assertEqual(setup.manage("rollback", self.home), old)
        new = setup.manage("rollback", self.home, True, old.name)
        self.assertEqual(self.marker.read_text(), "original")
        self.assertEqual(setup.version(new), setup.version(setup.ROOT))
        setup.manage("rollback", self.home, True, new.name)
        self.assertEqual(setup.version(self.dest), setup.version(setup.ROOT))

    def test_changed(self):
        old = setup.manage("upgrade", self.home, True)
        (old / "extra.txt").write_text("different")
        for name in (old.name, "../" + old.name):
            with self.assertRaises(ValueError):
                setup.manage("rollback", self.home, True, name)
        self.assertFalse(setup.manage("versions", self.home)[0][2])
        self.assertEqual(setup.version(self.dest), setup.version(setup.ROOT))

    def test_short_lived_windows_lock(self):
        rename = Path.rename
        calls = []

        def transient(stage, target):
            if stage.name == setup.NAME and target == self.dest and not calls:
                calls.append(True)
                raise PermissionError(13, "Transient lock", str(stage), 5)
            return rename(stage, target)

        with patch.object(Path, "rename", transient):
            old = setup.manage("upgrade", self.home, True)
        self.assertEqual(calls, [True])
        self.assertEqual((old / self.marker.name).read_text(), "original")
        self.assertEqual(setup.version(self.dest), setup.version(setup.ROOT))

    def test_interrupted(self):
        rename = Path.rename

        def fail(stage, target):
            if stage.name == setup.NAME and target == self.dest:
                raise PermissionError("locked")
            return rename(stage, target)

        with patch.object(Path, "rename", fail), self.assertRaises(PermissionError):
            setup.manage("upgrade", self.home, True)
        self.assertEqual(self.marker.read_text(), "original")
        self.assertEqual(setup.manage("versions", self.home), [])

    def test_recovery(self):
        setup.manage("uninstall", self.home, True)
        setup.manage("rollback", self.home, True)
        self.assertEqual(self.marker.read_text(), "original")
