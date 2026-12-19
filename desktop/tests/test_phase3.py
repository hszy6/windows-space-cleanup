"""Disposable folders, intercepted WSL command line, no user distributions or applications."""

import ctypes
import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_organize as fixtures  # noqa: E402

rules = fixtures.rules
loc = fixtures.loc
engine = fixtures.engine
v = rules.virtual


class PhaseThree(unittest.TestCase):
    fixture = fixtures.StorageRules.fixture
    setUp = fixtures.StorageRules.setUp
    make = fixtures.StorageRules.make
    run_change = fixtures.StorageRules.run_change
    survey = fixtures.StorageRules.survey
    undo = fixtures.StorageRules.undo

    def editor(self, brand="Code", text="{}"):
        return self.make(self.roaming / brand / "User/settings.json", text)

    def obs(self, text):
        return self.make(self.roaming / "obs-studio/basic/profiles/Test/basic.ini", text)

    def test_jsonc_settings_and_undo(self):
        old = str(self.home / "old")
        self.make(self.home / "old/sample")
        raw = (
            '\ufeff{ // title\n "other":{"git.defaultCloneDirectory":"private"},\n /* preserve */ "git.defaultCloneDirectory": '
            + json.dumps(old, ensure_ascii=False)
            + ', "url":"https://example.com/",\n}'
        )
        first = self.editor(text=raw)
        second = self.editor("Cursor", '{/* keep */"a":true,}')
        original = first.read_bytes(), second.read_bytes()
        rows = self.survey()
        self.assertTrue(rows["clone-cursor"]["inherited"])
        self.assertEqual(rows["clone-code"]["source"], old)
        self.run_change("clone-code", "clone-cursor", "downloads")
        for file in (first, second):
            self.assertEqual(
                rules.workapps.clone_field(file.read_text(encoding="utf-8-sig")),
                self.rules["projects"],
            )
        self.assertIn("/* preserve */", first.read_text(encoding="utf8"))
        self.assertNotIn("private", rules.history_file().read_text())
        self.undo()
        self.assertEqual((first.read_bytes(), second.read_bytes()), original)

    def test_editor_preserves_external_writes(self):
        p = self.editor()
        self.run_change("clone-code")
        data = json.loads(p.read_text(encoding="utf8"))
        self.make(p, json.dumps(dict(data, unrelated="ok")))
        self.undo()
        self.assertEqual(json.loads(p.read_bytes()), {"unrelated": "ok"})

    def test_editor_reordered_after_apply_preserves_literals(self):
        p = self.editor()
        self.run_change("clone-code")
        keep = {"literal": "quoted,}", "nested": ["x,]"]}
        self.make(p, json.dumps({**keep, **json.loads(p.read_bytes())}))
        self.undo()
        self.assertEqual(json.loads(p.read_bytes()), keep)

    def test_editor_duplicate_or_unc(self):
        p = self.editor(text='{"git.defaultCloneDirectory":"a","git.defaultCloneDirectory":"b"}')
        self.assertEqual(self.survey()["clone-code"]["status"], "review")
        self.make(p, json.dumps({"git.defaultCloneDirectory": r"\\server\share\folder"}))
        self.assertEqual(self.survey()["clone-code"]["status"], "review")
        self.make(p, "{}")
        self.busy.return_value = True
        self.assertEqual(self.survey()["clone-code"]["status"], "busy")

    def test_editor_refuses_stale_preview(self):
        p = self.editor()
        q = dict(self.q, keys=["clone-code"])
        preview = engine.handle(q)
        self.make(p, '{"changed":true}')
        with self.assertRaisesRegex(ValueError, "Preview changed"):
            engine.handle(q, token=preview["token"])
        self.assertEqual(json.loads(p.read_bytes()), {"changed": True})

    def test_obs_modes_only_edit_active_destination(self):
        src = self.home / "Videos"
        src.mkdir()
        p = self.obs("")
        for mode, kind, field in (
            ("Simple", "Standard", "FilePath"),
            ("Advanced", "Standard", "RecFilePath"),
            ("Advanced", "FFmpeg", "FFFilePath"),
        ):
            text = f"[Output]\nMode={mode}\n[SimpleOutput]\nFilePath={src}\n[AdvOut]\nRecType={kind}\nRecFilePath={src}\nFFOutputToFile=true\nFFFilePath={src}\n"
            self.make(p, text)
            original = p.read_bytes()
            key = next(k for k in self.survey() if k.startswith("obs-"))
            self.run_change(key)
            self.assertIn(
                "\n" + field + "=" + (self.target / "Creative/OBS").as_posix(),
                p.read_text(encoding="utf8"),
            )
            self.assertEqual(p.read_text(encoding="utf8").count(str(src)), 2)
            self.undo()
            self.assertEqual(p.read_bytes(), original)

    def test_obs_unknown_configs(self):
        p = self.obs("[Output]\nMode=Invalid\n")
        for text in (
            "[Output]\nMode=Simple\n[SimpleOutput]\nFilePath=a\nFilePath=b",
            "[Output]\nMode=Advanced\n[AdvOut]\nRecType=FFmpeg\nFFOutputToFile=false\nFFFilePath=C:/temp",
        ):
            self.make(p, text)
            row = next(r for r in self.survey().values() if r["key"].startswith("obs-"))
            self.assertEqual(row["status"], "review")

    def test_obs_mode_changed_before_undo(self):
        src = self.home / "Videos"
        src.mkdir()
        p = self.obs(
            f"[Output]\nMode=Simple\n[SimpleOutput]\nFilePath={src}\n[AdvOut]\nRecFilePath={src}\n"
        )
        key = next(k for k in self.survey() if k.startswith("obs-"))
        self.run_change(key)
        self.make(p, p.read_text(encoding="utf8").replace("Mode=Simple", "Mode=Advanced"))
        modified = p.read_bytes()
        with self.assertRaises(ValueError):
            self.undo()
        self.assertEqual(p.read_bytes(), modified)

    def test_existing_project_plus_editor_and_undo_new_work(self):
        folder = self.home / "source/repos/Example"
        self.make(folder / "Example.sln")
        self.editor()
        row = next(r for r in self.survey().values() if r["field"] == "ExistingProject")
        self.assertTrue(row["optional"])
        self.run_change("clone-code", row["key"])
        loc.mg.check_link(folder, self.target / "Projects/Example")
        self.make(folder / "new.cs", "new work")
        self.assertEqual(rules.startup(engine.preferences.defaults())["changed"], 0)
        self.undo()
        self.assertTrue(loc.plain_path(folder))
        self.assertEqual((folder / "new.cs").read_text(), "new work")

    def test_collisions_and_protected_projects(self):
        for base in ("source/repos", "IdeaProjects"):
            self.make(self.home / base / "Same/package.json")
        self.make(self.home / "Projects/Git/.git/config")
        rows = [r for r in self.survey().values() if r["field"] == "ExistingProject"]
        self.assertEqual(
            sorted(r["status"] for r in rows), ["conflict", "conflict", "project-review"]
        )
        with self.assertRaises(ValueError):
            self.run_change(*(r["key"] for r in rows if r["status"] == "conflict"))
        self.assertFalse(rules.history_file().exists())

    def test_both_draft_libraries(self):
        keys = []
        for brand in ("CapCut", "JianyingPro"):
            src = self.local / brand / "User Data/Projects/com.lveditor.draft"
            self.make(src / "ad/draft_content.json", "{}")
            keys.append("draft-" + brand.lower())
        self.assertTrue(all(self.survey()[key]["optional"] for key in keys))
        self.run_change(*keys)
        for brand in ("CapCut", "JianyingPro"):
            dst = self.target / "Creative" / brand
            self.assertTrue((dst / "ad/draft_content.json").is_file())
            self.make(dst / "ad/new.mp4")
        self.undo()
        for brand in ("CapCut", "JianyingPro"):
            self.assertTrue(
                (self.local / brand / "User Data/Projects/com.lveditor.draft/ad/new.mp4").is_file()
            )

    def test_draft_format_and_running_app(self):
        root = self.local / "CapCut/User Data/Projects/com.lveditor.draft"
        self.make(root / "unknown")
        self.assertEqual(self.survey()["draft-capcut"]["status"], "draft-review")
        self.make(root / "name/draft_info.json", "{}")
        self.busy.return_value = True
        self.assertEqual(self.survey()["draft-capcut"]["status"], "busy")

    def test_premiere_guidance_rechecks_output(self):
        (self.docs / "Adobe/Premiere Pro").mkdir(parents=True)

        def note():
            return next(
                n
                for n in engine.handle(dict(op="rules", rules=self.rules))["notes"]
                if n["kind"] == "premiere"
            )

        self.assertFalse(note()["found"])
        self.make(self.target / "Creative/Premiere/Collected/demo.prproj")
        self.assertTrue(note()["found"])

    def test_premiere_project_and_new_media_survive_undo(self):
        folder = self.docs / "Premiere Projects/Film"
        project = self.make(folder / "Cut.prproj", "test project")
        self.make(folder / "Media/clip.mp4")
        row = next(r for r in self.survey().values() if r["field"] == "PremiereProject")
        self.assertTrue(row["optional"])
        self.run_change(row["key"])
        loc.mg.check_link(folder, self.target / "Creative/Premiere/Film")
        self.assertEqual(project.read_text(), "test project")
        new = self.make(folder / "Media/new.wav")
        self.undo()
        self.assertTrue(loc.plain_path(folder))
        self.assertTrue(new.exists())

    def test_mixed_project_with_credentials_is_blocked(self):
        folder = self.home / "IdeaProjects/Example"
        self.make(folder / "Main.iml")
        secret = self.make(folder / "nested/.env")
        key = next(k for k in self.survey() if k.startswith("project-"))
        with self.assertRaises(ValueError):
            self.run_change(key)
        self.assertTrue(secret.exists())
        self.assertFalse((self.target / "Projects/Example").exists())

    def image(self, file):
        file.parent.mkdir(parents=True, exist_ok=True)
        # An unmounted, standalone, 16 MiB dynamic VHDX. No Windows feature installation.
        params = ctypes.create_string_buffer(192)
        ctypes.c_uint32.from_buffer(params).value = 2
        ctypes.c_uint64.from_buffer(params, 24).value = 16 * 1024**2
        handle = ctypes.c_void_p()
        result = ctypes.WinDLL("virtdisk").CreateVirtualDisk(
            ctypes.create_string_buffer(v.VHDX),
            str(file),
            0,
            None,
            0,
            0,
            params,
            None,
            ctypes.byref(handle),
        )
        self.assertEqual(result, 0)
        ctypes.windll.kernel32.CloseHandle(handle)
        v.validate_container(file)
        return file

    def docker(self):
        return self.image(self.local / "Docker/wsl/disk/docker_data.vhdx")

    def setup_wsl(self):
        self.original = self.home / "Distro"
        self.base = self.original
        self.active = False
        self.commands = []
        self.name = "Test-Distro"
        self.capable = True
        self.image(self.base / "ext4.vhdx")
        self.fixture(
            patch.object(
                v, "registrations", side_effect=lambda: [("test-id", self.name, 2, self.base)]
            )
        )
        self.fixture(patch.object(v, "wsl", side_effect=self.command))
        return next(k for k in self.survey() if k.startswith("wsl-"))

    def command(self, *args, moving=False):
        if args == ("--help",):
            return "--manage --move" if self.capable else "--list"
        if args == ("--list", "--quiet"):
            return self.name
        if args == ("--list", "--running", "--quiet"):
            return self.name if self.active else ""
        self.assertTrue(moving)
        self.assertEqual(args[:3], ("--manage", self.name, "--move"))
        self.commands.append(args)
        dst = Path(args[3])
        self.assertIn(self.base, [self.original, self.target / "Virtual/WSL-Test-Distro"])
        self.assertIn(dst, [self.original, self.target / "Virtual/WSL-Test-Distro"])
        dst.mkdir(exist_ok=True)
        shutil.move(self.base / "ext4.vhdx", dst / "ext4.vhdx")
        self.base = dst
        return ""

    def test_wsl_one_confirmation_with_settings_and_undo(self):
        key = self.setup_wsl()
        self.editor()
        row = self.survey()[key]
        self.assertTrue(row["optional"])
        q = dict(self.q, keys=["clone-code", key])
        preview = engine.handle(q)
        self.assertGreaterEqual(preview["required_free"], 2 * 1024**2)
        self.assertFalse(self.commands)
        receipt = engine.handle(q, token=preview["token"])
        self.assertEqual(receipt["count"], 2)
        self.assertEqual(self.base, self.target / "Virtual/WSL-Test-Distro")
        self.assertEqual(self.survey()[key]["status"], "matched")
        self.assertTrue((Path(row["backup"]) / "ext4.vhdx").is_file())
        replacement = self.image(self.target / "changed.vhdx")
        changed = loc.mg.digest(replacement)
        replacement.replace(self.base / "ext4.vhdx")
        self.undo()
        self.assertEqual(len(self.commands), 2)
        self.assertEqual(self.base, self.original)
        self.assertEqual(loc.mg.digest(self.base / "ext4.vhdx"), changed)
        self.assertEqual(len(list(Path(row["backup"]).rglob("*.vhdx"))), 2)

    def test_wsl_stopped_required_and_no_forced_shutdown(self):
        key = self.setup_wsl()
        self.active = True
        self.assertEqual(self.survey()[key]["status"], "busy")
        with self.assertRaises(ValueError):
            self.run_change(key)
        self.active = False
        self.capable = False
        self.assertEqual(self.survey()[key]["status"], "disk-review")
        self.assertFalse(self.commands)

    def test_wsl_excludes_vendor_and_unsafe_names(self):
        self.setup_wsl()
        for self.name in (
            "docker-desktop-data",
            "docker-desktop",
            "-unsafe",
            "name & text",
            "podman-machine-default",
        ):
            self.assertFalse(any(k.startswith("wsl-") for k in self.survey()))

    def test_wsl_backup_failure_prevents_switch(self):
        key = self.setup_wsl()
        with patch.object(v, "copy_backup", side_effect=OSError()):
            with self.assertRaisesRegex(ValueError, "Original settings restored"):
                self.run_change(key)
        self.assertEqual(self.commands, [])
        self.assertTrue((self.original / "ext4.vhdx").is_file())

    def test_wsl_rechecks_running_after_preview(self):
        key = self.setup_wsl()
        q = dict(self.q, keys=[key])
        token = engine.handle(q)["token"]
        self.active = True
        with self.assertRaises(ValueError):
            engine.handle(q, token=token)
        self.assertFalse(self.commands)

    def test_wsl_command_does_not_change_location(self):
        key = self.setup_wsl()
        cmd = self.command

        def no_move(*args, moving=False):
            return "" if moving else cmd(*args)

        with patch.object(v, "wsl", side_effect=no_move):
            with self.assertRaisesRegex(ValueError, "Original settings restored"):
                self.run_change("downloads", key)
        self.assertEqual(self.current, self.download)
        self.assertEqual(self.base, self.original)

    def test_wsl_failure_after_move_reverts_both(self):
        key = self.setup_wsl()
        self.editor()
        with patch.object(loc, "replace_config", side_effect=OSError()):
            with self.assertRaisesRegex(ValueError, "Original settings restored"):
                self.run_change(key, "clone-code")
        self.assertEqual(len(self.commands), 2)
        self.assertEqual(self.base, self.original)

    def test_wsl_rejects_bad_data_and_extra_files(self):
        key = self.setup_wsl()
        f = self.make(self.base / "extra.txt")
        self.assertEqual(self.survey()[key]["status"], "disk-review")
        f.unlink()
        self.make(self.base / "ext4.vhdx", "invalid")
        self.assertEqual(self.survey()[key]["status"], "disk-review")

    def test_wsl_interrupt_after_switch_recovers(self):
        key = self.setup_wsl()
        switch = v.switch

        def pause(b, item):
            switch(b, item)
            raise KeyboardInterrupt

        with patch.object(v, "switch", side_effect=pause), self.assertRaises(KeyboardInterrupt):
            self.run_change(key)
        self.assertEqual(rules.history()["stack"][-1]["status"], "switching")
        self.undo()
        self.assertEqual(self.original, self.base)
        self.assertFalse(rules.history()["stack"])

    def test_wsl_interrupted_with_wrong_disk_stops(self):
        key = self.setup_wsl()
        row = self.survey()[key]
        original = loc.mg.digest(self.original / "ext4.vhdx")
        cmd = self.command

        def wrong_image(*args, moving=False):
            result = cmd(*args, moving=moving)
            if moving:
                self.image(self.target / "wrong.vhdx").replace(self.base / "ext4.vhdx")
            return result

        with (
            patch.object(v, "wsl", side_effect=wrong_image),
            self.assertRaisesRegex(ValueError, "Manual recovery"),
        ):
            self.run_change(key)
        with self.assertRaisesRegex(ValueError, "Interrupted WSL"):
            self.undo()
        self.assertEqual(len(self.commands), 1)
        self.assertEqual(loc.mg.digest(Path(row["backup"]) / "ext4.vhdx"), original)

    def test_wsl_corrupt_backup_prevents_undo(self):
        key = self.setup_wsl()
        row = self.survey()[key]
        self.run_change(key)
        self.make(Path(row["backup"]) / "ext4.vhdx", "damaged")
        with self.assertRaises(ValueError):
            self.undo()
        self.assertEqual(len(self.commands), 1)
        self.assertTrue((self.base / "ext4.vhdx").is_file())

    def test_docker_offline_backup_and_manual_recheck(self):
        disk = self.docker()
        row = self.survey()["docker-backup"]
        self.assertTrue(row["optional"])
        with patch.object(v, "wsl", side_effect=AssertionError()):
            self.run_change(row["key"])
        self.assertEqual((Path(row["backup"]) / disk.name).read_bytes(), disk.read_bytes())
        self.assertTrue(disk.exists())
        self.assertEqual(engine.handle(dict(op="rules"))["docker"]["evidence"], "prepared")
        new = self.target / "Virtual/Docker"
        self.assertTrue(new.is_dir())
        shutil.move(disk, new / disk.name)
        self.make(self.roaming / "Docker/settings-store.json", json.dumps({"dataFolder": str(new)}))
        self.assertEqual(engine.handle(dict(op="rules"))["docker"]["evidence"], "located")
        self.undo()
        self.assertTrue((new / disk.name).exists())
        self.assertTrue((Path(row["backup"]) / disk.name).is_file())

    def test_docker_busy_and_no_space(self):
        self.docker()
        self.busy.return_value = True
        self.assertEqual(self.survey()["docker-backup"]["status"], "busy")
        self.busy.return_value = False
        with patch.object(rules.shutil, "disk_usage", return_value=fixtures.shutil_usage(0)):
            with self.assertRaisesRegex(ValueError, "Insufficient"):
                self.run_change("docker-backup")

    def test_docker_ambiguous_and_protected(self):
        self.docker()
        self.image(self.local / "Docker/vm-data/DockerDesktop.vhdx")
        self.assertNotIn("docker-backup", self.survey())

    def test_unknown_wsl_and_json_paths_denied(self):
        self.setup_wsl()
        with self.assertRaises(ValueError):
            self.run_change("wsl-unregistered")
        self.assertFalse(self.commands)
        self.assertFalse(rules.history_file().exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
