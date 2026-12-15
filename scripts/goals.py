"""Read-only, recoverable goals shared by the CLI and the offline desktop."""

import contextlib
import math
import os
import re
import shutil
import time
from decimal import Decimal
from pathlib import Path

import cleanup
import guidance
import migration as mg
import operations
import planner
import preferences
import staging
import vault
from migration import require

DEFAULTS = ("chat", "photos", "documents", "system", "projects", "models", "virtual_disks")
PROTECT = (*DEFAULTS, "downloads", "temp", "logs", "dumps", "wechat", "wecom", "qq", *staging.KINDS)
CATEGORIES = ("all", "temp", "logs", "downloads")
MIB = 1024**2


def amount(value):
    match = re.fullmatch(r"([0-9]{1,10}(?:\.[0-9]{1,9})?)\s*(GB|GiB)", str(value), re.I)
    require(match, "Use a positive GB or GiB amount")
    scale = 10**9 if match[2].upper() == "GB" else 2**30
    n = Decimal(match[1]) * scale
    require(0 < n < 2**53, "Invalid amount")
    return math.ceil(n)


def normalize(q):
    require(
        type(q) is dict
        and set(q)
        <= {
            "source",
            "allowed",
            "mode",
            "amount",
            "only",
            "protect",
            "exclude",
            "minimum",
            "selected",
            "baseline",
            "volume",
        },
        "Unknown goal option",
    )
    source = planner.drive(q.get("source", "C:"))
    for key in ("allowed", "protect", "selected", "exclude"):
        require(
            type(q.get(key, [])) is list and all(type(n) is str for n in q.get(key, [])),
            "Expected a list",
        )
    drives = list(dict.fromkeys(planner.drive(v) for v in q.get("allowed", [])))
    require(source not in drives, "Choose a different destination drive")
    mode = q.get("mode")
    only = q.get("only", "all")
    minimum = q.get("minimum", 100)
    require(
        mode in ("extra", "final", "routine") and only in CATEGORIES,
        "Choose a valid goal and scope",
    )
    routine = mode == "routine"
    require(not routine or q.get("amount") is None, "Routine review takes no target amount")
    require(type(minimum) is int and 1 <= minimum <= 1048576, "Invalid MiB filter")
    protected = set(q.get("protect", []))
    if routine:
        protected.update(("wechat", "wecom", "qq"))
    require(protected.issubset(PROTECT), "Unknown protection. Clarify or exclude its path.")
    selected = q.get("selected", [])
    require(
        len(selected) <= staging.LIMIT
        and len(set(selected)) == len(selected)
        and all(re.fullmatch("[0-9a-f]{64}", n) for n in selected),
        "Invalid or duplicate file selection",
    )
    baseline = q.get("baseline")
    volume = q.get("volume")
    require(
        (baseline is None and volume is None)
        or (type(baseline) is int and baseline >= 0 and type(volume) is str),
        "Invalid baseline",
    )
    return dict(
        source=source,
        allowed=drives,
        mode=mode,
        amount=None if routine else amount(q.get("amount")),
        only=only,
        minimum=minimum,
        protect=sorted(set(DEFAULTS) | protected),
        selected=sorted(selected),
        exclude=[str(preferences.valid_path(v)) for v in q.get("exclude", [])],
        baseline=baseline,
        volume=volume,
    )


def exclusions(cfg, spec):
    return [
        *cfg["exclude"],
        *cfg["projects"],
        cfg["quarantine_dir"],
        str(operations.home()),
        *spec["exclude"],
    ]


def category(group):
    return "temp" if group.startswith("temp") else "dumps" if group == "dumps" else "logs"


def permitted(group, spec):
    kind = category(group)
    return spec["only"] in ("all", kind) and not set(spec["protect"]).intersection(
        {kind, group.split("-")[0]}
    )


def quarantine_config(cfg, spec):
    return dict(
        cfg,
        goal_scope=True,
        exclude=[
            *cfg["exclude"],
            *cfg["projects"],
            *spec["exclude"],
            str(operations.home()),
            str(staging.downloads()),
        ],
    )


def clean_rows(cfg, spec, details=None):
    groups = []
    checked = {}
    try:
        effective = quarantine_config(cfg, spec)
    except (OSError, ValueError):
        return [dict(key="temp", reason="unverified", bytes=0, count=0, risk="medium")]
    try:
        directory = vault.base(effective)
    except (ValueError, OSError):
        directory = None
    for group in cleanup.ALL:
        if not permitted(group, spec):
            continue
        items, info = cleanup.snapshot(group, int(time.time()), effective, checked)
        if not info.get("enabled") or info.get("errors"):
            if info.get("reason") in ("close_application", "cannot_check_application") or info.get(
                "errors"
            ):
                groups.append(dict(key=group, reason="unverified", bytes=0, count=0, risk="medium"))
            continue
        if not items:
            continue
        root = Path(info["path"])
        if root.drive.upper() != spec["source"]:
            continue
        if details is not None:
            details[group] = (info, items)
        size = info["bytes"]
        risk = "medium" if group in ("temp-tree", "dumps") else "low"
        reason = None
        if directory is None or preferences.excluded(root, [directory], True):
            reason = "quarantine_unavailable"
        elif directory.drive.upper() == spec["source"]:
            reason = "same_drive"
        elif directory.drive.upper() not in spec["allowed"]:
            reason = "not_allowed"
        extra = 0
        if not reason:
            try:
                for p in items:
                    extra += sum(os.stat(p + s).st_size + 4096 for s in mg.streams(Path(p)))
            except (OSError, ValueError):
                reason = "unverified"
        groups.append(
            dict(
                key=group,
                bytes=size,
                count=len(items),
                risk=risk,
                destination=directory.drive.upper() if directory else None,
                reason=reason,
                required=size + extra + len(items) * 8192 + MIB,
                days=info["days"],
            )
        )
    return groups


def measure(spec, cfg):
    import space

    disks = {k[:2].upper(): v for k, v in space.drives() if v["total"]}
    source = spec["source"]
    require(source in disks, "Source unavailable")
    disk = disks[source]
    root = staging.volume_root(source)
    mg.volume(root)
    volume = mg.signature([source, os.stat(root).st_dev, disk["total"]])
    require(spec["volume"] in (None, volume), "Disk changed. Start a new goal.")
    baseline = disk["free"] if spec["baseline"] is None else spec["baseline"]
    require(baseline <= disk["total"], "Invalid starting capacity")
    target = spec["amount"]
    if spec["mode"] == "extra":
        target += baseline
    gap = None if target is None else max(0, target - disk["free"])
    budgets = {}
    warnings = []
    for d in spec["allowed"]:
        try:
            require(d in disks, "Missing disk")
            staging.validate_destination(d, root, exclusions(cfg, spec))
            dest = disks[d]
            budgets[d] = max(0, dest["free"] - math.ceil(dest["total"] * cfg["warn_free"] / 100))
        except (ValueError, OSError):
            warnings.append("unavailable_drive")
    if not budgets and gap != 0:
        warnings.append("no_destination")
    if target is not None and target > disk["total"]:
        warnings.append("above_capacity")
    return dict(
        source=source,
        mode=spec["mode"],
        amount=spec["amount"],
        baseline=baseline,
        volume=volume,
        current=disk["free"],
        total=disk["total"],
        target=target,
        gap=gap,
        allowed=spec["allowed"],
        only=spec["only"],
        protect=spec["protect"],
        excluded_paths=len(spec["exclude"]),
        minimum=spec["minimum"],
        warnings=warnings,
        budgets=budgets,
        read_only=True,
    )


def allocate(result, groups, files, spec):
    budgets = result["budgets"].copy()
    available = result["total"] - result["current"]
    routine = spec["mode"] == "routine"
    gap = available if routine else result["gap"]
    selected = set(spec["selected"])
    require(selected <= {f["id"] for f in files}, "Selection changed or protected. Scan again.")
    steps = []
    skipped = []
    immediate = 0
    # The recursive temp snapshot includes the top level. Prefer top-level if
    # sufficient. Otherwise offer one combined operation, never both.
    top = next((g for g in groups if g["key"] == "temp" and g["bytes"]), None)
    tree = next((g for g in groups if g["key"] == "temp-tree" and g["bytes"]), None)
    if top and tree:
        other = sum(
            g["bytes"] for g in groups if g["risk"] == "low" and not g.get("reason") and g != top
        )
        use_tree = (
            (not routine or top.get("reason"))
            and not tree.get("reason")
            and tree["bytes"] > top["bytes"]
            and tree["required"] <= budgets.get(tree["destination"], 0)
            and top["bytes"] + other < gap
        )
        groups = [g for g in groups if g != (top if use_tree else tree)]
    for item in sorted(groups, key=lambda x: (x["risk"] != "low", -x["bytes"])):
        d = item.get("destination")
        reason = item.get("reason")
        if not reason:
            if routine and (steps or selected):
                reason = "deferred"
            elif immediate >= gap:
                reason = "not_needed"
            elif item["required"] > budgets.get(d, 0):
                reason = "short_space"
            elif item["bytes"] > available - immediate:
                reason = "logical_only"
        if reason:
            skipped.append(dict(item, reason=reason))
        else:
            steps.append(item)
            immediate += item["bytes"]
            budgets[d] -= item["required"]
    # A desktop checkbox only needs the remaining limits from this scan.
    # Routine review defers the current suggestion when a download is picked.
    if files and not selected:
        reserved = 0 if routine else immediate
        result["download_limits"] = dict(
            gap=max(0, gap - reserved),
            available=available - reserved,
            budgets={
                drive: max(0, budget - MIB)
                for drive, budget in (result["budgets"] if routine else budgets).items()
            },
        )
    chosen = []
    size = 0
    for row in files:
        row["checked"] = row["id"] in selected
        row["included"] = False
        if row["checked"] and immediate + size < gap:
            size += row["bytes"]
            chosen.append(row)
    if chosen:
        cost = sum(row["required"] for row in chosen) + MIB
        d = next((drive for drive, budget in budgets.items() if budget >= cost), None)
        if not d or size > available - immediate:
            result["warnings"].append("short_space" if not d else "logical_only")
        else:
            for row in chosen:
                row["included"] = True
            steps.append(
                dict(
                    key="downloads",
                    destination=d,
                    bytes=size,
                    required=cost,
                    count=len(chosen),
                    risk="high",
                )
            )
            immediate += size
            budgets[d] -= cost
    if any(r["checked"] and not r["included"] for r in files):
        result["warnings"].append("not_included")
    result.update(
        steps=steps,
        skipped=skipped,
        files=files,
        immediate=immediate,
        projected=result["current"] + immediate,
        remaining=None if routine else max(0, gap - immediate),
        achieved=None if routine else gap == 0,
        pending=sum(not r["checked"] for r in files),
    )
    return result


def plan(q, cfg, private=False, lang="zh", details=None):
    spec = normalize(q)
    result = measure(spec, cfg)
    rows = []
    files = []
    if result["gap"] != 0:
        if spec["only"] in spec["protect"]:
            result["warnings"].append("protected_scope")
        if spec["only"] != "downloads":
            rows = clean_rows(cfg, spec, details)
        if spec["only"] in ("all", "downloads") and "downloads" not in spec["protect"]:
            exclude = exclusions(cfg, spec)
            try:
                drive = staging.downloads().drive.upper()
                if re.fullmatch("[A-Z]:", drive):
                    result["downloads_drive"] = drive
                root = staging.root_for(spec["source"], exclude)
                files, skipped, hidden = staging.candidates(
                    root, spec["minimum"], exclude, spec["protect"]
                )
                result.update(skipped_files=skipped, hidden_files=hidden)
            except (ValueError, OSError):
                result["warnings"].append(
                    "downloads_elsewhere"
                    if result.get("downloads_drive", spec["source"]) != spec["source"]
                    else "downloads_unavailable"
                )
    else:
        spec["selected"] = []
    if not private:
        for row in files:
            row.pop("path")
    report = allocate(result, rows, files, spec)
    if (
        result["gap"] != 0
        and not report["steps"]
        and not report["files"]
        and not report["skipped"]
        and not report["warnings"]
    ):
        report["warnings"].append("nothing_eligible")
    return guidance.describe(report, lang)


def run_step(q, key, cfg, token=None, private=False):
    spec = normalize(q)
    require(spec["baseline"] is not None, "Scan first. Supply the original baseline and volume.")
    report = plan(q, cfg, True)
    step = next((s for s in report["steps"] if s["key"] == key), None)
    require(step, "Step no longer needed or safe. Recalculate the goal.")
    context = [spec, cfg, step, os.stat(staging.volume_root(step["destination"])).st_dev]
    source = staging.volume_root(spec["source"])
    if key == "downloads":
        exclude = exclusions(cfg, spec)
        rows = [r for r in report["files"] if r["included"]]
        data = staging.prepare(rows, spec["source"], step["destination"], exclude)
        at = vault.timestamp(token)
        expected = vault.ticket("downloads", at, [context, data])
        if token is None:
            result = dict(
                action="stage",
                source=spec["source"],
                destination=step["destination"],
                count=len(rows),
                bytes=step["bytes"],
                required_free=data["required"],
                risk="high",
                token=expected,
                expires=at + cleanup.TTL,
            )
            if private:
                result.update(source=data["root"], files=rows)
            return result
        require(expected == token, "Changed download preview")
        before = shutil.disk_usage(source).free
        result = staging.store(data, exclude, at)
    else:
        effective = quarantine_config(cfg, spec)
        if token is None:
            result = vault.quarantine(key, effective, details=private)
            require(
                result.get("token")
                and not result.get("same_volume")
                and not result["errors"]
                and result["count"] == step["count"]
                and result["bytes"] == step["bytes"],
                "Changed group",
            )
            if private:
                result["files"] = result["files"][:300]
            raw = result["token"]
            result["token"] = raw + "." + mg.signature([context, raw])
            result.update(risk=step["risk"], destination=step["destination"])
            if not private:
                result.pop("path", None)
                result.pop("quarantine_dir", None)
            return result
        raw, sep, check = token.rpartition(".")
        require(sep and check == mg.signature([context, raw]), "Goal or group changed")
        before = shutil.disk_usage(source).free
        result = vault.quarantine(key, effective, raw)
    after = shutil.disk_usage(source).free
    target = report["target"]
    restore = ("unstage" if key == "downloads" else "restore") if result.get("moved") else None
    return dict(
        result,
        free_before=before,
        free_after=after,
        net_change=after - before,
        since_start=after - report["baseline"],
        baseline=report["baseline"],
        target=target,
        restore_action=restore,
        mode=spec["mode"],
        remaining=None if target is None else max(0, target - after),
        progress_percent=None
        if target is None
        else 100
        if after >= target
        else max(0, (after - report["baseline"]) * 100 // max(1, target - report["baseline"])),
        achieved=None if target is None else after >= target,
        source=spec["source"],
    )


def operation(action, q, cfg, token=None, private=False):
    require(action in ("goal-step", "unstage"), "Invalid goal action")
    if token is not None:
        require(type(token) is str and 0 < len(token) < 256, "Preview token required")
    with (
        operations.transaction(action) if token is not None else contextlib.nullcontext() as record
    ):
        if action == "unstage":
            result = staging.restore(q["batch"], cfg, token, private)
        else:
            result = run_step(q["goal"], q["step"], cfg, token, private)
        if record is not None:
            record.update(result)
    if action == "goal-step" and token is not None:
        # Optional advice cannot turn a completed operation into a reported failure.
        try:
            source = result["source"]
            result["growth"] = guidance.growth(
                source,
                shutil.disk_usage(staging.volume_root(source)).total,
                result["free_after"],
                cfg,
            )
        except (OSError, KeyError, ValueError, OverflowError, TypeError):
            result["growth"] = None
    return result


def pick(q, cfg):
    import picker

    # Never pass filenames back through the chat or accept pre-ticked files.
    require(
        not q.get("selected") and q.get("only") == "downloads", "Choose individual files locally"
    )
    report = plan(q, cfg, True)
    if not report["files"] or not any(report["budgets"].values()):
        return dict(plan(q, cfg), picker="unavailable")
    chosen = picker.choose(report)
    q = dict(q, baseline=report["baseline"], volume=report["volume"], selected=chosen or [])
    return dict(plan(q, cfg), picker="selected" if chosen else "cancelled")


def register(commands):
    for action in ("goal", "goal-step"):
        p = commands.add_parser(
            action, help="Recoverable space goal" if action == "goal" else "Preview one goal step"
        )
        modes = p.add_mutually_exclusive_group(required=True)
        modes.add_argument(
            "--routine",
            action="store_true",
            help="Review one recoverable action without a numeric target",
        )
        modes.add_argument("--extra", metavar="20GB")
        modes.add_argument("--final", metavar="60GiB")
        p.add_argument("--source-drive", default="C:")
        p.add_argument("--destination-drive", action="append", default=[])
        p.add_argument("--only", choices=CATEGORIES, default="all")
        p.add_argument("--protect", action="append", choices=PROTECT, default=[])
        p.add_argument("--protect-path", action="append", default=[])
        p.add_argument("--min-mib", type=int, default=100)
        p.add_argument("--select", action="append", default=[], metavar="DOWNLOAD_ID")
        p.add_argument("--baseline", type=int)
        p.add_argument("--volume")
        p.add_argument("--show-paths", action="store_true")
        if action == "goal":
            p.add_argument(
                "--pick-downloads",
                action="store_true",
                help="Open local selection only. Does not move files.",
            )
        if action == "goal-step":
            p.add_argument("--step", required=True, choices=[*cleanup.ALL, "downloads"])
            p.add_argument("--apply", metavar="TOKEN")
    commands.add_parser("holds", help="List private download batches")
    p = commands.add_parser("unstage", help="Restore downloads without overwriting files")
    p.add_argument("batch")
    p.add_argument("--apply", metavar="TOKEN")
    p.add_argument("--show-paths", action="store_true")


def cli(args, cfg):
    if args.action == "holds":
        return dict(holds=staging.batches())
    if args.action == "unstage":
        return operation("unstage", dict(batch=args.batch), cfg, args.apply, args.show_paths)
    q = dict(
        source=args.source_drive,
        allowed=args.destination_drive,
        mode="routine" if args.routine else "extra" if args.extra is not None else "final",
        amount=args.extra or args.final,
        protect=args.protect,
        only=args.only,
        minimum=args.min_mib,
        selected=args.select,
        exclude=args.protect_path,
        baseline=args.baseline,
        volume=args.volume,
    )
    if args.action == "goal":
        if args.pick_downloads:
            require(
                not args.select and args.only == "downloads" and args.destination_drive,
                "Choose downloads only, an allowed volume and no preselection",
            )
            report = pick(q, cfg)
        else:
            report = plan(q, cfg, args.show_paths)
        if args.routine and not args.show_paths:
            report.pop("files", None)
        return report
    return operation("goal-step", dict(goal=q, step=args.step), cfg, args.apply, args.show_paths)
