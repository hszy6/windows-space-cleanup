"""One-request review on synthetic Windows folders, never on the real drive."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import checkup  # noqa: E402
import checkup_report  # noqa: E402
import goals  # noqa: E402
import preferences  # noqa: E402
import space  # noqa: E402
import storage  # noqa: E402


class CheckupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=os.environ.get("WSC_TEST_TARGET"))
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "Users/Person"
        self.local = self.home / "AppData/Local"
        self.roaming = self.home / "AppData/Roaming"
        self.home.mkdir(parents=True)
        self.report = dict(
            source=self.root.drive.upper(),
            total=10**12,
            current=100000,
            immediate=0,
            pending=0,
            pending_bytes=0,
            files=[],
            warnings=["no_destination"],
            skipped=[dict(reason="same_drive"), dict(reason="deferred")],
        )
        self.dest = "X:" if self.report["source"] != "X:" else "Y:"
        self.other = [dict(drive=self.dest, free=500, budget=100)]

    def make(self, path, body="demo"):
        dest = self.home / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body, encoding="utf8")
        return dest

    def build(self, catalog, groups=None, private=True):
        with patch.object(Path, "home", return_value=self.home):
            return checkup.build(
                self.root, catalog, [], self.report, groups or {}, self.other, private=private
            )

    def test_whole_disk_metadata_and_filters(self):
        self.make(self.root / "Windows/secret.exe")
        self.make(self.root / "pagefile.sys")
        self.make(self.root / "Users/Other/file")
        self.make(self.root / "outside.txt")
        self.make(".ssh/file")
        skip = self.make("Excluded/notes")
        self.make("hidden/extra")
        self.make("SpaceCleanup-Hold-batch/zip")
        src = self.make("safe/ok.pdf")
        os.link(src, src.with_name("dup.pdf"))
        data = checkup.overview(self.root, {}, [skip, self.home / "hidden"], self.home)
        stats = data["counts"]
        self.assertEqual(
            (stats["files"], stats["hardlinks"], stats["bytes"], stats["system_bytes"]),
            (4, 1, 16, 8),
        )
        self.assertGreaterEqual(stats["excluded"], 5)
        self.assertEqual(data["types"], [dict(kind="文档", bytes=8, count=2)])
        self.assertEqual(sum(data["buckets"].values()), 16)
        with self.assertRaises(ValueError):
            checkup.overview(self.root, {}, [self.root], self.home)

    def test_real_work_vs_bundled_files(self):
        for f in (
            "source/App/package.json",
            "source/App/.git/config",
            "source/App/src/pyproject.toml",
            "Design/logo.psd",
            "AppData/Roaming/Example/package.json",
            "other/plugins/name/package.json",
            "other/toolchain/npm/package.json",
            "outside/node_modules/pkg/package.json",
            "foo/.git/config",
            "foo/example.py",
            "source/One/pyproject.toml",
            "source/One/requirements.txt",
        ):
            self.make(f)
        rows = self.build({})["sections"]["settings"]
        self.assertCountEqual(
            [r["app"] for r in rows], ["Python", "Node.js", "Photoshop", "Git 仓库"]
        )
        self.assertTrue(all("默认值" in r["how"] for r in rows))

    def test_large_files_and_unreadable_subtree(self):
        top = self.make("AppData/Local/Apps/big.zip")
        # Supply a large logical size without allocating a large file.
        original = checkup.scanning.entries

        def fake(*args):
            for ent, st in original(*args):
                if ent.name == "big.zip":
                    yield ent, None
                    attrs = dict(
                        st_size=101 * 2**20, st_nlink=1, st_file_attributes=0, st_mode=st.st_mode
                    )
                    from types import SimpleNamespace

                    st = SimpleNamespace(**attrs)
                yield ent, st

        with patch.object(checkup.scanning, "entries", fake):
            data = self.build({top.parent: [storage.describe("Docker")]})
        self.assertEqual(data["counts"]["errors"], 1)
        self.assertEqual(len(data["app_dirs"]), 1)
        self.assertEqual(data["large"][0]["kind"], "压缩包及镜像")
        self.assertTrue(data["sections"]["move"][0]["partial"])
        self.assertIsNone(data["sections"]["move"][0]["target"])
        self.assertNotIn("big.zip", json.dumps(checkup.compact(data)))

    def test_supported_preference_fields(self):
        dest = self.home / "Private & Local"
        self.make(
            self.local / "Google/Chrome/User Data/Default/Preferences",
            json.dumps({"download": {"default_directory": str(dest)}, "ignored": "never"}),
        )
        self.make(
            self.roaming / "Code/User/settings.json",
            json.dumps({"files.dialog.defaultPath": str(dest)}),
        )
        self.make(
            self.roaming / "obs-studio/basic/profiles/secret/basic.ini",
            f"[SimpleOutput]\nFilePath={dest}\n",
        )
        self.make(
            self.roaming / "JetBrains/PyCharm2026.1/options/other.xml",
            '<settings><option name="defaultProjectDirectory" value="$USER_HOME$/Code"/></settings>',
        )
        problems = []
        items = list(storage.configs(self.local, self.roaming, self.home, [], problems))
        self.assertFalse(problems)
        self.assertCountEqual(
            [r["app"] for _, r in items], ["Chrome", "VS Code", "OBS Studio", "JetBrains IDE"]
        )
        self.assertIn(self.home / "Code", [p for p, _ in items])
        self.assertTrue(all(r["action"] == "setting" for _, r in items))
        self.assertNotIn("never", repr(items))
        self.assertFalse(
            list(storage.configs(self.local, self.roaming, self.home, [self.home], problems))
        )

    def test_skip_unsafe_and_invalid_preferences(self):
        self.make(self.roaming / "Code/User/settings.json", "x" * 524289)
        self.make(self.roaming / "Windsurf/User/settings.json", "[")
        self.make(
            self.roaming / "Cursor/User/settings.json",
            json.dumps({"files.dialog.defaultPath": r"\\server\share"}),
        )
        self.make(self.roaming / "JetBrains/PyCharm2026/options/other.xml", "<!DOCTYPE x><x/>")
        self.make(self.local / "Google/Chrome/User Data/Default/Preferences", "{}")
        self.make(
            self.local / "Google/Chrome/User Data/Profile 2/Preferences",
            json.dumps({"download": {"default_directory": str(self.home / ".ssh")}}),
        )
        problems = []
        self.assertFalse(list(storage.configs(self.local, self.roaming, self.home, [], problems)))
        self.assertEqual(len(problems), 4)

    def test_catalogue(self):
        temp = self.local / "Temp"
        caches = self.roaming / "Chrome"
        project = self.home / "Projects"
        paths = {
            "UserTemp": temp,
            "LocalTemp": temp,
            "Chrome-default": caches,
            "Chrome-0": caches,
            "QQ-standard": self.home,
            "QQ-components": self.home / ".ssh",
            "DirectX": self.local / "D3D",
        }
        ai = {
            "Codex": [(temp, "会话"), (self.local / "Conf", "会话")],
            "OpenClaw": [(self.home / "Workspace", "工作区")],
            "Ollama": [(self.local / "ai", "模型")],
        }
        with (
            patch.object(Path, "home", return_value=self.home),
            patch.dict(os.environ, LOCALAPPDATA=str(self.local), APPDATA=str(self.roaming)),
            patch.object(space, "setting", return_value=self.home / "Documents"),
            patch.object(space, "locations", return_value=paths),
            patch.object(storage.specialists, "ai_locations", return_value=ai),
        ):
            entries, errors = storage.catalogue([], [str(project)])
        self.assertEqual(errors, 0)
        self.assertEqual(len(entries[temp]), 1)
        self.assertEqual(len(entries[caches]), 1)
        self.assertNotIn(self.home / ".ssh", entries)
        self.assertNotIn(self.home, entries)
        self.assertEqual(entries[project][0]["action"], "project")
        self.assertEqual(entries[self.local / "ai"][0]["action"], "move")
        self.assertEqual(entries[self.local / "D3D"][0]["action"], "app")
        self.assertEqual(entries[self.local / "Conf"][0]["action"], "keep")

    def test_three_decisions_without_counting_caches_as_savings(self):
        profile = self.make("profile/Cache/a").parent
        nested = self.make("profile/Cache/sub/data").parent
        source = self.make("userfiles/one").parent
        self.make("userfiles/two")
        data = self.build(
            {
                profile: [storage.describe("Chrome-default")],
                nested: [storage.describe("Chrome-1")],
                self.make("storage/mixed").parent: [storage.describe("WeCom-components")],
                self.make("Other/Cache/a").parent: [storage.describe("Chrome-0")],
                self.make("vm/test", "a" * 120).parent: [storage.describe("WSL-0")],
                self.make("draft/test").parent: [
                    storage.row("剪映", "工程目录", "常见位置", "project", "草稿位置")
                ],
                source: [
                    storage.describe("Weixin-config-0"),
                    storage.row("OBS Studio", "保存位置", "配置字段", "setting", "录像位置"),
                ],
                self.home / "future": [
                    storage.row("Editor", "保存位置", "配置字段", "setting", "Directory")
                ],
                self.home / "missing": [storage.describe("Docker")],
            }
        )
        rows = data["sections"]
        self.assertEqual(rows["keep"][0]["app"], "企业微信")
        self.assertEqual(rows["settings"][0]["evidence"], "配置字段")
        self.assertIsNone(rows["settings"][0]["bytes"])
        self.assertIn("missing", [r["status"] for r in rows["settings"]])
        moves = {r["app"]: r["target"] for r in rows["move"]}
        self.assertEqual(moves, {"WSL": None, "剪映": self.dest, "微信": self.dest})
        self.assertTrue(all(r["bytes"] is None for r in rows["settings"]))
        self.assertEqual(checkup.highlights(data)["browsers"][0]["bytes"], 12)
        self.assertEqual(data["immediate"], 0)
        summary = checkup.compact(data)
        self.assertEqual(summary["sections"]["clean"][0]["locations"], 2)
        self.assertEqual(summary["sections"]["clean"][0]["bytes"], 12)
        self.assertNotIn("userfiles", str(summary))
        self.assertIn("目标盘", checkup_report.document(data))

    def test_existing_redirect_and_unknown(self):
        a, b, c = [self.home / x for x in ("qq", "data", "unreadable")]
        with patch.object(
            checkup,
            "location",
            side_effect=[("link", self.dest), ("present", self.dest), ("offline", "")],
        ):
            d = self.build(
                {
                    a: [storage.describe("QQ-config-0")],
                    b: [storage.describe("Downloads-registry")],
                    c: [storage.describe("Docker")],
                }
            )
        self.assertEqual(len(d["sections"]["elsewhere"]), 2)
        self.assertEqual(len(d["sections"]["keep"]), 1)
        self.assertFalse(d["sections"]["move"])
        self.assertFalse(d["sections"]["settings"])
        self.assertIn("链接指向其他盘", checkup_report.document(d))
        self.assertEqual(checkup.location(self.home), ("present", self.root.drive.upper()))
        self.assertEqual(checkup.location(a), ("missing", ""))
        self.assertEqual(checkup.location(Path("relative")), ("unknown", ""))

    def test_preview_dedup_and_private_html(self):
        path = self.make("secret-name/old & one.tmp")
        self.report.update(files=[dict(path="</summary><script>x</script>", bytes=200)], pending=1)
        group = dict(path=str(path.parent), bytes=4, days=30), {str(path): [1, 2, 4]}
        d = self.build(
            {path.parent: [storage.describe("LocalTemp")]}, {"temp": group, "temp-tree": group}
        )
        self.assertEqual(len(d["sections"]["clean"]), 1)
        self.assertFalse(d["sections"]["keep"])
        public = checkup.compact(d)
        self.assertNotIn("secret-name", str(public))
        self.assertEqual(public["sections"]["clean"][0]["count"], 1)
        self.assertNotIn("deferred", public["warnings"])
        view = checkup.desktop_view(d, "en")
        self.assertEqual(view["sections"]["clean"][0]["items"][0]["path"], str(path))
        file = self.root / "private.html"
        checkup_report.save(file, d)
        html = file.read_text(encoding="utf8")
        self.assertIn("old &amp; one.tmp", html)
        self.assertNotIn("<script>", html)
        self.assertIn("default-src 'none'", html)
        self.assertIn("&lt;script&gt;", html)
        with self.assertRaises(FileExistsError):
            checkup_report.save(file, d)
        with self.assertRaises(ValueError):
            checkup_report.save(file.with_suffix(".txt"), d)
        self.assertEqual(checkup_report.size(2**30), "1.00 GiB")

    def test_approved_drives_and_partial_sizes(self):
        app = self.make("drafts/demo").parent
        cat = {app: [storage.row("剪映", "工程目录", "常见位置", "project", "草稿位置")]}
        self.report["allowed"] = ["W:"]
        d = self.build(cat)
        self.assertIsNone(d["sections"]["move"][0]["target"])
        self.assertIn("W:", checkup_report.document(d))
        self.report["allowed"] = [self.dest]
        self.make("drafts/.ssh/ignore")
        d = self.build(cat)
        self.assertTrue(d["sections"]["move"][0]["partial"])
        self.assertIsNone(d["sections"]["move"][0]["target"])
        self.assertIn("部分统计", checkup_report.document(d))

    def test_capacity_reserve(self):
        disks = [(d + ":\\", dict(free=300, total=1000)) for d in "CDE"]
        with (
            patch.object(space, "drives", return_value=disks),
            patch.object(goals.mg, "volume", side_effect=[1, OSError()]),
        ):
            self.assertEqual(
                checkup.alternatives("C:", dict(warn_free=10)),
                [dict(drive="D:", free=300, budget=200)],
            )

    def test_cli_one_call_protected_names_and_paths(self):
        catalog = {
            self.home / "wechat": [storage.describe("Weixin-config-0")],
            self.home / "secret": [storage.describe("Edge")],
        }
        self.make("project/package.json")
        target = self.root / "report.html"
        original = checkup.overview

        def only_synthetic(root, entries, exclude):
            self.assertFalse(entries)
            return original(self.root, entries, exclude, self.home)

        out = io.StringIO()
        with (
            patch.object(storage, "catalogue", return_value=(catalog, 0)),
            patch.object(checkup, "overview", side_effect=only_synthetic) as scan,
            patch.object(preferences, "load", return_value=preferences.defaults()),
            patch.object(checkup, "alternatives", return_value=[]),
            patch.object(goals, "plan", return_value=self.report),
            patch.object(
                sys,
                "argv",
                [
                    "space.py",
                    "checkup",
                    "--protect",
                    "wechat",
                    "--protect",
                    "projects",
                    "--protect-path",
                    str(self.home / "secret"),
                    "--output",
                    str(target),
                ],
            ),
            contextlib.redirect_stdout(out),
        ):
            space.main()
        self.assertEqual(scan.call_count, 1)
        self.assertTrue(target.is_file())
        self.assertFalse(json.loads(out.getvalue())["sections"]["settings"])
        self.assertNotIn(str(self.home), out.getvalue())
        for spec in (
            dict(mode="extra"),
            dict(mode="routine", only="logs"),
            dict(mode="routine", selected=["a"]),
        ):
            with self.assertRaises(ValueError):
                checkup.run(spec, {})

    def test_planner_details_require_whitelisted_snapshot(self):
        cfg = preferences.defaults()
        root = self.home / "temp"
        spec = goals.normalize(dict(mode="routine", source=self.report["source"], only="temp"))
        old = {str(root / "tmp.tmp"): [0, 1, 100]}
        info = dict(enabled=True, path=str(root), days=30, bytes=100, count=1)
        groups = {}
        with (
            patch.object(goals.staging, "downloads", return_value=self.home / "downloads"),
            patch.object(goals.vault, "base", return_value=self.home / "quarantine"),
            patch.object(
                goals.cleanup, "snapshot", side_effect=[(old, info), (old, dict(info, errors=1))]
            ),
        ):
            rows = goals.clean_rows(cfg, spec, groups)
        self.assertEqual(set(groups), {"temp"})
        self.assertEqual({r["reason"] for r in rows}, {"same_drive", "unverified"})
