"""Codex entry point. Accept structured preferences only. Use the same desktop batch engine."""

import argparse
import contextlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "desktop")]

import migration as mg  # noqa: E402
import organize  # noqa: E402
import preferences  # noqa: E402
import standard  # noqa: E402


def parser():
    p = argparse.ArgumentParser(allow_abbrev=False)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("check", allow_abbrev=False)
    plan = sub.add_parser("plan", allow_abbrev=False)
    plan.add_argument("--set", action="append", default=[], metavar="CATEGORY=PATH")
    scope = plan.add_mutually_exclusive_group()
    scope.add_argument("--only", action="append", choices=standard.CATEGORIES)
    scope.add_argument("--preset", choices=standard.PRESETS)
    for key in ("protect", "unprotect", "ignore", "unignore"):
        plan.add_argument("--" + key, action="append", default=[], choices=standard.APPS)
    plan.add_argument("--remember-only", action="store_true")
    plan.add_argument(
        "--recommend",
        action="store_true",
        help="Include all eligible settings in the selected scope",
    )
    plan.add_argument("--apply", metavar="PREVIEW_TOKEN")
    undo = sub.add_parser("undo", allow_abbrev=False)
    undo.add_argument("batch")
    undo.add_argument("--apply", metavar="PREVIEW_TOKEN")
    for action in ("release-originals", "restore-originals"):
        command = sub.add_parser(action, allow_abbrev=False)
        command.add_argument("batch")
        command.add_argument("key")
        command.add_argument("--apply", metavar="PREVIEW_TOKEN")
    return p


def describe(data):
    # Never print a user's account names, project names, or file paths in a routine check.
    return dict(
        available_drives=[d["drive"] for d in data["drives"]],
        saved=bool(data["saved"]),
        baseline=data.get("baseline", False),
        profile=data["profile"],
        events=data.get("events", {}),
        originals=data.get("originals", []),
        last=data["last"],
        unavailable=bool(not data["drives"] or data.get("invalid")),
        locations=[
            dict(
                app=r["family"],
                category=r["group"],
                state=r["status"],
                targetState=r.get("targetState", "unknown"),
                completed=r.get("completed"),
                change=r["event"],
                opt_in=r["optional"],
                skip=r["skip"],
                drive=Path(r["source"]).drive
                if r.get("source") and not r.get("inherited")
                else None,
                destination=Path(r.get("destination", "")).drive,
            )
            for r in data["rows"]
        ],
    )


def proposal(args, cfg):
    original = organize.survey(cfg)
    mg.require(
        original["rules"] and original["drives"] and not original.get("invalid"),
        "Saved locations or data drive unavailable",
    )
    locations = {}
    for field in args.set:
        key, sep, value = field.partition("=")
        mg.require(sep and value and key not in locations, "Supply each storage category once")
        locations[key] = value
    groups = standard.PRESETS[args.preset] if args.preset else args.only
    profile, rules = standard.merge(
        original["profile"],
        original["rules"],
        organize.ROOTS,
        locations=locations,
        groups=groups,
        protect=args.protect,
        unprotect=args.unprotect,
        mute=args.ignore,
        unmute=args.unignore,
    )
    mg.require(
        not profile["groups"] or set(locations).issubset(profile["groups"]),
        "Location outside selected scope",
    )
    data = organize.survey(cfg, rules, profile=profile)
    mg.require(data["revision"] == original["revision"], "Preferences changed")
    # Explicit app protection or ignore requests on their own do not authorize a broader proposal.
    automatic = not args.remember_only and (args.recommend or bool(locations) or groups is not None)
    keys = [
        r["key"]
        for r in data["rows"]
        if automatic
        and r["status"] == "ready"
        and not r["skip"]
        and not r["optional"]
        and r["mode"] in ("setting", "copy")
        and (not locations or r["group"] in locations)
    ]
    folders = (
        []
        if args.remember_only
        else [
            k
            for k in locations
            if k in ("projects", "workspace")
            and k not in data["existing"]
            and not any(r["group"] == k and r["mode"] == "link" for r in data["rows"])
        ]
    )
    request = dict(
        verb="apply-rules",
        keys=keys,
        folders=folders,
        rules=data["rules"],
        profile=profile,
        revision=data["revision"],
        remember=args.remember_only,
    )
    return data, request


def run(args):
    cfg = preferences.load()
    if args.action == "check":
        return describe(organize.survey(cfg))
    result = {}
    if args.action in ("release-originals", "restore-originals"):
        q = dict(verb=args.action, batch=args.batch, key=args.key)
        with contextlib.redirect_stderr(None):
            detail = organize.execute(q, cfg, args.apply)
        if args.apply:
            return {
                k: detail[k]
                for k in ("status", "batch", "count", "bytes", "free_before", "free_after", "delta")
            }
        return dict(detail, status="preview")
    if args.action == "undo":
        q = dict(verb="undo-rules", batch=args.batch)
    else:
        data, q = proposal(args, cfg)
        result["review"] = describe(data)
        result["directories"] = data["rules"]
        if (
            not q["keys"]
            and not q["folders"]
            and q["profile"] == data["savedProfile"]
            and q["rules"] == data["saved"]
            and not args.remember_only
        ):
            mg.require(not args.apply, "Plan changed, check again")
            return dict(result, status="nothing_to_apply")
    with contextlib.redirect_stderr(None):
        detail = organize.execute(q, cfg, args.apply)
    if not args.apply:
        return dict(
            result,
            status="preview",
            summary=detail["summary"],
            token=detail["token"],
            count=detail["count"],
            bytes=detail["bytes"],
            required_free=detail["required_free"],
        )
    return {k: detail[k] for k in ("status", "batch", "count", "bytes", "notified", "retained")}


def main():
    try:
        command = parser()
        if sum(arg.partition("=")[0] == "--apply" for arg in sys.argv[1:]) > 1:
            command.error("Duplicate confirmation")
        output = run(command.parse_args())
    except Exception as exc:
        print(json.dumps(dict(error=str(exc)[:500] or type(exc).__name__)))
        return 1
    print(json.dumps(output, ensure_ascii=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
