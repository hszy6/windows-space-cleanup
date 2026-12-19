"""One request per isolated process. User values never become command-line switches."""

import contextlib
import json
import sys
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit  # noqa: E402
import cleanup  # noqa: E402
import duplicates  # noqa: E402
import english  # noqa: E402
import goals  # noqa: E402
import migration  # noqa: E402
import monitoring  # noqa: E402
import operations  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import organize  # noqa: E402
import planner  # noqa: E402
import preferences  # noqa: E402
import report  # noqa: E402
import scanning  # noqa: E402
import space  # noqa: E402
import staging  # noqa: E402
import vault  # noqa: E402

MOVES = ("move", "rollback", "release", "recover", "resume")
VAULT = ("restore", "purge", "repair")
LEVELS = ("warn_free", "days", "min_mib", "quarantine_review_days")
APPEARANCE = "desktop-v1.json"


def need(value, message="Invalid request"):
    if not value:
        raise ValueError(message)


def text(q, k):
    value = q[k]
    need(type(value) is str and 0 < len(value) < 8192 and "\x00" not in value)
    return value


def path(q, k):
    p = preferences.valid_path(text(q, k))
    migration.validate_name(p)
    return p


def options(cfg):
    return {k: cfg[k] for k in LEVELS + ("quarantine_dir",)}


def appearance(value):
    need(type(value) is dict and set(value) == {"theme", "language"})
    need(value["theme"] in ("light", "dark") and value["language"] in ("zh", "en"))
    return value


def describe_folders(result, cfg):
    """Keep live directory checks separate from the proposed rules and the last applied actions."""
    last = result["last"]
    managed = {}
    if last and last["status"] == "applied":
        db = organize.history()
        need(
            organize.standard.revision(db) == result["revision"],
            "存储规范已更新，请重新检查 / Preferences changed. Reload the plan.",
        )
        last["folderCount"] = len(db["stack"][-1].get("folders", []))
        managed = organize.managed(db)
    avoid = organize.exclusions(cfg)
    states = {}
    for row in result["rows"]:
        if row.get("skip") or not row.get("destination"):
            continue
        # A Docker job prepares a backup, not a move to the proposed disk location.
        target = row.get("backup") if row["mode"] == "docker" else row["destination"]
        if not target:
            continue
        dest = Path(target)
        if dest not in states:
            state = "unknown"
            try:
                if not preferences.excluded(dest, avoid):
                    if not organize.plain_path(dest):
                        state = "missing"
                    elif dest.is_dir():
                        state = "present"
            except (OSError, ValueError):
                pass
            states[dest] = state
        row["targetState"] = states[dest]
        prior = managed.get(row["key"])
        if (
            not prior
            or not prior.get("started")
            or row["status"] != "matched"
            or states[dest] != "present"
            or Path(row["source"]) != dest
            or Path(prior["destination"]) != dest
            or prior["group"] != row["group"]
            or row["mode"] == "docker"
        ):
            continue
        if prior["mode"] in ("copy", "link", "wsl") and prior.get("digest"):
            row["completed"] = "migration"
        elif prior["mode"] == "setting":
            row["completed"] = "setting"


def changes(q, cfg, exclude, token):
    verb = q["verb"]
    need(verb in (*MOVES, *VAULT, "clean"))
    args = Namespace(action=verb, apply=token, delete_approved_temp=None)
    if verb == "clean":
        args.group = text(q, "group")
        need(args.group in cleanup.ALL)
        args.details = token is None
        args.permanent = False
    elif verb in VAULT:
        args.batch = text(q, "batch")
    else:
        args.source, args.destination = path(q, "source"), path(q, "destination")
        need(args.source.drive.lower() != args.destination.drive.lower(), "Select another drive")
        install = Path(__file__).resolve().parents[1]
        need(not any(p.is_relative_to(install) for p in (args.source, args.destination)))
    if token is None:
        result = space.dispatch(args, cfg, exclude, None)
        if result.get("enough_space") is False:
            result["token"] = None
        if verb == "clean" and result.get("files"):
            result["files"] = result["files"][:300]
        return result
    need(type(token) is str and token, "Preview required")
    action = "quarantine" if verb == "clean" else verb
    with operations.transaction(action, getattr(args, "group", None)) as record:
        result = space.dispatch(args, cfg, exclude, None)
        record.update(result)
        return result


def inventory(cfg, exclude, quick, record):
    args = Namespace(action="scan", delete_approved_temp=None, quick=quick, record=record, **cfg)
    with operations.exclusive() if record else contextlib.nullcontext():
        with scanning.session(progress=not quick, workers=2):
            data = space.dispatch(args, cfg, exclude, None)
    data["health"] = {
        root[:2]: planner.score(d, data["history"]["volumes"].get(root[:2], {}))
        for root, d in data["drives"].items()
        if d["total"]
    }
    return data


def handle(q, *, token=None, output=None):
    op = text(q, "op")
    if op == "storage-watch":
        import guard

        return guard.schedule(text(q, "verb"), q.get("at", "09:00"))
    if op == "schedule":
        verb = text(q, "verb")
        need(verb in ("status", "preview", "install", "pause", "resume", "uninstall"))
        schedule = monitoring.schedule(
            Namespace(operation=verb, at=q.get("at", "09:00"), config=None, backup_reminder=False)
        )
        schedule.pop("xml", None)
        return schedule
    if op == "appearance":
        with operations.exclusive():
            operations.save(operations.home() / APPEARANCE, appearance(q["value"]))
        return {"status": "saved"}
    if op == "settings":
        with operations.exclusive():
            cfg = preferences.load()
            need(q["previous"] == options(cfg), "Settings changed. Refresh first.")
            need(type(q["values"]) is dict and set(q["values"]) == set(options(cfg)))
            updated = preferences.parse({**cfg, **q["values"]})
            if updated["quarantine_dir"] != cfg["quarantine_dir"]:
                need(not vault.batches(cfg)["batches"], "Existing quarantine batches")
                target = vault.base(updated)
                need(not target.exists(), "Choose a new quarantine folder")
                need(not target.is_relative_to(operations.home()), "Protected folder")
            operations.save(preferences.default_path(), updated)
            return options(updated)
    cfg = preferences.load()
    exclude = [*cfg["exclude"], cfg["quarantine_dir"], str(operations.home())]
    if op == "rules":
        result = organize.survey(
            cfg, q.get("rules"), profile=q.get("profile"), sentence=q.get("sentence")
        )
        if q.get("revision") is not None:
            need(
                q["revision"] == result["revision"],
                "存储规范已更新，请重新检查 / Preferences changed. Reload the plan.",
            )
        describe_folders(result, cfg)
        result["appearance"] = appearance(
            operations.read(operations.home() / APPEARANCE, {"theme": "light", "language": "zh"})
        )
        return result
    if op == "rules-downloads":
        return organize.downloads(cfg)
    if op in ("rules-export", "rules-import"):
        need(output is not None)
        return organize.portable(cfg, op, output, q.get("rules"))
    if op == "overview":
        data = inventory(cfg, exclude, True, False)
        data["options"] = options(cfg)
        data["storageStatus"] = organize.startup(cfg)
        data["appearance"] = appearance(
            operations.read(operations.home() / APPEARANCE, {"theme": "light", "language": "zh"})
        )
        return data
    if op in ("inventory", "record", "export"):
        if op == "export":
            need(output and output.suffix.lower() in (".xlsx", ".html", ".csv"))
            migration.validate_name(output)
            need(audit.plain(output.parent) and not migration.present(output))
            need(not preferences.excluded(output, exclude) and not preferences.protected(output))
            need(q["language"] in ("zh", "en"))
        data = inventory(cfg, exclude, False, op == "record")
        if op == "export":
            if "C:" in data["health"]:
                data["plan"] = planner.build(data, quarantine=cfg["quarantine_dir"])
            return report.export(data, output, language=q["language"])
        rows = [r for r in data["folders"] if r.get("bytes") or r.get("target")]
        data["folders"] = [
            dict(r, en=translated)
            for r, translated in zip(rows, english.localized(rows, True), strict=True)
        ]
        return {k: data[k] for k in ("drives", "history", "health", "folders", "performance")}
    if op == "groups":
        processes = {}
        rows = []
        with scanning.session(progress=True):
            for group in cleanup.ALL:
                row = cleanup.preview(group, cfg=cfg, processes=processes)
                row.pop("token", None)
                rows.append(row)
        return {"rows": rows}
    if op in ("tree", "duplicates"):
        folder = path(q, "path")
        need(
            not preferences.protected(folder) and not preferences.excluded(folder, exclude),
            "Protected folder",
        )
        with scanning.session(progress=True):
            if op == "tree":
                result = audit.measure(folder, cfg["top"], True, exclude, tree=True)
                need("tree" in result, "Choose a local folder without a link or redirection")
                result.pop("by_directory", None)
                return result
            minimum = q["minimum"]
            need(type(minimum) is int and 1 <= minimum <= 1048576)
            return duplicates.find([folder], minimum * 1024**2, cfg["top"], True, exclude)
    if op == "goal":
        with scanning.session(progress=True):
            lang = q.get("lang", "zh")
            if q.get("checkup") is True:
                import checkup

                data, detail = checkup.run(q["goal"], cfg, lang, private=True)
                data["checkup"] = checkup.desktop_view(detail, lang)
            else:
                data = goals.plan(q["goal"], cfg, private=True, lang=lang)
            if data["files"]:
                data["guidance"]["downloads"] = goals.guidance.explain({"key": "downloads"}, lang)
            return data
    if op == "recovery":
        result = dict(holds=staging.batches(True), operations=operations.history(25))
        try:
            result.update(vault.batches(cfg))
        except (ValueError, OSError):
            result.update(
                batches=[],
                summary=dict(bytes=0, review=0, interrupted=0, unknown=1, unavailable=True),
            )
        return result
    if op == "verify":
        return vault.verify(text(q, "batch"), cfg)
    if op == "preview":
        if q.get("verb") in ("apply-rules", "undo-rules"):
            return organize.execute(q, cfg, token)
        if q.get("verb") in ("goal-step", "unstage"):
            result=goals.operation(q["verb"], q, cfg, token, private=True)
        else:
            result=changes(q, cfg, exclude, token)
        if token is not None and q["verb"] in ("restore","unstage","goal-step"):
            result["measured_drives"]=dict(space.drives())
        return result
    raise ValueError("Unknown desktop operation")


def main():
    try:
        message = json.loads(sys.stdin.buffer.read(131072).decode("utf-8"))
        result = handle(
            message["request"],
            token=message.get("token"),
            output=Path(message["output"]) if message.get("output") else None,
        )
        print(json.dumps({"result": result}, ensure_ascii=True, allow_nan=False))
    except Exception as exc:
        print(json.dumps({"error": str(exc)[:700] or type(exc).__name__}, ensure_ascii=True))
        sys.exit(1)


if __name__ == "__main__":
    main()
