"""Windows 10/11, Python 3.10+. No external packages."""

import argparse
import ctypes
import json
import os
import shutil
import sys
import winreg
from pathlib import Path

# The scheduler starts Python in isolated mode without the script directory.
if __name__ == "__main__":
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


def chat_locations(exclude=()):
    """Read optional messenger path hints without scanning other applications."""
    from preferences import excluded

    paths = {}
    roaming = Path(os.environ["APPDATA"])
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


def locations(exclude=()):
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
    for key, candidate in chat_locations(exclude).items():
        if key == "QQ-config" or candidate not in paths.values():
            paths[key] = candidate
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
    return paths


def drives():
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        root = letter + ":\\"
        if ctypes.windll.kernel32.GetDriveTypeW(root) == 3:
            try:
                yield root, shutil.disk_usage(root)._asdict()
            except OSError:
                continue


class ExactParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **dict(kwargs, allow_abbrev=False))


def main():
    import cleanup
    import operations
    import preferences
    import scanning

    parser = ExactParser(description="Windows space audit, cleanup and migration")
    parser.add_argument("--delete-approved-temp", help="Apply an approved top-level Temp preview")
    parser.add_argument(
        "--config", type=Path, help="Explicit local JSON preferences (before action)"
    )
    actions = parser.add_subparsers(dest="action")
    import goals

    goals.register(actions)
    check = actions.add_parser(
        "checkup", help="Read-only drive, storage and project-location review"
    )
    check.add_argument("--source-drive", default="C:")
    check.add_argument("--destination-drive", action="append", default=[])
    check.add_argument("--protect", action="append", choices=goals.PROTECT, default=[])
    check.add_argument("--protect-path", action="append", default=[])
    check.add_argument("--output", type=Path, help="New private local HTML report with exact paths")
    check.add_argument("--progress", action="store_true")
    check.add_argument("--cancel-file", type=Path)
    settings = actions.add_parser("config")
    settings.add_argument("operation", choices=("init", "show"))
    actions.add_parser("batches", help="List quarantine capacity, age and interrupted batches")
    actions.add_parser("doctor", help="Read-only environment and state diagnostics")
    actions.add_parser(
        "verify", help="Verify quarantine and original content without changes"
    ).add_argument("batch")
    operations_parser = actions.add_parser("operations", help="Show recent data change attempts")
    operations_parser.add_argument(
        "--limit", type=int, default=50, choices=range(1, 501), metavar="1-500"
    )
    for verb in ("restore", "purge", "repair"):
        cmd = actions.add_parser(verb)
        cmd.add_argument("batch")
        cmd.add_argument("--apply", metavar="TOKEN")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--progress", action="store_true", help="Stream counters as JSON to stderr")
    common.add_argument("--cancel-file", type=Path, help="Cancel when this local marker exists")
    common.add_argument(
        "--workers",
        type=int,
        choices=range(1, 5),
        default=1,
        help="Concurrent software inventories (default 1)",
    )
    common.add_argument(
        "--incremental",
        action="store_true",
        help="Save metadata fingerprints for estimated repeat scans",
    )
    common.add_argument(
        "--quick", action="store_true", help="Disk summary only, skip software inventories"
    )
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
    plan = actions.add_parser("plan", help="Compare three read-only space strategies")
    for command in (plan, output):
        command.add_argument("--source-drive")
        command.add_argument("--destination-drive")
        command.add_argument("--goal-gib", type=float)
        command.add_argument("--strategy", choices=("conservative", "balanced", "deep"))
    output.add_argument("--lang", choices=("zh", "en"), default="zh")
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
    for verb in ("move", "rollback", "release", "recover", "resume"):
        action = actions.add_parser(verb)
        action.add_argument("source", type=Path)
        action.add_argument("destination", type=Path)
        action.add_argument("--apply", metavar="TOKEN")
    for option in ("--apply", "--delete-approved-temp", "--permanent", "--config"):
        if sum(arg.partition("=")[0] == option for arg in sys.argv[1:]) > 1:
            parser.error("Duplicate operation argument")
    args = parser.parse_args()
    if getattr(args, "cancel_file", None):
        args.cancel_file = preferences.valid_path(str(args.cancel_file.absolute()))
        if not plain(args.cancel_file.parent):
            parser.error("Choose a local cancellation marker under a regular folder")
    if args.delete_approved_temp is not None and args.action:
        parser.error("Only one action per invocation")
    if args.action == "monitor" and args.operation in ("status", "pause", "uninstall"):
        import monitoring

        print(json.dumps(monitoring.schedule(args)))
        return
    if args.action == "doctor":
        print(json.dumps(operations.doctor(args.config)))
        return
    if args.action == "operations":
        print(json.dumps(dict(operations=operations.history(args.limit))))
        return
    cfg = preferences.load(args.config, init=args.action == "config" and args.operation == "init")
    if args.action == "checkup":
        import checkup

        spec = dict(
            source=args.source_drive,
            mode="routine",
            allowed=args.destination_drive,
            protect=args.protect,
            exclude=args.protect_path,
        )
        with scanning.session(progress=args.progress, cancel_file=args.cancel_file):
            _, data = checkup.run(spec, cfg, private=bool(args.output))
        if args.output:
            import checkup_report

            checkup_report.save(args.output, data)
        print(json.dumps(checkup.compact(data)))
        return
    if args.action in ("goal", "goal-step", "holds", "unstage"):
        print(json.dumps(goals.cli(args, cfg)))
        return
    if args.action == "config":
        print(json.dumps(dict(file=str(args.config or preferences.default_path()), settings=cfg)))
        return
    for key in preferences.LIMITS:
        if getattr(args, key, None) is None:
            setattr(args, key, cfg[key])
    if not 1 <= args.stale_days <= 3650:
        parser.error("--stale-days must be between 1 and 3650")
    exclude = [*cfg["exclude"], cfg["quarantine_dir"], str(operations.home())]
    if getattr(args, "min_mib", 1) < 1:
        parser.error("--min-mib must be at least 1")
    if args.action == "report" and (
        args.output.exists()
        or args.output.suffix.lower() not in (".html", ".csv", ".xlsx")
        or not args.output.parent.is_dir()
    ):
        parser.error("Choose a new HTML, CSV or XLSX file in an existing directory")
    if (
        args.action in ("plan", "report")
        and args.goal_gib is not None
        and not 0 < args.goal_gib < 2**34
    ):
        parser.error("Supply a finite positive target in GiB")
    if getattr(args, "quick", False) and (
        getattr(args, "goal_gib", None) is not None
        or getattr(args, "destination_drive", None)
        or getattr(args, "source_drive", None)
        or getattr(args, "strategy", None)
        or args.deep
        or args.projects
        or args.ai
        or args.duplicates
        or args.incremental
        or args.record
        or getattr(args, "tree", None)
        or getattr(args, "compare", None)
    ):
        parser.error("Quick summary cannot be combined with detailed scans or recording")
    if getattr(args, "incremental", False) and args.record:
        parser.error("Use a fresh scan for recorded history")
    if getattr(args, "apply", None) is not None or args.delete_approved_temp is not None:
        action = args.action or "permanent"
        if action == "clean":
            action = "permanent" if args.permanent else "quarantine"
        with operations.transaction(action, getattr(args, "group", None)) as result:
            report = dispatch(args, cfg, exclude, parser)
            result.update(report)
    elif args.action == "monitor" and args.operation == "run":
        with operations.exclusive():
            report = dispatch(args, cfg, exclude, parser)
    elif args.action in ("scan", "report"):
        from contextlib import nullcontext

        with operations.exclusive() if args.incremental or args.record else nullcontext():
            with scanning.session(
                progress=args.progress,
                cancel_file=args.cancel_file,
                incremental=args.incremental,
                workers=args.workers,
            ):
                report = dispatch(args, cfg, exclude, parser)
    else:
        report = dispatch(args, cfg, exclude, parser)
    print(json.dumps(report, ensure_ascii=True))


def dispatch(args, cfg, exclude, parser):
    import cleanup
    import preferences
    import scanning
    import specialists
    import vault
    from migration import Migration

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
    elif args.action == "verify":
        report = vault.verify(args.batch, cfg)
    elif args.action == "repair":
        report = vault.repair(args.batch, cfg, args.apply)
    elif args.action in ("restore", "purge"):
        report = vault.manage(args.action, args.batch, cfg, args.apply)
    elif args.action in ("move", "rollback", "release", "recover", "resume"):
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
        quick = getattr(args, "quick", False)
        folders = [] if quick else inventory(locations(exclude), exclude=exclude)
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
        for group in [] if quick else cleanup.ALL:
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
            temp_preview=plans.get("temp", {}),
            cleanup=plans,
            units="logical_bytes",
        )
        if args.action == "snapshot":
            from views import snapshot

            return snapshot(report, args.output)
        if scanning.active:
            report["performance"] = scanning.active.stats
        if not quick:
            try:
                report["quarantine"] = vault.batches(cfg)["summary"]
            except (OSError, ValueError):
                report["quarantine"] = dict(unavailable=True)
        if args.action == "monitor":
            import monitoring

            return monitoring.run(report, cfg, args.backup_reminder)
        project_roots = getattr(args, "projects", None) or cfg["projects"]
        if project_roots and not quick and args.action != "plan":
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

        scanning.poll()
        report["history"] = history(
            report,
            getattr(args, "record", False),
            getattr(args, "days", 30),
            getattr(args, "warn_free", 10),
        )
        if args.action in ("plan", "report") and not quick:
            import planner

            if (
                args.action == "plan"
                or args.source_drive
                or args.destination_drive
                or args.goal_gib is not None
                or args.strategy
                or any(k[:2].upper() == "C:" and v["total"] for k, v in report["drives"].items())
            ):
                report["plan"] = planner.build(
                    report,
                    args.source_drive or "C:",
                    round(args.goal_gib * planner.GIB) if args.goal_gib is not None else None,
                    args.destination_drive,
                    args.strategy or "balanced",
                    cfg["quarantine_dir"],
                )
                if args.action == "plan":
                    return report["plan"]
        if args.action == "report":
            from report import export

            report = export(report, args.output, args.show_paths, language=args.lang)
    return report


if __name__ == "__main__":
    import subprocess

    try:
        main()
    except KeyboardInterrupt:
        print(
            json.dumps(dict(status="cancelled", inspect_paths_before_retry=True)), file=sys.stderr
        )
        sys.exit(130)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(
            json.dumps(dict(error=str(exc), status="stopped", inspect_paths_before_retry=True)),
            file=sys.stderr,
        )
        sys.exit(2)
