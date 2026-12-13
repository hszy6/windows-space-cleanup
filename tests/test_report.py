"""Offline fixtures. Never read an actual application profile or delete user data."""

import _winapi
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import adapters  # noqa: E402
import audit  # noqa: E402
import report  # noqa: E402
import space  # noqa: E402


class Fixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.local = self.home / "local"
        self.roaming = self.home / "roaming"
        self.local.mkdir()
        self.roaming.mkdir()

    def discover(self):
        return adapters.discover(self.home, self.local, self.roaming)


class Apps(Fixture):
    def test_env_subtrees(self):
        with patch.dict(
            os.environ,
            {"CARGO_HOME": str(self.home / "custom"), "RUSTUP_HOME": str(self.home / "rust")},
        ):
            paths = self.discover()
            self.assertEqual(paths["Cargo"], self.home / "custom/registry")
            self.assertEqual(paths["Rustup"], self.home / "rust/toolchains")
            self.assertEqual(adapters.describe(["Cargo"])["evidence"], "环境变量")

    def test_browser_confines_to_cache(self):
        for profile in ("Default", "Profile 2", "Personal", "Profile private"):
            (self.local / "BraveSoftware/Brave-Browser/User Data" / profile / "Cache").mkdir(
                parents=True
            )
        paths = self.discover()
        self.assertEqual(len([k for k in paths if k.startswith("Brave-")]), 6)
        self.assertNotIn("private", str(paths))

    def test_firefox_multiple_profiles(self):
        for profile in ("personal-email", "my-real-name"):
            (self.local / "Mozilla/Firefox/Profiles" / profile / "cache2").mkdir(parents=True)
        paths = self.discover()
        labels = [key for key in paths if key.startswith("Firefox-")]
        self.assertEqual(labels, ["Firefox-0", "Firefox-1"])
        self.assertTrue(all(paths[label].name == "cache2" for label in labels))

    def test_no_link_traversal(self):
        p = self.local / "JetBrains"
        (self.roaming / "PyCharm2025.1/caches").mkdir(parents=True)
        _winapi.CreateJunction(str(self.roaming), str(p))
        self.assertFalse(any(k.startswith("JetBrains") for k in self.discover()))

    def test_versions(self):
        (self.local / "JetBrains/PyCharm2025.1/caches").mkdir(parents=True)
        (self.local / "EpicGamesLauncher/Saved/webcache_999").mkdir(parents=True)
        (self.roaming / "Tencent/WeGame/qbcore123/cache").mkdir(parents=True)
        d = self.discover()
        self.assertEqual(d["JetBrains-0"].name, "caches")
        self.assertEqual(d["Epic-0"].name, "webcache_999")
        self.assertEqual(d["WeGameWeb-0"].name, "cache")

    def test_standard_folders(self):
        paths = self.discover()
        for key in (
            "WeMeet",
            "WeMeet-log",
            "AndroidSDK",
            "OBS",
            "NvidiaDX",
            "Maven",
            "Antigravity-Cache",
        ):
            self.assertIn(key, paths)
            self.assertNotEqual(adapters.describe([key])["app"], "其他目录")
        self.assertEqual(adapters.describe(["VSCode-Code Cache"])["kind"], "代码缓存")
        self.assertEqual(adapters.describe(["WeCom-components"])["kind"], "应用组件")
        self.assertEqual(adapters.describe(["Weixin-config-1"])["evidence"], "应用配置")
        self.assertEqual(
            adapters.describe(["Downloads", "Downloads-registry"])["evidence"], "系统设置"
        )

    def test_drive_root_excluded(self):
        with patch.object(audit, "measure", side_effect=AssertionError):
            rows = audit.inventory({"AndroidSDK": Path(self.home.anchor)})
        self.assertEqual(rows[0]["status"], "root_excluded")

    def test_registry_and_personal_data(self):
        self.assertEqual(
            adapters.describe(["Videos-standard", "Videos-registry"])["evidence"], "系统设置"
        )
        self.assertEqual(adapters.describe(["HonorAI"])["kind"], "预装模型")
        self.assertIn("保留", adapters.describe(["HonorAI"])["advice"])

    def test_alias_and_nested(self):
        d = self.discover()
        cache = d["Cursor-Cache"]
        cache.mkdir(parents=True)
        (cache / "data").write_bytes(b"1234")
        rows = audit.inventory({"Cursor-Cache": cache, "alias": cache, "parent": cache.parent})
        self.assertEqual(len(rows), 2)
        self.assertEqual(sum(row["bytes"] for row in rows if not row.get("also_under")), 4)

    def test_adapters_do_not_extend_delete_rules(self):
        import cleanup

        self.assertEqual(set(cleanup.RULES), {"temp", "temp-tree", "dumps", "npm-logs"})


class Dashboard(Fixture):
    def setUp(self):
        super().setUp()
        self.out = self.home / "report.html"
        self.secret = "SECRET-ACCOUNT"
        self.attack = "</script><img src=x onerror=alert(1)>"
        self.raw = {
            "drives": {"C:\\": {"free": 20, "used": 80, "total": 100}},
            "folders": [
                dict(
                    labels=["Chrome-Profile " + self.secret + "-Cache"],
                    path="C:/" + self.secret,
                    drive="C:",
                    bytes=80,
                    files=1,
                    status="ok",
                ),
                dict(
                    labels=["QQ-standard"],
                    path=self.secret,
                    drive="C:",
                    status="link_or_offline",
                    target="D:/" + self.secret,
                ),
                dict(labels=["not-known"], path=self.secret, status="missing", drive="C:"),
                dict(
                    labels=["Intel"],
                    drive="C:",
                    path="C:/" + self.attack,
                    bytes=2,
                    files=1,
                    status="partial",
                    skipped=1,
                    also_under=self.secret,
                ),
            ],
            "profile": dict(
                path=self.secret,
                bytes=9,
                files=2,
                links=3,
                errors=1,
                hardlink_duplicates=1,
                by_directory={self.secret: 6, "Documents": 3},
                largest_files=[dict(group=self.secret, path=self.attack, bytes=6)],
            ),
            "cleanup": {
                "temp": dict(
                    enabled=True, token="SECRET-TOKEN", count=1, bytes=3, path=self.secret
                ),
                "temp-tree": dict(enabled=True, count=2, bytes=10),
            },
        }

    def render(self, detail=False):
        report.export(self.raw, self.out, detail)
        return self.out.read_text(encoding="utf8")

    def test_hidden_even_in_source(self):
        html = self.render()
        self.assertNotIn(self.secret, html)
        self.assertNotIn("SECRET-TOKEN", html)
        self.assertNotIn(self.attack, html)
        self.assertNotIn("/*REPORT_DATA*/", html)
        self.assertIn("default-src 'none'", html)
        self.assertFalse(re.search(r"<(?:script|img|link) [^>]*(?:src|href)=", html))

    def test_detail_escaped(self):
        html = self.render(True)
        self.assertIn(self.secret, html)
        self.assertNotIn(self.attack, html)
        self.assertNotIn("SECRET-TOKEN", html)
        data = json.loads(re.search('type="application/json">(.*?)</script>', html)[1])
        self.assertEqual(data["profile"]["files"][0]["name"], self.attack)
        self.assertEqual(data["rows"][1]["destination"], "D:/" + self.secret)

    def test_link_and_nested(self):
        data = report.public_data(self.raw)
        self.assertEqual(data["missing"], 1)
        self.assertTrue(data["rows"][2]["nested"])
        self.assertEqual(data["rows"][1]["target"], "D:")
        self.assertIsNone(data["rows"][1]["size"])
        self.assertEqual(data["profile"]["groups"][0]["name"], data["profile"]["files"][0]["name"])

    def test_no_overwrite(self):
        self.out.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            self.render()
        self.assertEqual(self.out.read_bytes(), b"existing")

    def test_wrong_extension(self):
        for name in ("report.exe", "report:stream.html"):
            with self.assertRaises(ValueError):
                report.export(self.raw, self.home / name)

    def test_unavailable_profile(self):
        self.raw["profile"] = {"status": "unavailable"}
        self.assertTrue(report.public_data(self.raw)["profileUnavailable"])

    def test_empty(self):
        self.raw = dict(drives={}, folders=[], cleanup={})
        self.assertIn("磁盘空间报告", self.render())

    def test_cli_report(self):
        with (
            patch.object(space, "locations", return_value={}),
            patch.object(space, "drives", return_value=[]),
            patch("cleanup.preview", return_value={}),
            patch.object(sys, "argv", ["space.py", "report", "--output", str(self.out)]),
            patch("builtins.print") as output,
        ):
            space.main()
            self.assertEqual(json.loads(output.call_args.args[0])["status"], "created")
        self.assertTrue(self.out.is_file())

    @unittest.skipUnless(shutil.which("node"), "Node.js is only needed for testing the dashboard")
    def test_javascript(self):
        self.render(True)
        subprocess.run(
            ["node", str(Path(__file__).with_name("dashboard.cjs")), str(self.out)],
            check=True,
            timeout=120,
        )


if __name__ == "__main__":
    unittest.main()
