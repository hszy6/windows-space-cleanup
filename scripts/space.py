"""Windows 10/11, Python 3.10+. No external packages."""

import argparse
import ctypes
import json
import os
import shutil
import winreg
from pathlib import Path

# The scheduler starts Python in isolated mode without the script directory.
if __name__ == "__main__":
    import sys

    if sys.flags.isolated:
        sys.path.insert(0, str(Path(__file__).resolve().parent))

from adapters import describe, discover
from audit import extra_locations, inventory, measure, plain

SHELL = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
DOWNLOAD = "{374DE290-123F-4565-9164-39C4925E467B}"


def setting(key, name, fallback):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            value = winreg.QueryValueEx(handle, name)[0]
        return Path(os.path.expandvars(value))
    except (OSError, TypeError):
        return fallback


def locations(exclude=()):
    from preferences import excluded

    home = Path.home()
    local = Path(os.environ["LOCALAPPDATA"])
    roaming = Path(os.environ["APPDATA"])
    docs = setting(SHELL, "Personal", home / "Documents")
    paths = {
        "Downloads": setting(SHELL, DOWNLOAD, home / "Downloads"),
        "Desktop": setting(SHELL, "Desktop", home / "Desktop"),
        "QQ-standard": docs / "Tencent Files",
        "WeCom-standard": docs / "WXWork",
        "WeChat-standard": docs / "WeChat Files",
        "Weixin-standard": docs / "xwechat_files",
        "Weixin-components": roaming / "Tencent/xwechat",
        "WeCom-components": roaming / "Tencent/WXWork",
        "LocalTemp": local / "Temp",
        "UserTemp": Path(os.environ.get("TEMP", local / "Temp")),
        "Chrome-default": local / "Google/Chrome/User Data/Default/Cache",
        "Edge-default": local / "Microsoft/Edge/User Data/Default/Cache",
        "Codex": Path(os.environ.get("CODEX_HOME", home / ".codex")),
        "Codex-work": docs / "Codex",
        "Codex-runtime": home / ".cache/codex-runtimes",
        "Docker": local / "Docker",
        "WSL-standard": local / "wsl",
        "npm-standard": local / "npm-cache",
        "pip": Path(os.getenv("PIP_CACHE_DIR", local / "pip/Cache")),
        "uv": Path(os.getenv("UV_CACHE_DIR", local / "uv/cache")),
        "Ollama": Path(os.getenv("OLLAMA_MODELS", home / ".ollama/models")),
        "HF": Path(os.getenv("HF_HOME", home / ".cache/huggingface")),
        "Torch": Path(os.getenv("TORCH_HOME", home / ".cache/torch")),
    }
    config = roaming / "Tencent/xwechat/config"
    try:
        if not excluded(config, exclude) and plain(config):
            for i, ini in enumerate(config.glob("*.ini")):
                if excluded(ini, exclude) or not plain(ini) or ini.stat().st_size > 2048:
                    continue
                try:
                    base = Path(ini.read_text(encoding="utf-8-sig").strip())
                    if base.is_absolute() and len(base.drive) == 2 and ".." not in base.parts:
                        data = (
                            base if base.name.lower() == "xwechat_files" else base / "xwechat_files"
                        )
                        if data not in paths.values():
                            paths[f"Weixin-config-{i}"] = data
                except (OSError, ValueError):
                    continue
    except OSError:
        pass
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Lxss"
        ) as key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                with winreg.OpenKey(key, winreg.EnumKey(key, i)) as sub:
                    paths[f"WSL-{i}"] = Path(winreg.QueryValueEx(sub, "BasePath")[0])
    except OSError:
        pass
    for key, name in (
        ("Downloads", DOWNLOAD),
        ("Desktop", "Desktop"),
        ("Music", "My Music"),
        ("Pictures", "My Pictures"),
        ("Videos", "My Video"),
    ):
        configured = setting(SHELL, name, None)
        if configured and configured.is_absolute() and configured != Path(configured.anchor):
            paths[key + "-registry"] = configured
    paths.update(extra_locations(exclude))
    paths.update(discover(home, local, roaming, exclude))
    # QQ NT may override the default Documents location.
    public = Path(os.getenv("PUBLIC", "")) / "Documents/Tencent/QQ/UserDataInfo.ini"
    try:
        if not excluded(public, exclude) and plain(public) and public.stat().st_size < 16384:
            raw = public.read_bytes()
            for codec in ("utf-8-sig", "mbcs", "utf-16"):
                try:
                    text = raw.decode(codec)
                except UnicodeError:
                    continue
                for line in text.splitlines():
                    key, _, value = line.partition("=")
                    if key.strip().lower() == "userdatasavepath" and value:
                        candidate = Path(os.path.expandvars(value.strip()))
                        if candidate.is_absolute() and candidate != Path(candidate.anchor):
                            paths["QQ-config"] = candidate
                if "QQ-config" in paths:
                    break
    except (OSError, ValueError):
        pass
    return paths


def drives():
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        root = letter + ":\\"
        if ctypes.windll.kernel32.GetDriveTypeW(root) == 3:
            try:
                yield root, shutil.disk_usage(root)._asdict()
            except OSError:
                continue


def main():
    import cleanup
    import preferences
    import specialists
    import vault
    from migration import Migration

    parser = argparse.ArgumentParser(description="Windows space audit, cleanup and migration")
    parser.add_argument("--delete-approved-temp", help="Apply an approved top-level Temp preview")
    parser.add_argument(
        "--config", type=Path, help="Explicit local JSON preferences (before action)"
    )
    actions = parser.add_subparsers(dest="action")
    settings = actions.add_parser("config")
    settings.add_argument("operation", choices=("init", "show"))
    actions.add_parser("batches")
    for verb in ("restore", "purge"):
        cmd = actions.add_parser(verb)
        cmd.add_argument("batch")
        cmd.add_argument("--apply", metavar="TOKEN")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--deep", action="store_true", help="Scan the current user profile once")
    common.add_argument("--top", type=int, choices=range(1, 101), metavar="1-100", default=None)
    common.add_argument(
        "--show-paths", action="store_true", help="Include private large-file paths"
    )
    common.add_argument(
        "--record", action="store_true", help="Persist today's local disk measurements"
    )
    common.add_argument("--days", type=int, choices=range(1, 91), default=None, metavar="1-90")
    common.add_argument(
        "--warn-free",
        type=int,
        choices=range(1, 51),
        default=None,
        metavar="1-50",
        help="Free space warning percent",
    )
    common.add_argument(
        "--duplicates",
        action="append",
        type=Path,
        metavar="FOLDER",
        help="Read-only duplicate scan, repeat for more folders",
    )
    common.add_argument(
        "--min-mib", type=int, default=None, help="Minimum duplicate file size in MiB"
    )
    common.add_argument(
        "--projects",
        action="append",
        type=Path,
        metavar="DIR",
        help="Inspect project outputs without deleting files",
    )
    common.add_argument("--ai", action="store_true", help="Analyze local AI tools")
    common.add_argument("--stale-days", type=int, help="Flag old source timestamps")
    actions.add_parser("scan", parents=[common])
    baseline = actions.add_parser("snapshot")
    baseline.add_argument("--output", type=Path, required=True)
    monitor = actions.add_parser("monitor")
    monitor.add_argument(
        "operation", choices=("preview", "install", "status", "pause", "resume", "uninstall", "run")
    )
    monitor.add_argument("--at", default="09:00")

    monitor.add_argument("--backup-reminder", action="store_true")
    output = actions.add_parser(
        "report", parents=[common], help="Create an offline HTML, CSV or Excel report"
    )
    output.add_argument("--output", type=Path, required=True, metavar="FILE.{html,csv,xlsx}")
    output.add_argument("--tree", type=Path, help="Map one local directory or fixed drive")
    output.add_argument("--compare", type=Path, help="Compare with an earlier snapshot")
    clean = actions.add_parser("clean")
    clean.add_argument("group", choices=cleanup.ALL)
    clean.add_argument(
        "--permanent",
        action="store_true",
        help="Use irreversible legacy rules; requires a separate preview",
    )
    clean.add_argument("--details", action="store_true")
    clean.add_argument("--apply", metavar="TOKEN")
    for verb in ("move", "rollback", "release", "recover"):
        action = actions.add_parser(verb)
        action.add_argument("source", type=Path)
        action.add_argument("destination", type=Path)
        action.add_argument("--apply", metavar="TOKEN")
    args = parser.parse_args()
    if args.delete_approved_temp is not None and args.action:
        parser.error("Only one action per invocation")
    if args.action == "monitor" and args.operation in ("status", "pause", "uninstall"):
        import monitoring

        print(json.dumps(monitoring.schedule(args)))
        return
    cfg = preferences.load(args.config, init=args.action == "config" and args.operation == "init")
    if args.action == "config":
        print(json.dumps(dict(file=str(args.config or preferences.default_path()), settings=cfg)))
        return
    for key in preferences.LIMITS:
        if getattr(args, key, None) is None:
            setattr(args, key, cfg[key])
    if not 1 <= args.stale_days <= 3650:
        parser.error("--stale-days must be between 1 and 3650")
    exclude = [*cfg["exclude"], cfg["quarantine_dir"]]
    if getattr(args, "min_mib", 1) < 1:
        parser.error("--min-mib must be at least 1")
    if args.action == "report" and (
        args.output.exists()
        or args.output.suffix.lower() not in (".html", ".csv", ".xlsx")
        or not args.output.parent.is_dir()
    ):
        parser.error("Choose a new HTML, CSV or XLSX file in an existing directory")
    if args.delete_approved_temp is not None:
        report = cleanup.clean("temp", args.delete_approved_temp, cfg)
    elif args.action == "monitor" and args.operation != "run":
        import monitoring

        report = monitoring.schedule(args)
    elif args.action == "clean":
        if args.apply is not None and args.details:
            parser.error("--details is for preview only")
        if args.permanent:
            if args.group not in cleanup.RULES:
                parser.error("Only quarantine is available for this group")
            report = (
                cleanup.clean(args.group, args.apply, cfg)
                if args.apply is not None
                else cleanup.preview(args.group, args.details, cfg)
            )
            report.update(action="permanent", risk="high")
        else:
            report = vault.quarantine(args.group, cfg, args.apply, args.details)
            report["risk"] = "medium" if args.group in ("dumps", "temp-tree") else "low"
    elif args.action == "batches":
        report = vault.batches(cfg)
    elif args.action in ("restore", "purge"):
        report = vault.manage(args.action, args.batch, cfg, args.apply)
    elif args.action in ("move", "rollback", "release", "recover"):
        migration = Migration(args.source, args.destination)
        for path in (
            migration.src,
            migration.dst,
            migration.old,
            migration.pending,
            migration.state,
            migration.src.with_name(migration.src.name + ".wsc-restored"),
        ):
            if preferences.excluded(path, exclude, True) or preferences.protected(path):
                raise ValueError("Migration overlaps a protected location")
        report = migration.run(args.action, args.apply)
        report["risk"] = "high"
    else:
        folders = inventory(locations(exclude), exclude=exclude)
        for folder in folders:
            folder.update(describe(folder["labels"]))
            folder["risk"] = specialists.risk(folder)
            if "bytes" in folder and folder["kind"] in (
                "工具链",
                "扩展",
                "混合数据",
                "预装模型",
                "离线内容",
                "运行数据",
                "虚拟设备",
            ):
                folder["review"] = "app_specific_only"
        processes = {}
        plans = {}
        for group in cleanup.ALL:
            plan = cleanup.preview(group, cfg=cfg, processes=processes)
            # A scan never supplies an actionable permanent deletion token.
            plan.pop("token", None)
            plan.pop("expires", None)
            plan.update(
                risk="medium" if group in ("dumps", "temp-tree") else "low", action="preview_only"
            )
            plans[group] = plan
        report = dict(
            drives=dict(drives()),
            folders=folders,
            temp_preview=plans["temp"],
            cleanup=plans,
            units="logical_bytes",
        )
        if args.action == "snapshot":
            from views import snapshot

            print(json.dumps(snapshot(report, args.output)))
            return
        if args.action == "monitor":
            import monitoring

            print(json.dumps(monitoring.run(report, cfg, args.backup_reminder)))
            return
        project_roots = getattr(args, "projects", None) or cfg["projects"]
        if project_roots:
            report["projects"] = specialists.projects(
                project_roots, exclude, args.stale_days, getattr(args, "show_paths", False)
            )
        if getattr(args, "ai", False):
            report["ai"] = specialists.ai(exclude, args.show_paths)
        deep = getattr(args, "deep", False)
        root = getattr(args, "tree", None)
        if root or deep:
            root = root.absolute() if root else Path.home()
            mapped = measure(
                root,
                args.top if deep and root == Path.home() else 0,
                args.show_paths,
                exclude=exclude,
                tree=args.action == "report",
            )
            if "tree" in mapped:
                report["tree"] = mapped
            elif getattr(args, "tree", None):
                raise ValueError("Tree root unavailable, redirected or excluded")
            if deep:
                report["profile"] = (
                    mapped
                    if root == Path.home()
                    else measure(Path.home(), args.top, args.show_paths, exclude=exclude)
                )
        if getattr(args, "compare", None):
            from views import compare

            report["comparison"] = compare(report, args.compare)
        if getattr(args, "duplicates", None):
            from duplicates import find

            report["duplicates"] = find(
                args.duplicates, args.min_mib * 1024**2, args.top, args.show_paths, exclude=exclude
            )
        from trends import history

        report["history"] = history(
            report,
            getattr(args, "record", False),
            getattr(args, "days", 30),
            getattr(args, "warn_free", 10),
        )
        if args.action == "report":
            from report import export

            report = export(report, args.output, args.show_paths)
    print(json.dumps(report, ensure_ascii=True))


if __name__ == "__main__":
    import subprocess
    import sys

    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(
            json.dumps(dict(error=str(exc), status="stopped", inspect_paths_before_retry=True)),
            file=sys.stderr,
        )
        sys.exit(2)
