"""Read-only synthetic scans, crash recovery, journal and CLI safety."""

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

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit  # noqa: E402
import cleanup  # noqa: E402
import migration as mg  # noqa: E402
import monitoring  # noqa: E402
import operations as op  # noqa: E402
import preferences as prefs  # noqa: E402
import scanning  # noqa: E402
import space  # noqa: E402
import specialists  # noqa: E402
import vault  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() / "AppData/Local/Temp")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "source"
        self.src.mkdir()
        self.data = self.src / "private.tmp"
        self.data.write_bytes(b"keep")
        self.dest = self.root / "copy"
        self.runtime = self.root / "WindowsSpaceCleanup"
        self.cfg = prefs.parse(dict(quarantine_dir=str(self.root / "quarantine")))
        self.config = self.root / "test.json"
        self.config.write_text(json.dumps(self.cfg))
        self.start(patch.object(op, "home", return_value=self.runtime))

    def start(self, mock):
        value = mock.start()
        self.addCleanup(mock.stop)
        return value

    def cli(self, *args):
        with (
            patch.object(sys, "argv", ["space.py", "--config", str(self.config), *map(str, args)]),
            patch("builtins.print") as out,
        ):
            space.main()
            return json.loads(out.call_args.args[0])


class Journal(Base):
    def test_parallel(self):
        with op.exclusive():
            with self.assertRaisesRegex(ValueError, "write lock"):
                with op.exclusive():
                    self.fail("duplicate writer")
        with op.exclusive():
            self.assertTrue(self.runtime.is_dir())

    def test_incomplete_history(self):
        original = op.save

        def fail(path, rows):
            if rows[-1]["status"] != "started":
                raise OSError("out of space")
            original(path, rows)

        err = io.StringIO()
        with (
            patch.object(op, "save", side_effect=fail),
            contextlib.redirect_stderr(err),
            op.transaction("move"),
        ):
            pass
        self.assertIn("incomplete", err.getvalue())
        self.assertEqual(op.history()[0]["status"], "started")

    def test_monitor_reminders(self):
        raw = dict(
            drives={"C:/": dict(total=1024, used=100, free=924)},
            cleanup={},
            folders=[],
            quarantine=dict(over_limit=True, interrupted=1),
        )
        with patch.object(monitoring, "powershell") as notify:
            result = monitoring.run(raw, self.cfg, directory=self.runtime)
            self.assertEqual(len(result["alerts"]), 2)
            notify.assert_called_once()

    def test_process_lock(self):
        with op.exclusive():
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    "-c",
                    "import sys; sys.path.insert(0, sys.argv[1]); "
                    "import operations; operations.exclusive().__enter__()",
                    str(Path(space.__file__).resolve().parent),
                ],
                cwd=Path(space.__file__).parent,
                env={**os.environ, "LOCALAPPDATA": str(self.root)},
                capture_output=True,
                timeout=30,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"write lock", result.stderr)

    def test_log(self):
        with op.transaction("move") as output:
            output.update(files=3, source="private", token="do-not-log")
        with self.assertRaises(OSError):
            with op.transaction("purge"):
                raise OSError("private")
        rows = self.cli("operations")["operations"]
        self.assertEqual([r["status"] for r in rows], ["stopped", "complete"])
        self.assertNotIn("private", str(rows))
        self.assertNotIn("token", str(rows))

    def test_recover_old(self):
        self.runtime.mkdir()
        op.save(self.runtime / "operations-v1.json", [{"status": "started"}] * 500)
        with op.transaction("quarantine", "temp") as result:
            result.update(skipped=2)
        self.assertEqual(len(op.history(500)), 500)
        self.assertEqual([r["status"] for r in op.history(2)], ["partial", "interrupted"])

    def test_reject_hardlink(self):
        self.runtime.mkdir()
        os.link(self.data, self.runtime / "operations-v1.json")
        with self.assertRaises(ValueError):
            op.history()

    def test_doctor(self):
        with patch.object(monitoring, "schedule", return_value={"status": "not_installed"}):
            result = self.cli("doctor")
        self.assertEqual(result["status"], "ok")
        self.assertNotIn(str(self.root), str(result))
        self.assertFalse(self.runtime.exists())

    def test_doctor_broken(self):
        self.config.write_text("{")
        with patch.object(monitoring, "schedule", side_effect=ValueError):
            report = self.cli("doctor")
        self.assertEqual(report["status"], "review")
        self.assertFalse(report["checks"]["settings"]["ok"])

    def test_powershell(self):
        with patch.object(
            subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"{}", b"")
        ):
            self.assertEqual(monitoring.powershell("test"), "{}")
        with patch.object(
            subprocess, "run", return_value=subprocess.CompletedProcess([], 1, b"", b"failed")
        ):
            with self.assertRaises(ValueError):
                monitoring.powershell("test")


class Inventory(Base):
    def scan(self):
        with op.exclusive(), scanning.session(incremental=True) as task:
            stats = audit.measure(self.src, tree=True)
        return stats, task.stats

    def test_repeat(self):
        self.assertEqual(self.scan()[1]["reused"], 0)
        self.assertEqual(self.scan()[1]["reused"], 1)
        self.assertNotIn("private.tmp", (self.runtime / "inventory-v1.json").read_text())
        self.data.write_bytes(b"changed")
        stats, perf = self.scan()
        self.assertEqual(perf["reused"], 0)
        self.assertEqual(stats["bytes"], 7)
        self.data.unlink()
        self.assertEqual(self.scan()[0]["files"], 0)

    def test_deep_mutation(self):
        sub = self.src / "inner"
        sub.mkdir()
        f = sub / "a"
        f.write_bytes(b"test")
        self.scan()
        f.write_bytes(b"new")
        stats, perf = self.scan()
        self.assertEqual(perf["reused"], 1)
        self.assertEqual(stats["tree"][0]["size"], 7)

    def test_hardlinks(self):
        os.link(self.data, self.src / "link")
        self.scan()
        result, perf = self.scan()
        self.assertEqual(perf["reused"], 0)
        self.assertEqual(result["files"], 1)

    def test_batches(self):
        for i in range(513):
            (self.src / str(i)).touch()
        self.scan()
        result, perf = self.scan()
        self.assertEqual(perf["reused"], 514)
        self.assertEqual(perf["entries"], 514)
        self.assertEqual(result["files"], 514)

    def test_corrupt(self):
        self.runtime.mkdir()
        (self.runtime / "inventory-v1.json").write_text("{}")
        with self.assertRaises(ValueError):
            self.scan()
        self.assertIsNone(scanning.active)

    def test_cancel(self):
        with op.exclusive():
            with self.assertRaises(KeyboardInterrupt):
                with scanning.session(cancel_file=self.dest, incremental=True):
                    self.dest.touch()
                    audit.measure(self.src)
        self.assertFalse((self.runtime / "inventory-v1.json").exists())

    def test_cli_exit_code(self):
        output = self.root / "cancelled.html"
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                space.__file__,
                "--config",
                self.config,
                "report",
                "--cancel-file",
                self.data,
                "--output",
                output,
            ],
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 130)
        self.assertEqual(json.loads(result.stderr)["status"], "cancelled")
        self.assertFalse(output.exists())

    def test_parallel(self):
        self.dest.mkdir()
        paths = {"Downloads": self.src, "Docker": self.dest}
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf), scanning.session(progress=True, workers=3):
            threaded = audit.inventory(paths)
        self.assertEqual(threaded, audit.inventory(paths))
        self.assertNotIn("private", buf.getvalue())
        self.assertEqual(json.loads(buf.getvalue().splitlines()[-1])["files"], 1)

    def test_cli_perf(self):
        with (
            patch.object(space, "locations", return_value={"Downloads": self.src}),
            patch("cleanup.preview", return_value={}),
            patch.object(space, "drives", return_value=[]),
        ):
            first = self.cli("scan", "--incremental", "--workers", 2)
            second = self.cli("scan", "--incremental")
            self.assertEqual(first["performance"]["reused"], 0)
            self.assertEqual(second["performance"]["reused"], 1)
            self.assertEqual(self.cli("scan", "--quick")["folders"], [])

    def test_cli_stop(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for args in [("--quick", "--deep"), ("--incremental", "--record"), ("--workers", 5)]:
                with self.assertRaises(SystemExit):
                    self.cli("scan", *args)
        with self.assertRaises(KeyboardInterrupt):
            self.cli("scan", "--cancel-file", self.data)

    def test_empty_inventory(self):
        paths = {
            "Codex": self.src,
            "Docker": self.src / "sub",
            "QQ-components": self.dest,
            "invalid": Path(self.src.anchor),
        }
        self.dest.mkdir()
        (self.src / "sub").mkdir()
        rows = audit.inventory(paths)
        self.assertEqual({r["review"] for r in rows}, {"keep", "app_specific_only", "unconfirmed"})
        self.assertEqual(audit.measure(self.data)["status"], "not_directory")
        self.assertEqual(audit.measure(Path("relative"))["status"], "remote_or_relative")


class Migration(Base):
    def setUp(self):
        super().setUp()
        self.engine = mg.Migration(self.src, self.dest)
        self.other = self.src / "second.tmp"
        self.other.write_bytes(b"also keep")

    def stop(self):
        plan = self.engine.run("move")
        copy = mg.copy_tree

        def fail(src, dst, files, existing, staging):
            if dst == self.dest:
                raise OSError("interrupted")
            return copy(src, dst, files, existing, staging)

        with patch.object(mg, "copy_tree", side_effect=fail), self.assertRaises(OSError):
            self.engine.run("move", plan["token"])

    def test_resume(self):
        self.stop()
        before = mg.file_id(self.engine.backup / self.data.name)
        plan = self.cli("resume", self.src, self.dest)
        self.assertEqual(plan["verified_existing_bytes"], 13)
        self.assertEqual(
            self.cli("resume", self.src, self.dest, "--apply", plan["token"])["status"], "completed"
        )
        self.assertEqual(mg.file_id(self.engine.backup / self.data.name), before)
        self.assertEqual(self.data.read_bytes(), b"keep")
        self.assertEqual(op.history()[0]["action"], "resume")
        self.engine.run("rollback", self.engine.run("rollback")["token"])

    def test_interrupted_stream(self):
        self.stop()
        orphan = self.engine.state / "unfinished-fake.part"
        orphan.write_bytes(b"preserve")
        plan = self.engine.run("resume")
        self.assertEqual(plan["retained_partial_files"], 1)
        self.engine.run("resume", plan["token"])
        self.assertEqual(orphan.read_bytes(), b"preserve")
        self.engine.run("rollback", self.engine.run("rollback")["token"])

    def test_changed_source(self):
        self.stop()
        self.data.write_bytes(b"new")
        with self.assertRaises(ValueError):
            self.engine.run("resume")

    def test_conflicting_destination(self):
        self.stop()
        (self.dest / "user").touch()
        with self.assertRaises(ValueError):
            self.engine.run("resume")

    def test_changed_backup(self):
        self.stop()
        (self.engine.backup / self.data.name).write_bytes(b"new")
        with self.assertRaises(ValueError):
            self.engine.run("resume")

    def test_ready_to_switch(self):
        plan = self.engine.run("move")
        with patch.object(mg, "swap", side_effect=OSError), self.assertRaises(OSError):
            self.engine.run("move", plan["token"])
        resume = self.engine.run("resume")
        self.assertEqual(resume["verified_existing_bytes"], 26)
        self.engine.run("resume", resume["token"])
        self.engine.run("rollback", self.engine.run("rollback")["token"])

    def test_reject_migration_excluded(self):
        self.config.write_text(json.dumps(dict(exclude=[str(self.src)])))
        with self.assertRaises(ValueError):
            self.cli("move", self.src, self.dest)


class Staging(Base):
    def setUp(self):
        super().setUp()
        self.start(patch.object(cleanup, "location", return_value=self.src))
        self.clock = time.time() + 50 * 86400
        self.start(patch.object(time, "time", side_effect=lambda: self.clock))
        (self.src / "second.tmp").write_bytes(b"more")

    def interrupt(self):
        plan = vault.quarantine("temp", self.cfg)
        copy = vault.copy_verified

        def fail(p, dst, expected):
            if dst.name == "00000001.bin":
                raise OSError("simulated")
            copy(p, dst, expected)

        with patch.object(vault, "copy_verified", side_effect=fail), self.assertRaises(OSError):
            vault.quarantine("temp", self.cfg, plan["token"])
        rows = self.cli("batches")
        self.assertEqual(rows["summary"]["interrupted"], 1)
        self.assertEqual(rows["summary"]["bytes"], 4)
        return rows["batches"][0]["batch"]

    def test_repair(self):
        b = self.interrupt()
        plan = self.cli("repair", b)
        self.assertEqual(plan["count"], 1)
        done = self.cli("repair", b, "--apply", plan["token"])
        self.assertEqual(done["removed"], 1)
        self.assertEqual(len(list(self.src.glob("*.tmp"))), 2)
        self.assertEqual(self.cli("batches")["summary"]["bytes"], 0)
        self.assertEqual(op.history()[0]["batch"], b)

    def test_full_verification(self):
        plan = self.cli("clean", "temp")
        done = self.cli("clean", "temp", "--apply", plan["token"])
        b = done["batch"]
        result = self.cli("verify", b)
        self.assertEqual(result["valid"], 2)
        self.assertEqual(result["absent"], 2)
        folder = Path(self.cfg["quarantine_dir"]) / b
        (folder / "00000000.bin").unlink()
        (folder / "00000001.bin").write_bytes(b"tampered")
        result = self.cli("verify", b)
        self.assertEqual(result["missing"], 1)
        self.assertEqual(result["damaged"], 1)

    def test_restore_no_space(self):
        plan = self.cli("clean", "temp")
        b = self.cli("clean", "temp", "--apply", plan["token"])["batch"]
        token = self.cli("restore", b)["token"]
        with patch.object(vault.shutil, "disk_usage") as usage:
            usage.return_value.free = 0
            with self.assertRaisesRegex(ValueError, "restore space"):
                self.cli("restore", b, "--apply", token)
        self.assertFalse(self.data.exists())
        self.assertEqual(self.cli("verify", b)["valid"], 2)

    def test_interrupted_removal(self):
        plan = self.cli("clean", "temp")
        with patch.object(mg, "remove_verified", side_effect=OSError):
            result = self.cli("clean", "temp", "--apply", plan["token"])
        self.assertEqual(result["status"], "partial")
        self.assertEqual(self.cli("batches")["batches"][0]["status"], "partial")
        self.assertEqual(self.cli("verify", result["batch"])["matching"], 2)

    def test_damaged(self):
        b = self.interrupt()
        (Path(self.cfg["quarantine_dir"]) / b / "00000000.bin").write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            vault.repair(b, self.cfg)

    def test_changed_original(self):
        b = self.interrupt()
        plan = vault.repair(b, self.cfg)
        self.data.unlink()
        with self.assertRaises(ValueError):
            vault.repair(b, self.cfg, plan["token"])

    def test_reject_purge(self):
        b = self.interrupt()
        with self.assertRaises(ValueError):
            vault.manage("purge", b, self.cfg)

    def test_warning(self):
        self.data.write_bytes(b"x" * 1024**2)
        self.cfg["quarantine_warn_mib"] = 1
        plan = vault.quarantine("temp", self.cfg)
        vault.quarantine("temp", self.cfg, plan["token"])
        self.clock += 31 * 86400
        summary = vault.batches(self.cfg)["summary"]
        self.assertTrue(summary["over_limit"])
        self.assertEqual(summary["review"], 1)

    def test_invalid_batch(self):
        b = self.interrupt()
        (Path(self.cfg["quarantine_dir"]) / b / "batch.json").write_text("invalid")
        self.assertEqual(vault.batches(self.cfg)["summary"]["unknown"], 1)

    def test_permanent(self):
        plan = self.cli("clean", "temp", "--permanent")
        done = self.cli("clean", "temp", "--permanent", "--apply", plan["token"])
        self.assertEqual(done["removed"], 2)
        self.assertEqual(op.history()[0]["action"], "permanent")


class Discovery(Base):
    def locations_fixture(self):
        local = self.root / "AppData/Local"
        roaming = self.root / "AppData/Roaming"
        config = roaming / "Tencent/xwechat/config"
        config.mkdir(parents=True)
        (config / "path.ini").write_text(str(self.src), encoding="utf8")
        (config / "oversize.ini").write_bytes(b"a" * 2050)
        qq = self.root / "Documents/Tencent/QQ"
        qq.mkdir(parents=True)
        (qq / "UserDataInfo.ini").write_text("UserDataSavePath=" + str(self.src), encoding="utf8")
        (local / "Google/Chrome/User Data/Profile 1").mkdir(parents=True)
        self.start(
            patch.dict(
                os.environ,
                {
                    "LOCALAPPDATA": str(local),
                    "APPDATA": str(roaming),
                    "PUBLIC": str(self.root),
                    "TORCH_HOME": str(self.root / "Torch"),
                    "GRADLE_USER_HOME": str(self.root / "Gradle"),
                    "NUGET_PACKAGES": str(self.root / "packages"),
                    "HF_HUB_CACHE": str(self.root / "hub"),
                },
            )
        )
        self.start(patch.object(Path, "home", return_value=self.root))
        self.start(patch.object(space.winreg, "OpenKey", side_effect=OSError))
        return local, roaming

    def test_settings(self):
        self.locations_fixture()
        found = space.locations()
        self.assertEqual(
            found["Weixin-config-0"] if "Weixin-config-0" in found else found["Weixin-config-1"],
            self.src / "xwechat_files",
        )
        self.assertEqual(found["QQ-config"], self.src)
        self.assertEqual(found["NuGet"], self.root / "packages")
        self.assertNotIn("QQ-config", space.locations([self.root]))
        self.assertEqual(specialists.ai_locations()["PyTorch"][0][0], self.root / "Torch")
        self.assertIn("Codex", specialists.ai_locations())

    def test_registry(self):
        self.locations_fixture()
        import winreg
        from unittest.mock import MagicMock

        key = MagicMock()
        with (
            patch.object(winreg, "OpenKey", return_value=key),
            patch.object(winreg, "QueryValueEx", return_value=(str(self.src), 0)),
            patch.object(winreg, "QueryInfoKey", return_value=(1, 0, 0)),
            patch.object(winreg, "EnumKey", return_value="example"),
        ):
            found = space.locations()
            self.assertEqual(found["WSL-0"], self.src)
            self.assertEqual(found["Downloads-registry"], self.src)

    def test_fixed(self):
        self.assertIn("C:\\", dict(space.drives()))

    def test_process(self):
        with patch.object(subprocess, "check_output", return_value=b'"Code.exe","42"\n') as mocked:
            processes = {}
            self.assertTrue(cleanup.running("code.exe", processes))
            self.assertFalse(cleanup.running("node.exe", processes))
            mocked.assert_called_once()
        with patch.object(subprocess, "check_output", return_value=b""):
            with self.assertRaises(OSError):
                cleanup.running("Code.exe")

    def test_location(self):
        import ctypes

        local, roaming = self.locations_fixture()
        temp = local / "Temp"
        temp.mkdir(parents=True)

        def fake(_, key, __, ___, buf):
            buf.value = str(roaming if key == 26 else local)
            return 0

        with patch.object(ctypes.windll.shell32, "SHGetFolderPathW", side_effect=fake):
            with patch.dict(os.environ, {"TEMP": str(temp)}):
                self.assertEqual(cleanup.location("temp"), temp)
            self.assertIsNone(cleanup.location("temp"))
            self.assertEqual(cleanup.location("vscode-logs", recovery=True), roaming / "Code/logs")
            self.assertIsNone(cleanup.location("vscode-logs"))

    def test_marker_rules(self):
        for artifact, marker in (
            ("target", "pom.xml"),
            ("build", "cmakelists.txt"),
            ("dist", "package.json"),
            ("__pycache__", "a.py"),
            (".gradle", "settings.gradle"),
        ):
            self.assertTrue(specialists.recognized(artifact, self.src, {marker}))
            self.assertFalse(specialists.recognized(artifact, self.src, set()))
        (self.src / "CACHEDIR.TAG").touch()
        self.assertTrue(specialists.recognized(".ruff_cache", self.src, set()))

    def test_config_and_cli(self):
        self.assertEqual(self.cli("config", "show")["settings"], self.cfg)
        with (
            patch.object(space, "locations", return_value={"Downloads": self.src}),
            patch.object(cleanup, "preview", return_value={}),
            patch.object(
                specialists,
                "ai_locations",
                return_value={"demo": [(self.src, "缓存"), (self.dest, "模型")]},
            ),
        ):
            data = self.cli("scan", "--projects", self.src, "--ai", "--duplicates", self.src)
            self.assertEqual(data["ai"]["missing"], 1)
            self.assertEqual(data["ai"]["rows"][0]["bytes"], 4)
            self.assertEqual(data["duplicates"]["group_count"], 0)
            self.assertEqual(data["projects"]["projects"], 0)
            self.assertEqual(data["folders"][0]["app"], "下载")
            with patch.object(monitoring, "run", return_value={"status": "recorded"}):
                self.assertEqual(self.cli("monitor", "run")["status"], "recorded")

    def test_excluded(self):
        with patch.object(cleanup, "location", return_value=self.src):
            self.cfg["exclude"] = [self.src]
            self.assertEqual(cleanup.preview("temp", cfg=self.cfg)["reason"], "protected")
            with patch.object(cleanup, "running", side_effect=OSError):
                self.assertEqual(
                    cleanup.preview("vscode-logs")["reason"], "cannot_check_application"
                )
