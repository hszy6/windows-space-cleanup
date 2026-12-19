"""Storage rules exercised on two disposable NTFS trees and an isolated user registry key."""

import contextlib
import ctypes
import io
import json
import os
import sys
import tempfile
import unittest
import uuid
import winreg
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
APP = Path(os.getenv("WSC_APP", ROOT))
sys.path.insert(0, str(APP / "desktop"))
import engine  # noqa: E402
import locations as loc  # noqa: E402
import organize as rules  # noqa: E402


class StorageRules(unittest.TestCase):
    def fixture(self, context):
        value = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        return value

    def setUp(self):
        self.logs = self.fixture(contextlib.redirect_stderr(io.StringIO()))
        self.home = Path(self.fixture(tempfile.TemporaryDirectory()))
        self.target = Path(
            self.fixture(tempfile.TemporaryDirectory(dir=os.environ["WSC_TEST_TARGET"]))
        )
        self.assertNotEqual(self.home.drive, self.target.drive)
        self.local = self.home / "AppData/Local"
        self.roaming = self.home / "AppData/Roaming"
        self.download = self.home / "Downloads"
        self.current = self.download
        for folder in (self.download, self.local, self.roaming):
            folder.mkdir(parents=True)
        self.fixture(patch.object(Path, "home", return_value=self.home))
        self.docs = self.home / "Documents"
        self.fixture(patch.object(rules.personal, "documents", return_value=self.docs))
        self.fixture(patch.object(rules.virtual, "registrations", return_value=[]))
        self.media = {key: self.home / name for key, (name, _) in loc.MEDIA.items()}
        self.fixture(patch.object(loc, "known_folder", side_effect=self.media.__getitem__))

        def redirect(guid, path):
            key = next(k for k, (_, uid) in loc.MEDIA.items() if uid == guid)
            self.media[key] = path

        self.fixture(patch.object(loc, "set_known_folder", side_effect=redirect))
        self.fixture(
            patch.dict(os.environ, LOCALAPPDATA=str(self.local), APPDATA=str(self.roaming))
        )
        for _, env, *_ in loc.TOOLS.values():
            os.environ.pop(env, None)
        os.environ.pop("HF_HOME", None)
        os.environ.pop("CODEX_HOME", None)
        os.environ["PUBLIC"] = str(self.home / "Public")
        self.key = "Software\\SpaceTests-" + uuid.uuid4().hex
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.key):
            pass
        self.addCleanup(winreg.DeleteKey, winreg.HKEY_CURRENT_USER, self.key)
        self.fixture(patch.object(loc, "ENV_KEY", self.key))
        real_registry = loc.reg_value
        self.fixture(
            patch.object(
                loc,
                "reg_value",
                side_effect=lambda hive, sub, name: (
                    real_registry(hive, sub, name) if sub == self.key else None
                ),
            )
        )
        self.fixture(patch.object(loc, "broadcast", return_value=True))
        self.fixture(patch.object(loc.staging, "downloads", side_effect=lambda: self.current))
        self.fixture(
            patch.object(loc, "set_downloads", side_effect=lambda p: setattr(self, "current", p))
        )
        self.busy = self.fixture(patch.object(loc.cleanup, "running", return_value=False))
        self.rules = {k: str(self.target / v) for k, v in rules.ROOTS.items()}
        self.q = dict(
            op="preview", verb="apply-rules", keys=[], folders=["projects"], rules=self.rules
        )
        self.pip = self.local / "pip/Cache"
        self.profile = self.local / "Google/Chrome/User Data/Default/Preferences"
        self.xml = self.roaming / "JetBrains/PyCharm2026.1/options/recentProjects.xml"

    def make(self, path, data="example"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf8")
        return path

    def run_change(self, *keys):
        args = dict(self.q, keys=list(keys))
        preview = engine.handle(args)
        self.assertNotIn("before", str(preview))
        return engine.handle(args, token=preview["token"])

    def undo(self):
        args = dict(op="preview", verb="undo-rules", batch=rules.history()["stack"][-1]["batch"])
        preview = engine.handle(args)
        return engine.handle(args, token=preview["token"])

    def survey(self):
        return {i["key"]: i for i in engine.handle(dict(op="rules", rules=self.rules))["rows"]}

    def original(self, batch, key="pip", restore=False, apply=True):
        q = dict(
            op="preview",
            verb="restore-originals" if restore else "release-originals",
            batch=batch,
            key=key,
        )
        plan = engine.handle(q)
        return engine.handle(q, token=plan["token"]) if apply else plan

    def test_offload_cache_restore_ads_and_undo(self):
        f = self.make(self.pip / "nested/data", "verified")
        ads = Path(str(f) + ":meta")
        self.make(ads, "metadata")
        untouched = self.make(self.local / "sibling" / "other")
        batch = self.run_change("pip")["batch"]
        self.assertEqual(engine.handle(dict(op="rules"))["originals"][0]["state"], "retained")
        plan = self.original(batch, apply=False)
        self.assertTrue(f.exists())
        self.assertFalse(Path(plan["backup"]).exists())
        result = self.original(batch)
        self.assertEqual(result["delta"], result["free_after"] - result["free_before"])
        self.assertFalse(f.exists())
        self.assertTrue(untouched.exists())
        self.assertEqual((Path(result["backup"]) / "nested/data").read_text(), "verified")
        self.assertTrue((Path(result["destination"]) / "nested/data").exists())
        with self.assertRaisesRegex(ValueError, "Restore offloaded"):
            self.undo()
        self.original(batch, restore=True)
        self.assertEqual(f.read_text(), "verified")
        self.assertEqual(ads.read_text(), "metadata")
        self.undo()
        self.assertTrue(untouched.exists())

    def test_offload_conflict_and_corrupt_backup(self):
        f = self.make(self.pip / "item")
        batch = self.run_change("pip")["batch"]
        result = self.original(batch)
        self.make(f, "new")
        with self.assertRaises(ValueError):
            self.original(batch, restore=True)
        self.assertEqual(f.read_text(), "new")
        f.rename(f.parent.parent / "outside")
        self.make(Path(result["backup"]) / "item", "corrupt")
        with self.assertRaises(ValueError):
            self.original(batch, restore=True)
        self.assertFalse(f.exists())

    def test_offload_interrupted_keeps_recovery(self):
        files = [self.make(self.pip / name) for name in ("first", "second")]
        batch = self.run_change("pip")["batch"]
        real = rules.mg.remove_verified

        def fail(p, *args):
            if not all(path.exists() for path in files):
                raise OSError("interrupted")
            real(p, *args)

        with patch.object(rules.mg, "remove_verified", side_effect=fail):
            with self.assertRaises(OSError):
                self.original(batch)
        self.assertEqual(sum(f.exists() for f in files), 1)
        self.assertEqual(engine.handle(dict(op="rules"))["originals"][0]["state"], "releasing")
        self.original(batch, restore=True)
        self.assertTrue(all(f.exists() for f in files))

    def test_offload_linked_folder_restores_before_undo(self):
        f = self.make(self.docs / "Codex/note.txt")
        batch = self.run_change("codex-work")["batch"]
        original = self.docs / "Codex.wsc-original/note.txt"
        self.original(batch, "codex-work")
        self.assertTrue(f.exists())
        self.assertFalse(original.exists())
        self.original(batch, "codex-work", restore=True)
        self.assertTrue(original.exists())
        self.undo()
        self.assertEqual(f.read_text(), "example")

    def test_offload_refuses_swapped_file_and_arbitrary_scope(self):
        f = self.make(self.pip / "item")
        batch = self.run_change("pip")["batch"]
        q = dict(op="preview", verb="release-originals", batch=batch, key="pip")
        preview = engine.handle(q)
        for bad in [
            dict(key="*"),
            dict(batch="other"),
            dict(source=str(self.home)),
            dict(key=["pip"]),
            dict(path="/"),
        ]:
            with self.assertRaises(ValueError):
                engine.handle(dict(q, **bad), token=preview["token"])
        old = f.stat()
        f.rename(self.home / "other")
        self.make(f)
        os.utime(f, ns=(old.st_atime_ns, old.st_mtime_ns))
        with self.assertRaises(ValueError):
            engine.handle(q, token=preview["token"])
        self.assertTrue(f.exists())

    def test_offload_blocks_protected_changed_busy_and_full(self):
        f = self.make(self.pip / "item")
        batch = self.run_change("pip")["batch"]
        self.busy.return_value = True
        with self.assertRaises(ValueError):
            self.original(batch)
        self.busy.return_value = False
        with patch.object(rules.shutil, "disk_usage", return_value=shutil_usage(0)):
            with self.assertRaises(ValueError):
                self.original(batch)
        with patch.object(
            engine.preferences,
            "load",
            return_value=dict(engine.preferences.defaults(), exclude=[str(f)]),
        ):
            with self.assertRaises(ValueError):
                self.original(batch)
        self.make(self.target / "Cache/pip/item", "different")
        with self.assertRaises(ValueError):
            self.original(batch)
        self.assertTrue(f.exists())

    def test_offload_block_substituted_junction_and_hardlink(self):
        import _winapi

        f = self.make(self.pip / "original")
        batch = self.run_change("pip")["batch"]
        q = dict(op="preview", verb="release-originals", batch=batch, key="pip")
        plan = engine.handle(q)
        outside = self.home / "unrelated"
        untouched = self.make(outside / "original", "do not touch")
        parked = self.pip.with_name("parked")
        self.pip.rename(parked)
        _winapi.CreateJunction(str(outside), str(self.pip))
        try:
            with self.assertRaises((ValueError, OSError)):
                engine.handle(q, token=plan["token"])
        finally:
            self.pip.rmdir()
            parked.rename(self.pip)
        self.assertEqual(untouched.read_text(), "do not touch")
        os.link(f, self.home / "alias")
        with self.assertRaises(ValueError):
            engine.handle(q, token=plan["token"])
        self.assertTrue(f.exists())
        self.assertFalse(Path(plan["backup"]).exists())

    def test_offload_backup_copy_failure_never_removes_original(self):
        f = self.make(self.pip / "original")
        batch = self.run_change("pip")["batch"]
        with patch.object(rules.mg, "copy_tree", side_effect=OSError("copy interrupted")):
            with self.assertRaises(OSError):
                self.original(batch)
        self.assertEqual(f.read_text(), "example")
        self.assertEqual(engine.handle(dict(op="rules"))["originals"][0]["state"], "retained")

    def test_replaced_live_root_and_legacy_record_never_offer_release(self):
        f = self.make(self.pip / "original")
        batch = self.run_change("pip")["batch"]
        live = self.target / "Cache/pip"
        parked = self.target / "previous"
        live.rename(parked)
        live.mkdir()
        self.assertNotIn("completed", self.survey()["pip"])
        with self.assertRaises(ValueError):
            self.original(batch)
        db = rules.history()
        del db["stack"][-1]["items"][0]["source_scope"]
        rules.operations.save(rules.history_file(), db)
        self.assertEqual(engine.handle(dict(op="rules"))["originals"], [])
        with self.assertRaises(ValueError):
            self.original(batch)
        self.assertTrue(f.exists())

    def test_offload_restore_does_not_touch_unselected_empty_files(self):
        self.make(self.pip / "original")
        empty = self.make(self.pip / "empty", "")
        batch = self.run_change("pip")["batch"]
        self.original(batch)
        self.assertTrue(empty.exists())
        empty.rename(self.home / "elsewhere")
        with self.assertRaisesRegex(ValueError, "Not part of this release"):
            self.original(batch, restore=True)
        self.assertFalse(empty.exists())

    def test_offload_skill_and_desktop_status(self):
        import storage_plan

        self.make(self.media["pictures"] / "photo.jpg")

        def check():
            return storage_plan.run(storage_plan.parser().parse_args(["check"]))

        def location():
            return next(r for r in check()["locations"] if r["app"] == "pictures")

        self.assertEqual(location()["targetState"], "missing")
        batch = self.run_change("pictures")["batch"]
        self.assertEqual(location()["completed"], "migration")
        self.assertEqual(check()["originals"], engine.handle(dict(op="rules"))["originals"])
        args = ["release-originals", batch, "pictures"]
        preview = storage_plan.run(storage_plan.parser().parse_args(args))
        self.assertEqual(preview["status"], "preview")
        result = storage_plan.run(
            storage_plan.parser().parse_args(args + ["--apply", preview["token"]])
        )
        self.assertEqual(result["status"], "released")
        self.original(batch, "pictures", restore=True)
        self.undo()

    def test_no_scope_widening_on_untrusted_paths(self):
        self.make(self.pip / "candidate")
        for path in (
            "/",
            self.target.anchor,
            ".",
            str(self.target) + "/./extra",
            str(self.target) + "/one/../two",
            str(self.target) + "/x*",
        ):
            with self.assertRaises(ValueError):
                engine.handle(dict(self.q, rules=dict(self.rules, cache=path), keys=["pip"]))
        for changes in [
            dict(keys="pip"),
            dict(keys=["pip", "pip"]),
            dict(files=""),
            dict(keys=["pip"], remember=True),
            dict(unknown="*"),
        ]:
            with self.assertRaises(ValueError):
                engine.handle(dict(self.q, **changes))
        for name in ("..\\escape", "x\\..\\outside", str(self.home / "protected"), "\\", "", "x:*"):
            with self.assertRaises(ValueError):
                rules.mg.copy_tree(self.pip, self.target / "bad", {name: None})
        self.assertFalse((self.target / "bad").exists())
        self.assertFalse((self.home / "protected").exists())

    def test_portable_inside_live_workspace_is_read_only_match(self):
        self.make(self.docs / "Codex/note")
        self.run_change("codex-work")
        dest = Path(self.rules["workspace"])
        with (
            patch.object(rules, "__file__", str(dest / "portable/desktop/organize.py")),
            patch.object(rules.personal, "__file__", str(dest / "portable/desktop/personal.py")),
        ):
            self.assertEqual(self.survey()["codex-work"]["status"], "matched")
            with self.assertRaises(ValueError):
                self.undo()

    def test_real_copy_registry_profiles_projects_and_undo(self):
        for folder in self.media.values():
            folder.mkdir()
        file = self.make(self.pip / "nested/map", "应用缓存")
        self.make(Path(str(file) + ":extra"), "meta")
        self.make(self.home / ".ollama/models/test.model", "model")
        self.make(
            self.profile,
            json.dumps({"download": {"prompt_for_download": True}, "untouched": {"test": 1}}),
        )
        self.make(
            self.xml,
            '<application><option name="defaultProjectDirectory" value="$USER_HOME$/code" /></application>',
        )
        rows = self.survey()
        ide = next(k for k in rows if k.startswith("ide-"))
        self.assertFalse(rules.history_file().exists())
        self.assertTrue(all(r["status"] == "ready" for r in rows.values()))
        result = self.run_change("downloads", "chrome-Default", "pip", "ollama", ide)
        self.assertEqual(result["count"], 5)
        self.assertEqual(
            {json.loads(line)["stage"] for line in self.logs.getvalue().splitlines()},
            {"checking", "copying", "switching"},
        )
        self.assertEqual(result["status"], "applied")
        self.assertEqual(self.current, self.target / "Downloads")
        self.assertEqual(
            loc.reg_value(winreg.HKEY_CURRENT_USER, self.key, "PIP_CACHE_DIR")[0],
            str(self.target / "Cache/pip"),
        )
        self.assertTrue((self.target / "Projects").is_dir())
        self.assertEqual(
            (self.target / "AI/Models/Ollama/test.model").read_text(encoding="utf8"), "model"
        )
        self.assertEqual((self.target / "Cache/pip/nested/map").read_bytes(), file.read_bytes())
        self.assertEqual(
            (self.target / "Cache/pip/nested/map:extra").read_text(encoding="utf8"), "meta"
        )
        self.assertIn("Projects", self.xml.read_text(encoding="utf8"))
        self.assertTrue(
            all(r["status"] == "matched" for r in self.survey().values() if not r["optional"])
        )
        profile = json.loads(self.profile.read_text(encoding="utf8"))
        profile["after"] = 42
        self.make(self.profile, json.dumps(profile))
        self.make(self.target / "Downloads/new.txt", "new")
        self.assertEqual(self.undo()["status"], "restored")
        self.assertEqual(self.current, self.download)
        self.assertIsNone(loc.reg_value(winreg.HKEY_CURRENT_USER, self.key, "PIP_CACHE_DIR"))
        self.assertEqual(
            json.loads(self.profile.read_text(encoding="utf8")),
            dict(after=42, download={"prompt_for_download": True}, untouched={"test": 1}),
        )
        self.assertEqual((self.target / "Downloads/new.txt").read_text(encoding="utf8"), "new")
        self.assertIn("$USER_HOME$", self.xml.read_text(encoding="utf8"))
        self.assertFalse(rules.history()["stack"])

    def test_personal_downloads_require_selection(self):
        self.make(self.download / "one.zip", "x" * (2**20 + 1))
        self.make(self.download / "two.exe", "a" * (2**20))
        self.make(self.download / "work.docx", "b" * (2**20))
        found = engine.handle(dict(op="rules-downloads"))
        self.assertEqual(len(found["rows"]), 2)
        self.q["files"] = [found["rows"][0]["id"]]
        self.run_change("downloads")
        self.assertEqual(
            (self.current / "one.zip").read_bytes(), (self.download / "one.zip").read_bytes()
        )
        self.assertFalse((self.current / "two.exe").exists())
        self.assertFalse((self.current / "work.docx").exists())
        self.undo()
        with self.assertRaises(ValueError):
            self.run_change("downloads")

    def test_no_personal_file_moved_by_default(self):
        self.make(self.download / "one.zip", "user")
        self.run_change("downloads")
        self.assertFalse((self.current / "one.zip").exists())
        self.assertTrue((self.download / "one.zip").exists())

    def test_source_changed_after_preview(self):
        f = self.make(self.pip / "item")
        q = dict(self.q, keys=["pip"])
        token = engine.handle(q)["token"]
        self.assertFalse((self.target / "Projects").exists())
        self.make(f, "changed")
        with self.assertRaisesRegex(ValueError, "Preview changed"):
            engine.handle(q, token=token)
        self.assertEqual(list(self.target.iterdir()), [])
        self.assertIsNone(loc.reg_value(winreg.HKEY_CURRENT_USER, self.key, "PIP_CACHE_DIR"))

    def test_restore_on_late_failure(self):
        self.make(self.pip / "file")
        self.make(self.profile, "{}")
        with patch.object(loc, "replace_config", side_effect=OSError()):
            with self.assertRaisesRegex(ValueError, "Original settings restored"):
                self.run_change("downloads", "pip", "chrome-Default")
        self.assertEqual(self.current, self.download)
        self.assertIsNone(loc.reg_value(winreg.HKEY_CURRENT_USER, self.key, "PIP_CACHE_DIR"))
        self.assertEqual((self.target / "Cache/pip/file").read_text(encoding="utf8"), "example")
        self.assertFalse(rules.history()["stack"])

    def test_interruption_and_undo(self):
        self.make(self.pip / "file")
        with patch.object(loc, "persist_env", side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):
                self.run_change("downloads", "pip")
        self.assertEqual(rules.history()["stack"][-1]["status"], "switching")
        self.assertTrue(rules.startup(engine.preferences.defaults())["interrupted"])
        with self.assertRaisesRegex(ValueError, "Recover previous"):
            self.run_change()
        self.undo()
        self.assertEqual(self.current, self.download)

    def test_prevent_blind_rollback(self):
        self.make(self.pip / "cache")
        self.run_change("pip")
        loc.persist_env("PIP_CACHE_DIR", [str(self.target / "changed"), winreg.REG_SZ])
        self.assertTrue(self.survey()["pip"]["drift"])
        self.assertEqual(rules.startup(engine.preferences.defaults())["changed"], 1)
        with self.assertRaisesRegex(ValueError, "externally"):
            self.undo()
        self.assertEqual(
            loc.reg_value(winreg.HKEY_CURRENT_USER, self.key, "PIP_CACHE_DIR")[0],
            str(self.target / "changed"),
        )

    def test_busy_conflict_policy_link_and_unknown(self):
        self.make(self.profile, "{}")
        self.make(self.pip / "test")
        self.busy.return_value = True
        self.assertEqual(self.survey()["chrome-Default"]["status"], "busy")
        self.busy.return_value = False
        self.make(self.target / "Cache/pip/already")
        self.assertEqual(self.survey()["pip"]["status"], "conflict")
        with patch.object(loc, "reg_value", return_value=["managed", 1]):
            self.assertEqual(self.survey()["chrome-Default"]["status"], "managed")
        with self.assertRaises(ValueError):
            self.run_change("arbitrary_setting")
        with self.assertRaises(ValueError):
            self.run_change("downloads", "downloads")
        self.make(self.profile, '{"download":{},"download":{}}')
        self.assertEqual(self.survey()["chrome-Default"]["status"], "review")
        link = self.target / "redirect"
        loc.mg._winapi.CreateJunction(str(self.download), str(link))
        try:
            with self.assertRaises(ValueError):
                engine.handle(dict(self.q, rules=dict(self.rules, projects=str(link / "target"))))
        finally:
            loc.mg.check_link(link, self.download)
            link.rmdir()

    def test_reserved_space_and_copy_error(self):
        self.make(self.pip / "data")
        with patch.object(rules.shutil, "disk_usage", return_value=shutil_usage(1)):
            with self.assertRaisesRegex(ValueError, "Insufficient"):
                self.run_change("pip")
        with patch.object(rules.mg, "copy_tree", side_effect=OSError()):
            with self.assertRaisesRegex(ValueError, "Original settings restored"):
                self.run_change("pip")
        self.assertTrue((self.pip / "data").is_file())
        self.assertIsNone(loc.reg_value(winreg.HKEY_CURRENT_USER, self.key, "PIP_CACHE_DIR"))

    def test_protected_roots_and_portability(self):
        with self.assertRaises(ValueError):
            engine.handle(dict(self.q, rules=dict(self.rules, cache=self.rules["projects"])))
        with self.assertRaises(ValueError):
            engine.handle(dict(self.q, rules=dict(self.rules, cache=str(self.download))))
        with self.assertRaises(ValueError):
            engine.handle(dict(self.q, rules=dict(self.rules, cache=r"\\server\share\cache")))
        path = self.target / "export.json"
        engine.handle(dict(op="rules-export", rules=self.rules), output=path)
        with self.assertRaises(FileExistsError):
            engine.handle(dict(op="rules-export", rules=self.rules), output=path)
        self.assertEqual(engine.handle(dict(op="rules-import"), output=path)["rules"], self.rules)
        self.assertFalse(rules.history_file().exists())
        self.run_change()
        self.assertEqual(engine.handle(dict(op="rules"))["rules"], self.rules)
        self.undo()
        self.assertTrue((self.target / "Projects").is_dir())

    def test_copy_invalidated_or_in_use(self):
        f = self.make(self.pip / "data")
        with patch.object(loc.staging, "unlocked", return_value=False):
            with self.assertRaises(ValueError):
                self.run_change("pip")
        os.link(f, self.pip / "duplicate")
        with self.assertRaises(ValueError):
            self.run_change("pip")

    def test_real_browser_field_and_backup_without_secrets(self):
        edge = self.local / "Microsoft/Edge/User Data/Profile 1/Preferences"
        self.make(
            edge,
            json.dumps(
                {
                    "privateData": "privateFixture",
                    "download": {"default_directory": str(self.home / "Custom")},
                }
            ),
        )
        self.run_change("edge-Profile 1")
        self.assertNotIn("privateFixture", rules.history_file().read_text(encoding="utf8"))
        self.assertEqual(
            json.loads(edge.read_text(encoding="utf8"))["download"]["default_directory"],
            self.rules["downloads"],
        )
        self.undo()
        self.assertEqual(
            json.loads(edge.read_text(encoding="utf8"))["download"]["default_directory"],
            str(self.home / "Custom"),
        )

    def test_gradle_custom_settings_are_skipped(self):
        self.make(self.home / ".gradle/caches/data")
        self.assertEqual(self.survey()["gradle"]["status"], "ready")
        self.make(self.home / ".gradle/gradle.properties", "dummy")
        self.assertEqual(self.survey()["gradle"]["status"], "mixed")
        with self.assertRaises(ValueError):
            self.run_change("gradle")

    def test_all_remaining_cache_and_model_roots(self):
        keys = ["hf", "go", "nuget", "npm", "uv", "gradle"]
        for key in keys:
            base = loc.TOOLS[key][2]
            src = self.home / base[2:] if base.startswith("~/") else self.local / base
            self.make(src / "caches/sample")
        self.run_change(*keys)
        self.assertEqual(rules.startup(engine.preferences.defaults())["changed"], 0)
        for key in keys:
            destination = Path(self.survey()[key]["source"])
            self.assertEqual((destination / "caches/sample").read_bytes(), b"example")
        self.undo()
        for key in keys:
            self.assertIsNone(loc.reg_value(winreg.HKEY_CURRENT_USER, self.key, loc.TOOLS[key][1]))

    def test_do_not_undo_onto_corrupted_original(self):
        path = self.make(self.pip / "data")
        self.run_change("pip")
        self.make(path, "changed")
        with self.assertRaisesRegex(ValueError, "Original data changed"):
            self.undo()
        self.assertEqual(self.survey()["pip"]["status"], "matched")

    def test_reject_changed_profile_after_preview(self):
        self.make(self.profile, "{}")
        q = dict(self.q, keys=["chrome-Default"])
        token = engine.handle(q)["token"]
        self.make(self.profile, '{"other":1}')
        with self.assertRaisesRegex(ValueError, "Preview changed"):
            engine.handle(q, token=token)
        self.assertEqual(json.loads(self.profile.read_bytes()), dict(other=1))

    def test_expired_preview(self):
        with self.assertRaisesRegex(ValueError, "expired"):
            engine.handle(self.q, token="1.invalid")

    def test_media_copy_and_reversible_redirect(self):
        before = self.media.copy()
        for key, path in before.items():
            self.make(path / "2026/1.jpg", key)
        rows = self.survey()
        self.assertTrue(all(rows[k]["optional"] for k in before))
        self.run_change(*before, "downloads")
        complete = self.survey()
        self.assertEqual(complete["downloads"]["completed"], "setting")
        for key, original in before.items():
            self.assertEqual(complete[key]["completed"], "migration")
            self.assertEqual(complete[key]["targetState"], "present")
            self.assertEqual(self.media[key], Path(self.rules[key]))
            self.assertEqual((self.media[key] / "2026/1.jpg").read_text(), key)
            self.assertEqual((original / "2026/1.jpg").read_text(), key)
        self.make(self.media["music"] / "new.mp3")
        self.undo()
        self.assertEqual(self.media, before)
        self.assertTrue((self.target / "Music/new.mp3").is_file())
        after = self.survey()
        for key in before:
            self.assertNotIn("completed", after[key])
            self.assertEqual(after[key]["targetState"], "present")
            self.assertEqual(after[key]["status"], "conflict")

    def test_saved_rules_do_not_create_or_move_media(self):
        for p in self.media.values():
            p.mkdir()
        self.q.update(folders=[], remember=True)
        self.run_change()
        report = engine.handle(dict(op="rules"))
        self.assertEqual(report["last"]["folderCount"], 0)
        self.assertEqual(report["last"]["count"], 0)
        for row in report["rows"]:
            if row["key"] in self.media:
                self.assertEqual(row["targetState"], "missing")
                self.assertEqual(row["source"], str(self.media[row["key"]]))
                self.assertNotIn("completed", row)
        self.assertFalse(list(self.target.iterdir()))

    def test_existing_media_target_is_not_migration_proof(self):
        for key in ("pictures", "music"):
            self.media[key].mkdir()
        self.q.update(folders=["pictures"])
        self.run_change()
        report = engine.handle(dict(op="rules"))
        self.assertEqual(report["last"]["folderCount"], 1)
        rows = self.survey()
        self.assertEqual(rows["pictures"]["targetState"], "present")
        self.assertEqual(rows["pictures"]["status"], "conflict")
        self.assertNotIn("completed", rows["pictures"])
        self.media["pictures"] = Path(self.rules["pictures"])
        self.run_change("music")
        rows = self.survey()
        self.assertEqual(rows["pictures"]["status"], "matched")
        self.assertNotIn("completed", rows["pictures"])
        self.assertEqual(rows["music"]["completed"], "migration")

    def test_recheck_hides_completion_when_media_target_disappears(self):
        old = self.media["videos"]
        self.make(old / "sample.mp4")
        self.run_change("videos")
        self.run_change("downloads")
        self.assertEqual(self.survey()["videos"]["completed"], "migration")
        path = self.media["videos"]
        path.rename(self.target / "Other")
        row = self.survey()["videos"]
        self.assertEqual(row["targetState"], "missing")
        self.assertNotIn("completed", row)
        self.media["videos"] = old
        row = self.survey()["videos"]
        self.assertEqual(row["status"], "ready")
        self.assertNotIn("completed", row)

    def test_status_checks_exact_cache_leaf_not_parent(self):
        self.make(self.pip / "cache")
        (self.target / "Cache").mkdir()
        self.assertEqual(self.survey()["pip"]["targetState"], "missing")
        self.run_change("pip")
        self.assertEqual(self.survey()["pip"]["completed"], "migration")
        row = {"destination": str(self.target / "Cache/pip"), "mode": "copy", "key": "pip"}
        with patch.object(rules, "plain_path", side_effect=PermissionError()):
            rules.describe_folders({"last": None, "rows": [row]}, engine.preferences.defaults(), {})
        self.assertEqual(row["targetState"], "unknown")
        self.assertNotIn("completed", row)

    def test_interrupted_move_never_claims_completion(self):
        self.make(self.media["pictures"] / "test.jpg")
        self.run_change("pictures")
        db = rules.history()
        db["stack"][-1]["status"] = "switching"
        rules.operations.save(rules.history_file(), db)
        self.assertNotIn("completed", self.survey()["pictures"])
        self.undo()
        self.assertNotIn("completed", self.survey()["pictures"])

    def test_media_custom_folder_and_conflict(self):
        self.media["pictures"] = self.home / "OneDrive/Pictures"
        self.media["pictures"].mkdir(parents=True)
        self.media["music"].mkdir()
        (self.target / "Music").mkdir()
        rows = self.survey()
        self.assertEqual(rows["pictures"]["status"], "review")
        self.assertEqual(rows["music"]["status"], "conflict")
        with self.assertRaises(ValueError):
            self.run_change("pictures")

    def test_preview6_rules_still_load(self):
        old = {k: v for k, v in self.rules.items() if k not in loc.MEDIA}
        self.assertEqual(self.survey()["downloads"]["status"], "ready")
        updated = rules.validate(old, engine.preferences.defaults())
        self.assertEqual(updated["downloads"], self.rules["downloads"])
        self.assertEqual(set(updated), set(self.rules))

    def test_chat_and_workspace_batch_verified_junctions(self):
        folders = [
            self.docs / p
            for p in (
                "Tencent Files/123456/FileRecv",
                "Tencent Files/123456/nt_qq/nt_data/File",
                "WXWork/123456/Cache/File",
                "xwechat_files/wxid_abc_1/msg/file",
                "WeChat Files/wxid_test/FileStorage/File",
                "Codex",
            )
        ]
        for i, folder in enumerate(folders):
            self.make(folder / "sample.txt", str(i))
        self.make(Path(str(folders[0] / "sample.txt") + ":meta"), "stream")
        db = self.make(self.docs / "Tencent Files/123456/Msg.db", "private")
        rows = {k: r for k, r in self.survey().items() if r["mode"] == "link"}
        self.assertEqual(len(rows), len(folders))
        self.assertTrue(all(r["optional"] and r["status"] == "ready" for r in rows.values()))
        result = self.run_change("downloads", *rows)
        self.assertGreaterEqual(result["required_free"], result["bytes"] * 2)
        self.assertEqual(rules.startup(engine.preferences.defaults())["changed"], 0)
        for row in rows.values():
            src, dest = Path(row["source"]), Path(row["destination"])
            rules.mg.check_link(src, dest)
            self.assertTrue(src.with_name(src.name + ".wsc-original").is_dir())
            self.assertTrue(
                (dest.with_name(dest.name + ".wsc-state") / "backup/sample.txt").is_file()
            )
        self.make(folders[0] / "new.txt", "new")
        self.assertEqual(self.undo()["status"], "restored")
        self.assertEqual((folders[0] / "new.txt").read_text(), "new")
        self.assertEqual(Path(str(folders[0] / "sample.txt") + ":meta").read_text(), "stream")
        for i, folder in enumerate(folders):
            self.assertTrue(loc.plain_path(folder))
            self.assertEqual((folder / "sample.txt").read_text(), str(i))
        self.assertEqual(db.read_text(), "private")

    def test_busy_chat_database_and_unknown_accounts(self):
        self.make(self.docs / "Tencent Files/unknown/FileRecv/chat.txt")
        self.make(self.docs / "Tencent Files/12345/FileRecv/msgs.db")
        self.busy.return_value = True
        chat = [i for i in self.survey().values() if i["mode"] == "link"]
        self.assertEqual(len(chat), 1)
        self.assertEqual(chat[0]["status"], "busy")
        self.busy.return_value = False
        with self.assertRaisesRegex(ValueError, "Protected data"):
            self.run_change(chat[0]["key"])
        self.assertFalse(rules.history_file().exists())

    def test_chat_failure_reverts_switch_and_downloads(self):
        f = self.make(self.docs / "WXWork/12345/Cache/File/sample")
        key = next(k for k in self.survey() if k.startswith("wecom-"))
        self.make(self.profile, "{}")
        with patch.object(loc, "replace_config", side_effect=OSError()):
            with self.assertRaisesRegex(ValueError, "Original settings restored"):
                self.run_change("downloads", key, "chrome-Default")
        self.assertTrue(loc.plain_path(f))
        self.assertEqual(self.current, self.download)
        self.assertFalse(rules.history()["stack"])

    def test_chat_interrupted_between_renames(self):
        f = self.make(self.docs / "xwechat_files/wxid_a/msg/file/sample")
        key = next(k for k in self.survey() if k.startswith("wechat-"))

        def interrupt(source, staged, saved):
            source.rename(saved)
            raise KeyboardInterrupt()

        with patch.object(rules.mg, "swap", side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.run_change(key)
        self.assertFalse(f.exists())
        self.assertTrue(rules.startup(engine.preferences.defaults())["interrupted"])
        self.undo()
        self.assertTrue(loc.plain_path(f))

    def test_interrupted_before_rename_only_unlinks_verified_staging(self):
        f = self.make(self.docs / "Tencent Files/12345/FileRecv/sample")
        key = next(k for k in self.survey() if k.startswith("qq-"))
        with patch.object(rules.mg, "swap", side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):
                self.run_change(key)
        pending = f.parent.with_name("FileRecv.wsc-pending")
        self.assertTrue(pending.exists())
        self.undo()
        self.assertFalse(pending.exists())
        self.assertEqual(f.read_text(), "example")

    def test_existing_chat_locations_are_never_write_targets(self):
        self.make(self.docs / "xwechat_files/wxid_a/msg/file/sample")
        outside = self.target / "other/xwechat_files"
        outside.mkdir(parents=True)
        self.make(self.roaming / "Tencent/xwechat/config/path.ini", str(outside))
        qq = self.target / "moved"
        qq.mkdir()
        link = self.docs / "Tencent Files"
        loc.mg._winapi.CreateJunction(str(qq), str(link))
        try:
            rows = self.survey()
            known = [r for r in rows.values() if r["mode"] == "observe"]
            self.assertEqual({r["source"] for r in known}, {str(outside), str(qq)})
            self.assertEqual(
                next(r for k, r in rows.items() if k.startswith("wechat-"))["status"], "custom"
            )
            for row in known:
                with self.assertRaises(ValueError):
                    self.run_change(row["key"])
        finally:
            loc.mg.check_link(link, qq)
            link.rmdir()

    def test_chat_tampered_backup_blocks_undo(self):
        f = self.make(self.docs / "WXWork/12345/Cache/File/sample")
        key = next(k for k in self.survey() if k.startswith("wecom-"))
        dest = Path(self.survey()[key]["destination"])
        self.run_change(key)
        backup = dest.with_name(dest.name + ".wsc-state") / "backup/sample"
        data, modified = backup.read_bytes(), backup.stat().st_mtime_ns
        backup.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "Backup changed"):
            self.undo()
        loc.mg.check_link(f.parent, dest)
        backup.write_bytes(data)
        os.utime(backup, ns=(modified, modified))
        self.undo()

    def test_exclusions_block_personal_sources(self):
        f = self.make(self.docs / "WXWork/12345/Cache/File/keep/example.txt")
        cfg = engine.preferences.defaults()
        cfg["exclude"] = [str(f.parent)]
        with patch.object(engine.preferences, "load", return_value=cfg):
            self.assertFalse(any(k.startswith("wecom-") for k in self.survey()))
        self.assertEqual(f.read_text(), "example")

    def test_chat_undo_rechecks_live_data(self):
        f = self.make(self.docs / "Tencent Files/12345/FileRecv/sample")
        key = next(k for k in self.survey() if k.startswith("qq-"))
        self.run_change(key)
        args = dict(op="preview", verb="undo-rules", batch=rules.history()["stack"][-1]["batch"])
        token = engine.handle(args)["token"]
        self.make(f, "changed")
        with self.assertRaisesRegex(ValueError, "Preview changed"):
            engine.handle(args, token=token)
        self.assertEqual(f.read_text(), "changed")
        self.undo()
        self.assertEqual(f.read_text(), "changed")

    def test_native_known_folder_binding_with_intercepted_call(self):
        calls = []

        def capture(uid, flags, handle, value):
            calls.append((ctypes.string_at(uid, 16), flags, handle, value))
            return 0

        with patch.object(ctypes.windll.shell32, "SHSetKnownFolderPath", side_effect=capture):
            original_known_setter("374de290-123f-4565-9164-39c4925e467b", self.download)
            for key, (_, uid) in loc.MEDIA.items():
                original_known_setter(uid, self.media[key])
        for key, (_, uid) in reversed(list(loc.MEDIA.items())):
            self.assertEqual(calls.pop(), (uuid.UUID(uid).bytes_le, 0, None, str(self.media[key])))
        self.assertEqual(
            calls,
            [
                (
                    uuid.UUID("374de290-123f-4565-9164-39c4925e467b").bytes_le,
                    0,
                    None,
                    str(self.download),
                )
            ],
        )


def shutil_usage(free):
    from types import SimpleNamespace

    return SimpleNamespace(free=free, total=10**12)


original_known_setter = loc.set_known_folder
if __name__ == "__main__":
    unittest.main(verbosity=2)
