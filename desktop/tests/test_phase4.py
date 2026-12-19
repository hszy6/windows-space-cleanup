"""Storage intent, long-term comparisons and read-only scheduled checks in disposable profiles."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_organize as fixtures  # noqa: E402

# The fixture above selects the unpacked test application's import paths.
# isort: split
import guard  # noqa: E402
import storage_plan as cli  # noqa: E402

rules = fixtures.rules
loc = fixtures.loc
engine = fixtures.engine
prefs = rules.standard


class PhaseFour(unittest.TestCase):
    fixture = fixtures.StorageRules.fixture
    setUp = fixtures.StorageRules.setUp
    make = fixtures.StorageRules.make
    run_change = fixtures.StorageRules.run_change
    survey = fixtures.StorageRules.survey
    undo = fixtures.StorageRules.undo

    def inspect(self, **kw):
        return engine.handle(dict(op="rules", rules=self.rules, **kw))

    def remember(self, **profile):
        before = self.inspect()
        request = dict(
            self.q,
            folders=[],
            keys=[],
            revision=before["revision"],
            profile={**before["profile"], **profile},
            remember=True,
        )
        preview = engine.handle(request)
        self.assertEqual(preview["count"], 0)
        self.assertIn("仅保存", preview["summary"])
        return engine.handle(request, token=preview["token"])

    def command(self, *args):
        return cli.run(cli.parser().parse_args(list(args)))

    def test_no_baseline_no_install_claim_and_no_writes(self):
        self.make(self.pip / "old")
        data = self.inspect()
        self.assertFalse(data["baseline"])
        self.assertFalse(data["events"])
        self.assertFalse(rules.history_file().exists())
        self.assertFalse(list(self.target.iterdir()))

    def test_compare_new_location_and_reset(self):
        self.run_change("downloads")
        self.current = self.download
        self.make(self.pip / "cache")
        self.assertEqual(self.inspect()["events"], {"new": 1, "reset": 1})
        self.assertEqual(self.survey()["downloads"]["event"], "reset")
        self.assertEqual(self.survey()["pip"]["event"], "new")
        self.run_change("pip", "downloads")
        self.assertEqual(self.inspect()["events"], {})
        self.undo()
        self.assertEqual(self.current, self.download)
        self.assertEqual(self.survey()["pip"]["event"], "new")

    def test_user_already_following_rules_then_reset(self):
        p = Path(self.rules["downloads"])
        p.mkdir()
        self.current = p
        self.remember()
        self.current = self.download
        self.assertEqual(self.survey()["downloads"]["event"], "reset")

    def test_missing_managed_item_is_review_only(self):
        self.make(self.profile, "{}")
        self.run_change("chrome-Default")
        self.profile.unlink()
        self.profile.parent.rmdir()
        self.assertEqual(self.inspect()["events"], {"missing": 1})
        with self.assertRaises(ValueError):
            self.run_change("chrome-Default")

    def test_reset_cache_reconnects_without_overwriting_or_merging(self):
        old = self.make(self.pip / "a", "first")
        self.run_change("pip")
        active = self.target / "Cache/pip/a"
        self.make(active, "active")
        self.make(old, "old")
        loc.persist_env("PIP_CACHE_DIR", None)
        row = self.survey()["pip"]
        self.assertTrue(row["reconnect"])
        self.assertEqual(row["event"], "reset")
        self.assertEqual(self.run_change("pip")["bytes"], 0)
        self.assertEqual((old.read_text(), active.read_text()), ("old", "active"))
        self.undo()
        self.assertIsNone(loc.reg_value(loc.winreg.HKEY_CURRENT_USER, self.key, "PIP_CACHE_DIR"))

    def test_replaced_cache_stays_blocked(self):
        self.make(self.pip / "a")
        self.run_change("pip")
        loc.persist_env("PIP_CACHE_DIR", None)
        dst = self.target / "Cache/pip"
        dst.rename(self.target / "moved")
        self.make(dst / "foreign")
        self.assertEqual(self.survey()["pip"]["status"], "conflict")
        with self.assertRaises(ValueError):
            self.run_change("pip")

    def test_existing_app_in_different_profile(self):
        self.make(self.profile, "{}")
        self.remember()
        self.make(self.profile.parent.parent / "Profile 2/Preferences", "{}")
        self.assertEqual(self.survey()["chrome-Profile 2"]["event"], "new")
        self.assertFalse(self.survey()["chrome-Default"]["event"])

    def test_family_skip_holds_for_future_profiles_and_undo(self):
        self.remember(protect=["wechat"], mute=["chrome"])
        for folder in ["xwechat_files/wxid_a/msg/file", "WeChat Files/wxid_b/FileStorage/File"]:
            self.make(self.docs / folder / "a.txt")
        self.make(self.profile, "{}")
        rows = self.survey()
        for key in [k for k in rows if k.startswith(("wechat-", "legacy-", "chrome-"))]:
            self.assertIn(rows[key]["skip"], ("protect", "mute"))
            with self.assertRaisesRegex(ValueError, "excluded app"):
                self.run_change(key)
        self.assertFalse(self.inspect()["events"])
        self.undo()
        self.assertFalse(self.survey()["chrome-Default"]["skip"])

    def test_protection_with_mute_precedence(self):
        self.remember(protect=["pip"], mute=["pip"])
        self.make(self.pip / "file")
        self.assertEqual(self.survey()["pip"]["skip"], "protect")
        self.remember(mute=[])
        with self.assertRaisesRegex(ValueError, "Protected"):
            self.run_change("pip")

    def test_reject_scope_bypass_and_unknown_profile_fields(self):
        self.remember(groups=["cache"])
        self.assertEqual(self.survey()["downloads"]["skip"], "scope")
        with self.assertRaisesRegex(ValueError, "chosen scope"):
            self.run_change()
        with self.assertRaisesRegex(ValueError, "excluded app"):
            engine.handle(dict(self.q, keys=["downloads"], folders=[]))
        for profile in (
            {"protect": []},
            dict(groups=[], mute=[], protect=["unknown"]),
            dict(groups=["cache", "cache"], protect=[], mute=[]),
            dict(groups=[], mute=[], protect=[], execute=True),
        ):
            with self.assertRaises(ValueError):
                self.inspect(profile=profile)

    def test_old_preview_does_not_clear_new_preferences(self):
        d = self.inspect()
        q = dict(self.q, profile=d["profile"], revision=d["revision"], keys=["downloads"])
        old = engine.handle(q)
        self.remember(protect=["downloads"])
        with self.assertRaisesRegex(ValueError, "Preferences changed"):
            engine.handle(q, token=old["token"])
        self.assertEqual(self.download, self.current)

    def test_profile_change_requires_new_preview(self):
        d = self.inspect()
        q = dict(self.q, profile=d["profile"], revision=d["revision"], keys=["downloads"])
        old = engine.handle(q)
        q["profile"]["protect"].append("qq")
        with self.assertRaisesRegex(ValueError, "Preview changed"):
            engine.handle(q, token=old["token"])
        self.assertFalse(rules.history()["stack"])

    def test_legacy_history_and_undo(self):
        self.run_change("downloads")
        data = rules.history()
        for k in ("profile", "previous_profile", "seen", "matched"):
            del data["stack"][0][k]
        rules.operations.save(rules.history_file(), data)
        self.assertFalse(self.inspect()["baseline"])
        self.remember(protect=["wechat"])
        self.undo()
        self.assertFalse(self.inspect()["profile"]["protect"])
        self.undo()
        self.assertEqual(self.current, self.download)

    def test_multi_turn_sentence(self):
        raw = "我是程序员，项目和开发缓存全部放到 D 盘，微信不要动，AI 模型放在 E 盘。"
        profile, dirs = prefs.sentence(raw, self.inspect()["profile"], self.rules, rules.ROOTS)
        self.assertEqual(dirs["models"], r"E:\AI\Models")
        self.assertEqual(dirs["cache"], r"D:\Cache")
        self.assertEqual(dirs["projects"], r"D:\Projects")
        self.assertIn("models", profile["groups"])
        updated, dirs2 = prefs.sentence(
            "Chrome 不再提醒，模型改到 F 盘", profile, dirs, rules.ROOTS
        )
        self.assertEqual(updated["mute"], ["chrome"])
        self.assertEqual(updated["protect"], ["wechat"])
        self.assertEqual(dirs2["models"], r"F:\AI\Models")
        self.assertEqual(dirs2["projects"], dirs["projects"])
        self.assertEqual(dirs["models"], r"E:\AI\Models")

    def test_sentence_uses_only_an_explicit_grammar(self):
        profile = self.inspect()["profile"]
        for raw in (
            "项目放D盘，顺便删除原件",
            "项目放D盘，项目放E盘",
            "不动微信，保护陌生软件",
            "只处理项目，模型放D盘",
            "我是程序员，我是创作者",
            "自动整理所有东西",
            "微信不要动，改微信到E盘",
            "缓存放Ｄ盘",
            "模型放D盘，自动开启定时任务",
            "不动微信，别管其他",
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                prefs.sentence(raw, profile, self.rules, rules.ROOTS)
        self.assertFalse(rules.history_file().exists())

    def test_desktop_sentence_and_profile(self):
        d = self.inspect(sentence="只处理项目和缓存，保护微信、QQ和企业微信，忽略 Edge")
        self.assertEqual(d["profile"]["protect"], ["qq", "wechat", "wecom"])
        self.assertEqual(d["profile"]["mute"], ["edge"])
        self.assertEqual(d["profile"]["groups"], ["cache", "projects"])
        self.assertFalse(rules.history_file().exists())

    def test_named_locations_restrict_default_selection(self):
        data = self.inspect(sentence=f"项目和缓存放 {self.target.drive[0]} 盘，微信不动")
        self.assertEqual(data["focus"], ["projects", "cache"])
        self.assertEqual(data["profile"]["protect"], ["wechat"])
        self.assertFalse(rules.history_file().exists())
        self.assertFalse(list(self.target.iterdir()))

    def test_sentence_respects_saved_scope(self):
        self.remember(groups=["downloads"])
        with self.assertRaisesRegex(ValueError, "Unrecognized"):
            self.inspect(sentence=f"缓存放{self.target.drive[0]}盘")
        self.assertEqual(self.inspect()["profile"]["groups"], ["downloads"])

    def test_muted_managed_settings_do_not_raise_alerts(self):
        self.run_change("downloads")
        self.remember(mute=["downloads"])
        self.current = self.download
        self.assertEqual(rules.startup(engine.preferences.defaults())["changed"], 0)
        self.assertEqual(self.inspect()["events"], {})
        with patch.object(guard.monitoring, "powershell") as ps:
            self.assertEqual(guard.daily()["count"], 0)
            ps.assert_not_called()

    def test_recommend_does_not_expand_explicit_scope(self):
        self.remember()
        self.make(self.pip / "keep")
        result = self.command(
            "plan", "--recommend", "--set", "downloads=" + self.rules["downloads"]
        )
        self.assertEqual(result["count"], 1)
        self.assertNotIn("pip", result["summary"])
        self.assertTrue((self.pip / "keep").exists())

    def test_skill_recommends_only_suitable_automatic_items(self):
        self.remember()
        self.make(self.pip / "a")
        self.make(self.docs / "Tencent Files/123456/FileRecv/a.txt")
        self.make(self.home / "source/repos/Demo/Demo.sln")
        self.media["pictures"].mkdir()
        result = self.command("plan", "--recommend", "--protect", "downloads")
        self.assertEqual(result["status"], "preview")
        self.assertEqual(result["count"], 1)
        self.assertTrue(
            all(
                x["opt_in"]
                for x in result["review"]["locations"]
                if x["app"] in ("qq", "visualstudio", "pictures")
            )
        )
        self.assertNotIn("123456", json.dumps(result))
        self.assertNotIn("Demo.sln", json.dumps(result))
        self.assertFalse((self.target / "Cache").exists())

    def test_skill_preview_confirm_and_revert(self):
        self.remember()
        cmd = [
            "plan",
            "--only",
            "downloads",
            "--set",
            "downloads=" + str(self.target / "Saved"),
            "--protect",
            "wechat",
        ]
        preview = self.command(*cmd)
        self.assertEqual(self.current, self.download)
        self.assertFalse((self.target / "Saved").exists())
        receipt = self.command(*cmd, "--apply", preview["token"])
        self.assertEqual(self.current, self.target / "Saved")
        self.assertIn("wechat", self.inspect()["profile"]["protect"])
        undo = ["undo", receipt["batch"]]
        prev = self.command(*undo)
        self.command(*undo, "--apply", prev["token"])
        self.assertEqual(self.current, self.download)
        self.assertNotIn("wechat", self.inspect()["profile"]["protect"])

    def test_skill_mute_alone_never_edits_software(self):
        self.remember(protect=["wechat"])
        self.make(self.pip / "abc")
        d = self.command("plan", "--ignore", "pip")
        self.assertEqual(d["count"], 0)
        self.assertNotIn("重启", d["summary"])
        self.command("plan", "--ignore", "pip", "--apply", d["token"])
        current = self.command("check")
        self.assertEqual(current["profile"]["mute"], ["pip"])
        self.assertEqual(current["profile"]["protect"], ["wechat"])
        self.assertEqual(self.current, self.download)
        self.assertFalse(list(self.target.iterdir()))

    def test_skill_invalid_requests_are_read_only(self):
        self.remember()
        for args in [
            ["--set", "cache=X", "--set", "cache=Y"],
            ["--set", "temp=relative"],
            ["--protect", "wechat", "--unprotect", "wechat"],
            ["--only", "cache", "--set", "models=D:"],
            ["--set", "cache=" + self.rules["models"]],
            ["--set", "downloads=" + str(self.download)],
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.command("plan", *args)
        self.assertEqual(len(rules.history()["stack"]), 1)
        self.assertFalse(list(self.target.iterdir()))

    def test_check_redacts_paths_and_preserves_unselected_project(self):
        self.make(self.home / "Projects/PrivateName/project.sln")
        self.remember()
        self.assertNotIn("PrivateName", rules.history_file().read_text())
        d = self.command("check")
        encoded = json.dumps(d)
        self.assertNotIn("PrivateName", encoded)
        self.assertNotIn(str(self.home), encoded)
        self.assertFalse(d["events"])

    def test_daily_deduplicates_and_never_applies(self):
        self.remember()
        history = rules.history_file().read_bytes()
        p = self.make(self.pip / "a")
        with (
            patch.object(guard.monitoring, "powershell") as notify,
            patch.object(rules, "execute", side_effect=AssertionError()),
        ):
            self.assertEqual(guard.daily()["count"], 1)
            self.assertTrue(guard.daily()["sent"])
            notify.assert_called_once()
            self.assertNotIn("pip", notify.call_args.kwargs["WSC_MESSAGE"])
            p.unlink()
            self.pip.rmdir()
            self.assertEqual(guard.daily()["count"], 0)
            self.make(self.pip / "other")
            guard.daily()
            self.assertEqual(notify.call_count, 2)
        self.assertFalse(list(self.target.iterdir()))
        self.assertEqual(history, rules.history_file().read_bytes())
        record = (rules.operations.home() / guard.LAST).read_text()
        self.assertNotIn("pip", record)
        self.assertNotIn(str(self.home), record)

    def test_daily_respects_preferences(self):
        self.remember(protect=["pip"], mute=["chrome"])
        self.make(self.profile, "{}")
        self.make(self.pip / "a")
        with patch.object(guard.monitoring, "powershell") as notify:
            self.assertEqual(guard.daily()["count"], 0)
            notify.assert_not_called()

    def test_failed_notification_retries(self):
        self.remember()
        self.make(self.pip / "a")
        with patch.object(guard.monitoring, "powershell", side_effect=[OSError(), ""]) as notify:
            self.assertFalse(guard.daily()["sent"])
            self.assertTrue(guard.daily()["sent"])
            self.assertEqual(notify.call_count, 2)

    def test_daily_interrupted_batch_and_missing_drive(self):
        self.remember()
        with (
            patch.object(guard.monitoring, "powershell"),
            patch.object(rules, "choices", return_value=[]),
        ):
            self.assertEqual(guard.daily()["status"], "unavailable")
            db = rules.history()
            db["stack"][-1]["status"] = "switching"
            rules.operations.save(rules.history_file(), db)
            self.assertEqual(guard.daily()["status"], "interrupted")

    def test_watch_uses_dedicated_read_only_command(self):
        self.remember()
        with patch.object(
            guard.monitoring, "powershell", return_value='{"status":"preview","xml":"ignored"}'
        ) as ps:
            for verb in ("preview", "install", "status", "pause", "resume", "uninstall"):
                result = engine.handle(dict(op="storage-watch", verb=verb, at="18:15"))
                self.assertNotIn("xml", result)
                kw = ps.call_args.kwargs
                self.assertEqual(kw["WSC_MODE"], "storage")
                self.assertEqual(kw["WSC_OP"], verb)
                self.assertIn("guard.py", kw["WSC_ARGS"])
                self.assertTrue(kw["WSC_ARGS"].endswith("--daily"))
                self.assertNotIn("--apply", kw["WSC_ARGS"])
                self.assertEqual(kw["WSC_AT"], "18:15")
            with self.assertRaises(ValueError):
                guard.schedule("install", "24:00")
            with self.assertRaises(ValueError):
                guard.schedule("apply")

    def test_no_schedule_without_confirmed_rules(self):
        with patch.object(guard.monitoring, "powershell") as ps:
            with self.assertRaises(ValueError):
                guard.schedule("install")
            ps.assert_not_called()
        with patch.object(guard.monitoring, "powershell") as ps:
            self.assertEqual(guard.daily()["status"], "unconfigured")
            ps.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
