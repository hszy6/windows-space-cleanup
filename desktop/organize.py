"""Desktop storage rules, allowlisted changes and recoverable multi-app batches."""

import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from collections import Counter
from pathlib import Path

import audit
import cleanup
import locations
import migration as mg
import operations
import personal
import preferences
import space
import staging
import standard
import virtual
import workapps
from locations import local_path, plain_path
from migration import require

ROOTS = {
    "projects": "Projects",
    "workspace": r"Codex\Workspace",
    "downloads": "Downloads",
    "cache": "Cache",
    "models": r"AI\Models",
    "apps": "AppData",
    "virtual": "Virtual",
    "creative": "Creative",
    "temp": "Temp",
    "backup": "Backup",
    **{key: name for key, (name, _) in locations.MEDIA.items()},
}
ERRORS = (ValueError, OSError, subprocess.SubprocessError, RecursionError)
MIB = 2**20


def progress(stage, index, total, app):
    if sys.stderr is not None:
        print(
            json.dumps(dict(event="progress", stage=stage, position=index, total=total, app=app)),
            file=sys.stderr,
            flush=True,
        )


def history_file():
    return operations.home() / "storage-rules-v1.json"


def history():
    data = operations.read(history_file(), dict(rules=None, stack=[]))
    require(
        isinstance(data, dict) and isinstance(data.get("stack"), list), "Invalid storage history"
    )
    return data


def exclusions(cfg):
    return [
        *cfg["exclude"],
        cfg["quarantine_dir"],
        str(operations.home()),
        str(Path(__file__).resolve().parents[1]),
    ]


def source_drive():
    return Path(os.environ["SystemRoot"]).drive.upper()


def choices():
    disks = []
    for drive, usage in space.drives():
        if drive[:2].upper() == source_drive():
            continue
        try:
            mg.volume(Path(drive))
        except ERRORS:
            continue
        disks.append(dict(drive=drive[:2].upper(), free=usage["free"]))
    return sorted(disks, key=lambda d: (d["drive"] != "D:", -d["free"]))


def suggest(drive):
    return {k: str(Path(drive + "\\") / name) for k, name in ROOTS.items()}


def validate(rules, cfg):
    # Upgrade a Preview 6 rule set in memory. Its journal stays intact until confirmation.
    if type(rules) is dict and set(rules) == set(ROOTS) - set(locations.MEDIA):
        drive = local_path(rules["downloads"]).drive
        rules = {**suggest(drive), **rules}
    require(type(rules) is dict and set(rules) == set(ROOTS), "目录规范不完整 / Incomplete rules")
    seen = []
    avoid = exclusions(cfg)
    for value in rules.values():
        path = local_path(value)
        require(path.drive.upper() != source_drive(), "请选择非系统盘 / Choose a data drive")
        mg.volume(path)
        require(
            not preferences.excluded(path, avoid)
            and not preferences.excluded(path, seen, True)
            and not any(
                x.casefold()
                in {
                    "windows",
                    "program files",
                    "program files (x86)",
                    "programdata",
                    "$recycle.bin",
                    "recovery",
                    "system volume information",
                }
                or x.casefold().startswith(("onedrive", "spacecleanup-hold-"))
                for x in path.parts
            )
            and not any(
                c in value for c in "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
            ),
            "受保护或重叠的目录 / Protected or overlapping folders",
        )
        require(not plain_path(path) or path.is_dir(), "目标不是文件夹 / Folder required")
        seen.append(path)
    return {k: str(local_path(rules[k])) for k in ROOTS}


def create(p):
    if p == Path(p.anchor):
        require(audit.plain(p), "Volume unavailable")
        return
    if not plain_path(p):
        for folder in [*reversed(p.parents), p]:
            if not mg.present(folder):
                require(audit.plain(folder.parent), "Parent changed")
                mg.private_directory(folder)
    require(audit.plain(p) and p.is_dir(), "目标目录不可用 / Folder unavailable")


def identity(p):
    while not mg.present(p):
        require(p != p.parent, "Volume unavailable")
        p = p.parent
    require(audit.plain(p), "Linked parent")
    return [str(p), mg.file_id(p)]


def adapters(cfg):
    avoid = exclusions(cfg)
    protected = [*avoid, *cfg["projects"]]
    return {
        b.key: b
        for b in (
            *locations.discover(avoid),
            *personal.discover(protected),
            *workapps.settings(protected),
            *workapps.project_folders(protected),
            *workapps.creative_folders(protected),
            *virtual.discover(protected),
        )
    }


def data_source(b, path, cfg):
    home = Path.home()
    base = locations.TOOLS[b.key][2]
    known = home / base[2:] if base.startswith("~/") else Path(os.environ["LOCALAPPDATA"]) / base
    require(
        path == known
        and home in path.parents
        and not preferences.excluded(path, [*exclusions(cfg), *cfg["projects"]], True),
        "Custom source",
    )
    require(not staging.project(path), "Project detected")
    if b.key == "gradle":
        require(
            all(
                p.is_dir()
                and p.name.lower()
                in {
                    "caches",
                    "wrapper",
                    "native",
                    "notifications",
                    "workers",
                    "daemon",
                    "jdks",
                    "tmp",
                    ".tmp",
                }
                for p in path.iterdir()
            ),
            "Custom Gradle home",
        )


def inspect_item(b, rules, cfg, processes, custom=None, prior=None):
    dest = Path(rules[b.group]) / b.leaf
    row = dict(
        key=b.key,
        family=standard.app_id(b),
        app=b.app,
        group=b.group,
        field=b.field,
        destination=str(dest),
        source="",
        mode="setting",
        status="review",
        optional=b.key in locations.MEDIA,
    )
    try:
        if isinstance(b, virtual.Disk):
            return virtual.inspect(b, row, [*exclusions(cfg), *cfg["projects"]], processes, rules)
        if isinstance(b, personal.PersonalFolder):
            if b.app in (custom if custom is not None else personal.overrides(exclusions(cfg))):
                row.update(source=str(b.default), status="custom", optional=True)
                return row
            personal.inspect(b, row, [*exclusions(cfg), *cfg["projects"]], processes)
            if row["status"] == "ready" and b.field == "Drafts":
                require(workapps.identified_drafts(b.default), "Unknown draft layout")
            return row
        raw, _ = b.read()
        src = b.current(raw)
        require(not preferences.excluded(src, exclusions(cfg)), "Excluded source")
        row["source"] = str(src)
        if isinstance(b, workapps.Setting):
            row["inherited"] = raw is None
            require(
                raw is None or not preferences.excluded(src, cfg["projects"]), "Protected source"
            )
        exists = plain_path(src)
        require(not exists or src.is_dir(), "Not a directory")
        if not exists and src.drive.upper() != source_drive() and src != dest:
            return row
        if src == dest and exists:
            row["status"] = "matched"
            return row
        if src.drive.upper() != source_drive() and src != dest:
            row["status"] = "elsewhere"
            return row
        if b.key in locations.MEDIA:
            require(
                exists
                and src == Path.home() / b.field
                and not staging.project(src)
                and not preferences.excluded(src, [*exclusions(cfg), *cfg["projects"]], True),
                "Nonstandard media folder",
            )
            if plain_path(dest):
                row["status"] = "conflict"
                return row
            row["mode"] = "copy"
        if b.file:
            require(not preferences.excluded(b.file, exclusions(cfg)), "Excluded settings")
        if b.leaf and not isinstance(b, workapps.Setting):
            if exists and any(src.iterdir()):
                data_source(b, src, cfg)
                row["mode"] = "copy"
            if plain_path(dest):
                require(dest.is_dir(), "Destination not a directory")
                if (
                    b.key in {"pip", "uv", "npm", "go"}
                    and prior
                    and prior.get("active_id") == mg.file_id(dest)
                    and Path(prior["destination"]) == dest
                    and not preferences.excluded(dest, [*exclusions(cfg), *cfg["projects"]], True)
                    and not staging.project(dest)
                ):
                    # Never merge two caches. Reconnect only an identified, previously managed directory.
                    data_source(b, src, cfg)
                    row.update(mode="setting", reconnect=True)
                elif row["mode"] == "copy" or any(dest.iterdir()):
                    row["status"] = "conflict"
                    return row
        if b.key == "downloads":
            require(
                exists
                and src != Path.home()
                and Path.home() in src.parents
                and not staging.project(src),
                "Nonstandard Downloads",
            )
        if b.group == "downloads" and dest.exists():
            require(not staging.project(dest), "Project in download location")
        b.idle(processes)
        row["status"] = "ready"
    except ERRORS as exc:
        row["status"] = {
            "Managed browser": "managed",
            "Custom Gradle home": "mixed",
            "Close app": "busy",
            "Settings in use": "busy",
            "Protected project": "project-review",
            "Unknown draft layout": "draft-review",
        }.get(str(exc), "review")
    return row


def last_record(db):
    if not db["stack"]:
        return None
    top = db["stack"][-1]
    return {k: top[k] for k in ("batch", "created", "status", "count", "bytes")}


def startup(cfg):
    """Re-read only saved settings at launch, without recursively measuring any data."""
    try:
        db = history()
        if not db["stack"]:
            return None
        if db["stack"][-1]["status"] != "applied":
            return dict(interrupted=True, changed=0)
        rules = validate(db["rules"], cfg)
        expected = {
            item["key"]: item
            for batch in db["stack"]
            for item in batch["items"]
            if item["mode"] != "docker"
        }
        bindings = adapters(cfg)
        profile = standard.current(db)
        changed = 0
        for key, item in expected.items():
            if standard.excluded(
                profile, item.get("family", standard.family(key, item["field"])), item["group"]
            ):
                continue
            b = bindings.get(key)
            try:
                if not b:
                    changed += 1
                    continue
                dst = Path(rules[b.group]) / b.leaf
                if (
                    b.read()[0] != item["after"]
                    or not plain_path(dst)
                    or not dst.is_dir()
                    or Path(item["destination"]) != dst
                ):
                    changed += 1
            except ERRORS:
                changed += 1
        return dict(interrupted=False, changed=changed)
    except (KeyError, TypeError, *ERRORS):
        return dict(unavailable=True, changed=0)


def managed(db):
    return {
        item["key"]: item
        for batch in db["stack"]
        for item in batch["items"]
        if item["mode"] != "docker"
    }


def describe_folders(result, cfg, db):
    """Keep live directory checks separate from the proposed rules and the last applied actions."""
    import originals

    last = result["last"]
    result["originals"] = []
    prior_items = {}
    if last and last["status"] == "applied":
        last["folderCount"] = len(db["stack"][-1].get("folders", []))
        prior_items = managed(db)
        enabled = {r["key"] for r in result["rows"] if not r.get("skip")}
        result["originals"] = [
            e for e in originals.candidates(db) if e["key"] in enabled or e["state"] != "retained"
        ]
    avoid = exclusions(cfg)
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
                    if not plain_path(dest):
                        state = "missing"
                    elif dest.is_dir():
                        state = "present"
            except (OSError, ValueError):
                pass
            states[dest] = state
        row["targetState"] = states[dest]
        prior = prior_items.get(row["key"])
        if prior and prior.get("active_id") and row["status"] == "matched":
            try:
                replaced = mg.file_id(dest) != prior["active_id"]
            except OSError:
                replaced = True
            if replaced:
                if not row["event"]:
                    result["events"]["review"] = result["events"].get("review", 0) + 1
                    if result.get("startup"):
                        result["startup"]["changed"] += 1
                row.update(status="review", event="review", drift=True)
                continue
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


def survey(cfg, custom=None, *, profile=None, sentence=None):
    db = history()
    saved = standard.current(db)
    profile = saved if profile is None else standard.checked(profile)
    drives = choices()
    rules = (
        custom
        if custom is not None
        else db["rules"] or (suggest(drives[0]["drive"]) if drives else None)
    )
    focus = []
    if sentence is not None:
        require(rules, "No available drive")
        profile, rules = standard.sentence(sentence, profile, rules, ROOTS, focus=focus)
        custom = rules
    result = dict(
        profile=profile,
        savedProfile=saved,
        focus=focus,
        apps=standard.APPS,
        presets=standard.PRESETS,
        revision=standard.revision(db),
        drives=drives,
        rules=rules,
        saved=db["rules"],
        last=last_record(db),
        rows=[],
        defaults=ROOTS,
    )
    system = source_drive()
    result["system"] = dict(drive=system, free=shutil.disk_usage(system + "\\").free)
    if not rules:
        return result
    try:
        rules = validate(rules, cfg)
        result["rules"] = rules
        if custom is None and db["rules"]:
            result["saved"] = rules
    except ERRORS:
        if custom is not None:
            raise
        result["invalid"] = True
        return result
    result["existing"] = [key for key, value in rules.items() if mg.present(Path(value))]
    expected = managed(db)
    proc = {}
    overrides = personal.overrides(exclusions(cfg))
    bindings = list(adapters(cfg).values())
    for b in bindings:
        row = inspect_item(b, rules, cfg, proc, overrides, expected.get(b.key))
        row["drift"] = b.key in expected and row["status"] != "matched" and row["mode"] != "docker"
        result["rows"].append(row)
    result["notes"] = personal.guidance(result["rows"], exclusions(cfg), overrides)
    result["notes"].extend(workapps.hints([*exclusions(cfg), *cfg["projects"]], rules))
    result["notes"].extend(virtual.guidance([*exclusions(cfg), *cfg["projects"]], rules, bindings))
    for batch in reversed(db["stack"]):
        prior = next(
            (i for i in batch["items"] if i["mode"] == "docker" and i.get("started")), None
        )
        if prior and not standard.excluded(profile, "docker", "virtual"):
            result["docker"] = virtual.followup(prior, [*exclusions(cfg), *cfg["projects"]])
            break
    occupied = Counter(
        Path(r["destination"])
        for r in result["rows"]
        if r["status"] == "ready" and r["mode"] == "link"
    )
    for row in result["rows"]:
        if (
            row["status"] == "ready"
            and row["mode"] == "link"
            and occupied[Path(row["destination"])] > 1
        ):
            row["status"] = "conflict"
    result["startup"] = (
        dict(interrupted=db["stack"][-1]["status"] != "applied", changed=0) if db["stack"] else None
    )
    standard.decorate(result, db, profile, expected)
    describe_folders(result, cfg, db)
    return result


def portable(cfg, op, path, rules=None):
    path = local_path(str(path))
    require(
        path.suffix.lower() == ".json"
        and audit.plain(path.parent)
        and not preferences.protected(path)
        and not preferences.excluded(path, exclusions(cfg)),
        "Pick a local JSON file",
    )
    if op == "rules-export":
        data = validate(rules, cfg)
        with path.open("x", encoding="utf8") as f:
            json.dump(dict(version=1, rules=data), f, ensure_ascii=False, indent=2)
        return dict(file=str(path))
    require(operations.safe(path) and path.stat().st_size < 65536, "Invalid rules file")
    raw = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=preferences.unique)
    require(
        type(raw) is dict and set(raw) == {"version", "rules"} and raw["version"] == 1,
        "Unexpected rule format",
    )
    return survey(cfg, raw["rules"])


def downloads(cfg):
    root = staging.root_for(source_drive(), [*exclusions(cfg), *cfg["projects"]])
    rows, skipped, hidden = staging.candidates(root, 1, [*exclusions(cfg), *cfg["projects"]], set())
    return dict(rows=rows, skipped=skipped + hidden)


def selected_files(cfg, ids, dest):
    if not ids:
        return []
    require(
        type(ids) is list and len(ids) <= staging.LIMIT and len(set(ids)) == len(ids),
        "Invalid selection",
    )
    files = []
    for r in downloads(cfg)["rows"]:
        if r["id"] not in ids:
            continue
        p = Path(r["path"])
        target = dest / p.relative_to(staging.downloads())
        require(
            not plain_path(target) and not preferences.excluded(target, exclusions(cfg)),
            "下载文件冲突 / Download name conflict",
        )
        files.append(
            dict(
                source=str(p),
                file_id=r["id"],
                destination=str(target),
                bytes=r["bytes"],
                required=r["required"],
                digest=mg.signature(
                    {stream: mg.digest(str(p) + stream) for stream in ["", *mg.streams(p)]}
                ),
            )
        )
    require(len(files) == len(ids), "下载文件已变化，请重新选择 / Downloads changed")
    return files


def snapshot(path):
    files = mg.manifest(path)
    total = extra = 0
    for name, info in files.items():
        if info:
            p = path / name
            require(
                staging.unlocked(p) and not p.stat().st_file_attributes & (0x200 | 0x800),
                "文件占用或存储类型不支持 / Busy or unsupported file",
            )
            total += info[0]
            extra += sum(os.stat(str(p) + stream).st_size + 4096 for stream in info[2] if stream)
    return files, total, total + extra + 8192 * len(files)


def enough(needed, cfg):
    for drive, amount in needed.items():
        space_left = shutil.disk_usage(drive + "\\")
        require(
            space_left.free
            >= amount + 64 * MIB + (space_left.total * cfg["warn_free"] + 99) // 100,
            "目标盘扣除预留空间后容量不足 / Insufficient space after reserve",
        )


def plan(q, cfg, db):
    require(
        set(q)
        <= {
            "op",
            "lang",
            "verb",
            "keys",
            "folders",
            "rules",
            "files",
            "profile",
            "revision",
            "remember",
        }
        and type(q.get("remember", False)) is bool
        and type(q.get("files", [])) is list
        and not (q.get("remember") and (q["keys"] or q["folders"] or q.get("files"))),
        "Invalid storage scope",
    )
    require(
        not db["stack"] or db["stack"][-1]["status"] == "applied",
        "上次任务中断，请先回滚 / Recover previous batch first",
    )
    rules = validate(q["rules"], cfg)
    previous = standard.current(db)
    profile = standard.checked(q.get("profile", previous))
    if "profile" in q or "revision" in q:
        require(
            q.get("revision") == standard.revision(db),
            "存储偏好已变化，请重新检查 / Preferences changed",
        )
    keys, folders = q["keys"], q["folders"]
    bindings = adapters(cfg)
    for values, allowed in ((keys, bindings), (folders, ROOTS)):
        require(
            type(values) is list
            and all(type(x) is str and x in allowed for x in values)
            and len(set(values)) == len(values),
            "Unknown or duplicate storage item",
        )
    require(
        keys or folders or rules != db["rules"] or profile != previous or q.get("remember") is True,
        "没有变化 / No changes",
    )
    require(
        not profile["groups"] or set(folders).issubset(profile["groups"]),
        "Folder outside chosen scope",
    )
    require(not q.get("files") or "downloads" in keys, "Select Windows Downloads first")
    items = []
    needed = Counter()
    proc = {}
    expected = managed(db)
    for index, key in enumerate(keys, 1):
        b = bindings[key]
        require(
            not standard.excluded(profile, standard.app_id(b), b.group),
            "软件已保护、忽略或不在范围内 / Protected or excluded app",
        )
        progress("checking", index, len(keys), b.app)
        item = inspect_item(b, rules, cfg, proc, prior=expected.get(key))
        require(
            item["status"] == "ready", b.app + " 位置或占用已变化，请重新检查 / Recheck this app"
        )
        src, dst = Path(item["source"]), Path(item["destination"])
        require(
            not preferences.excluded(dst, [*exclusions(cfg), *cfg["projects"]])
            or (b.group == "projects" and not isinstance(b, personal.PersonalFolder)),
            "Protected destination",
        )
        before, stamp = b.read()
        require(b.current(before) == src, "Source changed")
        if item["mode"] in ("copy", "link"):
            mg.volume(src)
            require(
                os.stat(src.anchor).st_dev != os.stat(dst.anchor).st_dev,
                "Different volumes required",
            )
        item.update(
            before=before,
            after=b.value(dst),
            stamp=stamp,
            source_id=identity(src),
            target_id=identity(dst),
            bytes=0,
            files=0,
        )
        if isinstance(b, virtual.Disk):
            virtual.plan(b, item, needed)
        elif item["mode"] in ("copy", "link"):
            files, total, required = snapshot(src)
            item["source_scope"] = tree_scope(src, files)
            if item["optional"]:
                personal.verify_contents(files)
            if item["mode"] == "link":
                required *= 2
            item.update(
                digest=mg.signature(files),
                bytes=total,
                files=sum(v is not None for v in files.values()),
            )
            needed[dst.drive.upper()] += required
        elif key == "downloads":
            picks = selected_files(cfg, q.get("files", []), dst)
            item.update(picks=picks, bytes=sum(f["bytes"] for f in picks), files=len(picks))
            needed[dst.drive.upper()] += sum(f["required"] for f in picks)
        items.append(item)
    transfers = [i for i in items if i["mode"] != "setting" or i.get("picks")]
    for index, item in enumerate(transfers):
        for other in transfers[:index]:
            require(
                not preferences.excluded(Path(item["source"]), [other["source"]], True)
                and not preferences.excluded(
                    Path(item["destination"]), [other["destination"]], True
                ),
                "目录重叠，请分别处理 / Overlapping locations",
            )
    enough(needed, cfg)
    create_keys = sorted(set(folders) | {item["group"] for item in items})
    if any(i["mode"] in ("wsl", "docker") for i in items):
        create_keys = sorted(set(create_keys) | {"backup"})
    matched = []
    for b in bindings.values():
        if b.key in keys or isinstance(b, virtual.Disk):
            continue
        try:
            raw, _ = b.read()
            if raw is not None and b.current(raw) == Path(rules[b.group]) / b.leaf:
                matched.append(mg.signature(b.key)[:32])
        except ERRORS:
            continue
    return dict(
        profile=profile,
        previous_profile=previous,
        seen=standard.snapshot(bindings.values()),
        matched=sorted(matched),
        items=items,
        rules=rules,
        previous=db["rules"],
        folders=create_keys,
        folder_ids=[identity(Path(rules[k])) for k in create_keys],
        required=sum(needed.values()),
        bytes=sum(i["bytes"] for i in items),
        count=len(items),
    )


def tree_scope(root, files):
    return mg.signature({name: mg.file_id(mg.member(root, name)) for name in files})


def copy_selected(f):
    src, dst = Path(f["source"]), Path(f["destination"])
    create(dst.parent)
    require(
        audit.plain(src)
        and staging.unlocked(src)
        and not mg.present(dst)
        and mg.signature([str(src), staging.identity(src)]) == f["file_id"],
        "Download changed",
    )
    if not ctypes.windll.kernel32.CopyFileW(str(src), str(dst), True):
        raise ctypes.WinError()
    for p in (src, dst):
        require(
            audit.plain(p)
            and mg.signature({s: mg.digest(str(p) + s) for s in ["", *mg.streams(p)]})
            == f["digest"],
            "Download verification failed",
        )


def prepare(item):
    src, dest = Path(item["source"]), Path(item["destination"])
    if item["mode"] == "link":
        create(dest.parent)
        return
    if item["mode"] == "copy":
        require(
            not mg.present(dest) and identity(src) == item["source_id"],
            "Source or destination changed",
        )
        files, _, _ = snapshot(src)
        require(mg.signature(files) == item["digest"], "Source changed")
        mg.copy_tree(src, dest, files)
        require(
            snapshot(src)[0] == files and identity(src) == item["source_id"],
            "Source changed after copy",
        )
    else:
        create(dest)
        for pick in item.get("picks", []):
            copy_selected(pick)
    require(audit.plain(dest), "Unexpected destination")


def check_undo(db, cfg):
    require(db["stack"], "没有可撤销的批次 / No batch to undo")
    top = db["stack"][-1]
    require(
        not any(i.get("offload") for i in top["items"]),
        "请先恢复本批已释放的原件 / Restore offloaded originals before undo",
    )
    bindings = adapters(cfg)
    steps = []
    needed = Counter()
    for i in reversed(top["items"]):
        if not i.get("started") or i["mode"] == "docker":
            continue
        b = bindings.get(i["key"])
        require(
            b
            and b.group == i["group"]
            and i["after"] == b.value(Path(top["rules"][b.group]) / b.leaf),
            "Unknown setting",
        )
        if isinstance(b, virtual.Disk):
            stamp = virtual.undo_plan(
                b,
                i,
                top["rules"],
                [*exclusions(cfg), *cfg["projects"]],
                needed,
                interrupted=top["status"] == "switching",
            )
            if stamp:
                steps.append((b, i, stamp))
            continue
        if isinstance(b, personal.PersonalFolder):
            require(i["mode"] == "link" and i["source"] == i["before"], "Invalid migration")
            dest = local_path(i["destination"])
            require(
                dest == Path(i["after"])
                and dest.drive.upper() != source_drive()
                and not preferences.excluded(dest, [*exclusions(cfg), *cfg["projects"]], True),
                "Protected destination",
            )
            stamp = personal.recovery(b, i)
            if stamp:
                if stamp[3]:
                    needed[b.default.drive.upper()] += stamp[3]
                steps.append((b, i, stamp))
            continue
        raw, stamp = b.read()
        if raw == i["before"]:
            continue
        require(
            raw == i["after"], b.app + " 已被另行修改，保留当前配置 / Setting changed externally"
        )
        src = local_path(i["source"])
        if i["before"] is not None and not (
            b.file and b.group == "downloads" and i["before"][0] is None
        ):
            require(b.current(i["before"]) == src, "Invalid original location")
        require(not preferences.excluded(src, exclusions(cfg)), "Original protected")
        require(not preferences.protected(src), "Protected original")
        if b.key in locations.MEDIA:
            require(src == Path.home() / b.field and i["mode"] == "copy", "Invalid media origin")
        if i["mode"] == "copy":
            require(
                plain_path(src) and mg.signature(snapshot(src)[0]) == i["digest"],
                "原件已变化，保留当前配置 / Original data changed",
            )
        if i["mode"] == "copy" or b.key == "downloads":
            require(
                plain_path(src) and identity(src) == i["source_id"],
                "原目录已变化 / Original directory changed",
            )
        b.idle()
        steps.append((b, i, stamp))
    enough(needed, cfg)
    return steps


def restore(db, steps):
    top = db["stack"][-1]
    top["status"] = "reverting"
    operations.save(history_file(), db)
    for index, (binding, i, stamp) in enumerate(steps, 1):
        progress("restoring", index, len(steps), binding.app)
        if isinstance(binding, (personal.PersonalFolder, virtual.Disk)):
            i["restoring"] = True
            i["restore_digest"] = stamp[1]
            operations.save(history_file(), db)
            if isinstance(binding, virtual.Disk):
                virtual.restore(binding, i, stamp)
            else:
                personal.recovery(binding, i, stamp)
        else:
            binding.write(i["after"], i["before"], stamp)
    db["rules"] = top["previous"]
    db["stack"].pop()
    operations.save(history_file(), db)


def commit(plan, db, cfg):
    bindings = adapters(cfg)
    batch = dict(plan, batch=uuid.uuid4().hex, created=int(time.time()), status="preparing")
    # File choices never enter the persistent settings log.
    batch["items"] = [{k: v for k, v in i.items() if k != "picks"} for i in plan["items"]]
    db["stack"].append(batch)
    require(len(json.dumps(db)) < 15 * 2**20, "历史记录容量不足，请先核对旧批次 / History full")
    operations.save(history_file(), db)
    try:
        for key, expected in zip(batch["folders"], batch["folder_ids"], strict=True):
            require(identity(Path(batch["rules"][key])) == expected, "Target parent changed")
        for key in batch["folders"]:
            folder = Path(batch["rules"][key])
            # The verified copy routine must create its own private, empty destination.
            direct = any(
                i["mode"] in ("copy", "link") and Path(i["destination"]) == folder
                for i in batch["items"]
            )
            create(folder.parent if direct else folder)
        for index, i in enumerate(plan["items"], 1):
            progress("copying", index, batch["count"], i["app"])
            b = bindings[i["key"]]
            require(
                Path(i["destination"]) == Path(plan["rules"][b.group]) / b.leaf,
                "Destination outside selected rule",
            )
            if i["mode"] in ("copy", "link"):
                source = Path(i["source"])
                checked = snapshot(source)[0]
                require(
                    identity(source) == i["source_id"]
                    and tree_scope(source, checked) == i["source_scope"]
                    and mg.signature(checked) == i["digest"],
                    "Source identity changed",
                )
            if isinstance(b, virtual.Disk):
                virtual.prepare(b, i)
            else:
                prepare(i)
        batch["status"] = "switching"
        for index, i in enumerate(batch["items"], 1):
            progress("switching", index, batch["count"], i["app"])
            b = bindings[i["key"]]
            if isinstance(b, virtual.Disk):
                i["started"] = True
                operations.save(history_file(), db)
                virtual.switch(b, i)
                continue
            if isinstance(b, personal.PersonalFolder):
                require(
                    b.app not in personal.overrides(exclusions(cfg)), "Messenger location changed"
                )
                i["started"] = True
                operations.save(history_file(), db)
                personal.switch(b, i, snapshot(b.default)[0])
                continue
            if i["mode"] == "copy":
                for p in (i["source"], i["destination"]):
                    require(
                        mg.signature(snapshot(Path(p))[0]) == i["digest"],
                        "Copy changed before switch",
                    )
            require(audit.plain(Path(i["destination"])), "Destination changed")
            if i.get("reconnect"):
                require(identity(Path(i["destination"])) == i["target_id"], "Cache folder replaced")
            i["started"] = True
            operations.save(history_file(), db)
            b.write(i["before"], i["after"], i["stamp"])
        for i in batch["items"]:
            if i["mode"] == "docker":
                continue
            require(bindings[i["key"]].read()[0] == i["after"], "Setting did not persist")
            if i["mode"] in ("copy", "link") or i["key"] in ("pip", "uv", "npm", "go"):
                i["active_id"] = mg.file_id(Path(i["destination"]))
        batch["status"] = "applied"
        db["rules"] = batch["rules"]
        operations.save(history_file(), db)
    except Exception as exc:
        try:
            restore(db, check_undo(db, cfg))
        except Exception as recovery:
            raise ValueError(
                "切换中断，请保留所有副本并使用存储规范中的回滚 / Manual recovery required"
            ) from recovery
        raise ValueError(
            "未完成，已恢复原配置。请保留并核对已复制的数据 / Original settings restored. Keep any copies."
        ) from exc
    return batch


def execute(q, cfg, token):
    if token is not None:
        require(isinstance(token, str) and 1 < len(token) < 128, "Preview required")
        with operations.transaction(q["verb"]) as record:
            result = operation(q, cfg, token)
            record.update(result)
            return result
    return operation(q, cfg, None)


def operation(q, cfg, token):
    db = history()
    require(
        q.get("verb") in ("release-originals", "restore-originals", "apply-rules", "undo-rules"),
        "Unknown storage action",
    )
    if q["verb"] in ("release-originals", "restore-originals"):
        import originals

        return originals.run(q, cfg, token, db)
    undo = q["verb"] == "undo-rules"
    if undo:
        require(set(q) <= {"op", "lang", "verb", "batch"}, "Unexpected undo scope")
        steps = check_undo(db, cfg)
        p = db["stack"][-1]
        require(q.get("batch") == p["batch"], "Batch changed")
        binding = [(b.key, stamp) for b, _, stamp in steps]
    else:
        p = plan(q, cfg, db)
        binding = None
    at = int(token.split(".", 1)[0]) if token is not None else int(time.time())
    require(0 <= time.time() - at <= cleanup.TTL, "预览已过期 / Preview expired")
    expected = f"{at}." + mg.signature([at, q, db, p, binding, cfg])
    info = dict(
        action=q["verb"],
        bytes=p["bytes"],
        count=p["count"],
        required_free=p["required"],
        rules=p["rules"],
        folders=p["folders"],
        rows=[
            {
                k: i[k]
                for k in (
                    "app",
                    "key",
                    "field",
                    "source",
                    "destination",
                    "mode",
                    "bytes",
                    "files",
                    "backup",
                )
                if k in i
            }
            for i in p["items"]
        ],
    )
    if token is None:
        en = q.get("lang") == "en"
        labels = []
        names = {"downloads": "Windows 下载", "pictures": "图片", "music": "音乐", "videos": "视频"}
        for i in p["items"]:
            label = i["app"] if en else names.get(i["key"], i["app"])
            if i["mode"] == "docker":
                labels.append(
                    ("Docker · backup only  " if en else "Docker · 仅备份  ") + i["backup"]
                )
                continue
            if i["mode"] == "wsl":
                labels.append(("WSL backup  " if en else "WSL 备份  ") + i["backup"])
            if i["mode"] == "link" and not undo:
                label += "  ·  " + i["source"]
            labels.append(label + "   " + i["source" if undo else "destination"])
        if not undo:
            labels.extend(
                p["rules"][k] for k in p["folders"] if not any(i["group"] == k for i in p["items"])
            )
        if undo:
            heading = (
                "Restore previous settings. Copies and new data remain at their new locations."
                if en
                else "恢复原配置。新目录内的副本与新增文件会保留，新增文件不会自动搬回。"
            )
        else:
            heading = (
                "Data to copy " if en else "需复制的数据量 "
            ) + f"{p['bytes'] / MIB:,.2f} MiB"
            if any(i["mode"] == "wsl" for i in p["items"]):
                heading += (
                    "\nWSL moves the active disk after backup verification. Other originals stay in place."
                    if en
                    else "\n校验备份后由 WSL 移动活动磁盘，原位置不再保留该盘。其他原件保留。"
                )
            else:
                heading += (
                    "\nOriginals retained. No immediate space reclaimed. Restart apps to check."
                    if en
                    else "。原件留在原盘，不会立即释放空间。需重启相关软件核对。"
                )
            heading += (
                "\nSpace needed including backups " if en else "\n含备份预计需要 "
            ) + f"{p['required'] / MIB:,.2f} MiB"
        if not undo and any(i["mode"] == "link" for i in p["items"]):
            heading += (
                "\nLinked folders keep the original access path. A backup will also be created."
                if en
                else "\n迁移的文件夹仍可从原路径访问，并另建备份。"
            )
        if undo and any(i["mode"] == "link" for i in p["items"]):
            heading = (
                "Restore settings. Linked folders restore current data to the original path. Other new files remain at the new location."
                if en
                else "恢复原设置。联接目录的当前数据会恢复到原路径。其他新增文件保留在新位置。"
            )
        if undo and any(i["mode"] == "wsl" for i in p["items"]):
            heading += (
                "\nMove WSL back with its current data. Keep backups."
                if en
                else "\n将 WSL 当前数据迁回原路径，保留备份。"
            )
        if any(i["mode"] == "docker" for i in p["items"]):
            heading += (
                "\nDocker's disk location stays unchanged by this tool. Backups are retained."
                if en
                else "\n程序不改 Docker 磁盘位置。请在 Docker 中完成迁移，撤销时保留备份。"
            )
        if "profile" in p:
            if not undo and not p["items"]:
                heading = (
                    (
                        "Save preferences and prepare the selected folders. No application settings change."
                        if en
                        else "保存规范并准备已选文件夹，不修改软件设置。"
                    )
                    if p["folders"]
                    else (
                        "Save storage preferences only. No files moved or app settings changed."
                        if en
                        else "仅保存存储规范，不移动文件或修改软件设置。"
                    )
                )
            old, new = p["previous_profile"], p["profile"]
            heading += standard.summary(new, old, en) if undo else standard.summary(old, new, en)
            if not undo:
                heading += (
                    "\nRemember recognized locations for future checks."
                    if en
                    else "\n记住本次识别的位置，用于下次比较。"
                )
                for k, v in p["rules"].items():
                    if (p["previous"] or {}).get(k) != v and k not in p["folders"]:
                        if (
                            p["previous"]
                            or v != str(Path(Path(v).anchor) / ROOTS[k])
                            or not new["groups"]
                            or k in new["groups"]
                        ):
                            labels.append((k if en else standard.CATEGORIES[k]) + "  " + v)
        if any(i.get("reconnect") for i in p["items"]) and not undo:
            heading += (
                "\nReconnect existing caches without merging. Old files remain."
                if en
                else "\n重新使用原缓存，不合并或删除系统盘文件。"
            )
        return dict(info, token=expected, summary=heading + "\n\n" + "\n".join(labels))
    require(expected == token, "预览后文件、设置或磁盘已变化，请重新预览 / Preview changed")
    if undo:
        restore(db, steps)
        batch = p
    else:
        batch = commit(p, db, cfg)
    notified = True
    if any(i["group"] in ("models", "cache") for i in p["items"]):
        try:
            notified = locations.broadcast()
        except OSError:
            notified = False
    return dict(
        info,
        measured_drives=dict(space.drives()),
        status="restored" if undo else "applied",
        batch=batch["batch"],
        retained=not any(i["mode"] == "wsl" for i in p["items"]),
        notified=notified,
    )
