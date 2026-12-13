"""Transactional copy-first quarantine. Data stays in the vault after restore."""

import ctypes
import hashlib
import json
import os
import re
import shutil
import stat
import time
import uuid
from pathlib import Path

import cleanup
import migration as mg
from audit import BLOCK, plain
from preferences import excluded, protected, valid_path


def base(cfg):
    directory = valid_path(cfg["quarantine_dir"])
    mg.validate_name(directory)
    mg.volume(directory)
    mg.require(
        not protected(directory) and not excluded(directory, cfg["exclude"], True),
        "Protected quarantine location",
    )
    mg.require(
        plain(directory.parent) and directory.parent.is_dir(),
        "Choose an existing local parent for quarantine",
    )
    if mg.present(directory):
        mg.require(plain(directory) and directory.is_dir(), "Unsafe quarantine folder")
    return directory


def timestamp(token):
    if token is None:
        return int(time.time())
    at = int(token.split(".", 1)[0])
    mg.require(0 <= time.time() - at <= cleanup.TTL, "Expired preview")
    return at


def ticket(action, at, content):
    raw = json.dumps([action, at, content], sort_keys=True).encode()
    return f"{at}." + hashlib.sha256(raw).hexdigest()


def fingerprint(p):
    mg.require(plain(p), "File link or offline placeholder")
    s = p.lstat()
    mg.require(
        stat.S_ISREG(s.st_mode)
        and s.st_nlink == 1
        and not s.st_file_attributes & (BLOCK | 7 | 0x4000),
        "Not a regular writable file",
    )
    return [s.st_size, s.st_mtime_ns, {k: mg.digest(str(p) + k) for k in [""] + mg.streams(p)}]


def copy_verified(src, dst, expected):
    mg.require(plain(src) and plain(dst.parent) and not mg.present(dst), "Unsafe or occupied path")
    if not ctypes.windll.kernel32.CopyFileW(str(src), str(dst), True):
        raise ctypes.WinError()
    mg.require(fingerprint(dst) == expected, "Copy mismatch. Original retained.")


def idle(group):
    mg.require(not cleanup.running(cleanup.ALL[group][4]), "Exit the application before proceeding")


def quarantine(group, cfg, token=None, details=False, processes=None):
    at = timestamp(token)
    items, info = cleanup.snapshot(group, at, cfg, processes)
    info.update(action="quarantine", token=None, expires=None)
    if not items:
        mg.require(token is None, "Changed or unavailable preview")
        return info
    dest = base(cfg)
    source = Path(info["path"])
    mg.require(not excluded(dest, [source], True), "Quarantine overlaps the source")
    expected = ticket("quarantine", at, [group, cfg, items])
    if token is None:
        info.update(
            token=expected,
            expires=at + cleanup.TTL,
            quarantine_dir=str(dest),
            same_volume=dest.drive.upper() == source.drive.upper(),
        )
        if details:
            info["files"] = [dict(path=p, bytes=v[2]) for p, v in items.items()]
        return info
    mg.require(token == expected, "Changed preview")
    idle(group)
    mg.require(
        shutil.disk_usage(dest.parent).free > info["bytes"] + len(items) * 4096 + 1024**2,
        "Not enough space for quarantine",
    )
    if not dest.exists():
        mg.private_directory(dest)
    folder = dest / uuid.uuid4().hex
    mg.private_directory(folder)
    entries = []
    # No originals are removed until every payload and the durable receipt are verified.
    for i, (name, key) in enumerate(sorted(items.items())):
        p = Path(name)
        mg.validate_name(p)
        mg.require(
            cleanup.identity(p, info["suffix"], at - info["days"] * 86400) == key, "Changed source"
        )
        expected = fingerprint(p)
        copy_verified(p, folder / f"{i:08d}.bin", expected)
        entries.append([str(p.relative_to(source)), expected])
    receipt = dict(
        version=1, group=group, root=str(source), created=int(time.time()), entries=entries
    )
    with (folder / "batch.json").open("x", encoding="utf8") as f:
        json.dump(receipt, f)
        f.flush()
        os.fsync(f.fileno())
    with (folder / "receipt.sha256").open("x", encoding="ascii") as f:
        f.write(mg.digest(folder / "batch.json"))
        f.flush()
        os.fsync(f.fileno())
    mg.require(load(folder, cfg)[0] == receipt, "Receipt mismatch")
    idle(group)
    timestamp(token)
    moved = 0
    for i, (rel, expected) in enumerate(entries):
        src = source / rel
        try:
            if i and i % 32 == 0:
                idle(group)
            mg.require(
                cleanup.location(group) == source
                and plain(src)
                and cleanup.identity(src, info["suffix"], at - info["days"] * 86400)
                == items[str(src)],
                "Changed source",
            )
            mg.require(fingerprint(folder / f"{i:08d}.bin") == expected, "Changed backup")
            mg.remove_verified(src, expected)
            moved += 1
        except (OSError, ValueError):
            break
    return dict(
        action="quarantine",
        batch=folder.name,
        group=group,
        verified=len(items),
        moved=moved,
        retained=len(items) - moved,
        status="complete" if moved == len(items) else "partial",
        same_volume=dest.drive.upper() == source.drive.upper(),
    )


def load(folder, cfg):
    mg.require(re.fullmatch("[0-9a-f]{32}", folder.name) and plain(folder), "Invalid batch")
    path = folder / "batch.json"
    mg.require(
        plain(path) and path.stat().st_nlink == 1 and path.stat().st_size < 64 * 1024**2,
        "Invalid receipt",
    )
    check = folder / "receipt.sha256"
    mg.require(
        plain(check)
        and check.stat().st_size == 64
        and check.read_text(encoding="ascii") == mg.digest(path),
        "Damaged receipt",
    )
    record = json.loads(path.read_text(encoding="utf8"))
    mg.require(
        isinstance(record, dict)
        and record.get("version") == 1
        and isinstance(record.get("group"), str)
        and record["group"] in cleanup.ALL
        and isinstance(record.get("entries"), list)
        and record["entries"],
        "Invalid batch record",
    )
    group = record["group"]
    root = cleanup.location(group, recovery=True)
    mg.require(
        root and str(root) == record.get("root") and not excluded(folder, [root], True),
        "Original group root missing, changed or linked",
    )
    _, suffix, recursive, _, _ = cleanup.ALL[group]
    pairs = []
    seen = set()
    for i, entry in enumerate(record["entries"]):
        mg.require(
            isinstance(entry, list) and len(entry) == 2 and isinstance(entry[0], str),
            "Invalid entry",
        )
        rel, expected = entry
        child = Path(rel)
        mg.require(
            not child.anchor
            and ".." not in child.parts
            and child.suffix.lower() == suffix
            and (recursive or len(child.parts) == 1)
            and child not in seen,
            "Invalid batch path",
        )
        seen.add(child)
        target = root / child
        mg.validate_name(target)
        mg.require(
            target.is_relative_to(root)
            and not excluded(target, cfg["exclude"])
            and not protected(target),
            "Protected original",
        )
        parent = target.parent
        while not mg.present(parent):
            parent = parent.parent
        mg.require(plain(parent) and parent.is_dir(), "Unsafe restore parent")
        payload = folder / f"{i:08d}.bin"
        pairs.append((payload, target, expected))
    return record, pairs


def batches(cfg):
    directory = base(cfg)
    rows = []
    if directory.exists():
        for p in directory.iterdir():
            if not re.fullmatch("[a-f0-9]{32}", p.name):
                continue
            try:
                entry, pairs = load(p, cfg)
                n = sum(mg.present(a) for a, _, _ in pairs)
                rows.append(
                    dict(
                        batch=p.name,
                        group=entry["group"],
                        created=entry.get("created"),
                        remaining=n,
                        total=len(pairs),
                    )
                )
            except (ValueError, TypeError, KeyError, OSError):
                rows.append(dict(batch=p.name, status="inspect_manually"))
    return dict(batches=rows)


def original_state(target, expected):
    if not mg.present(target):
        return "absent"
    try:
        if fingerprint(target) == expected:
            return "matching"
    except (OSError, ValueError):
        pass
    return "different_or_unverified"


def manage(action, batch, cfg, token=None):
    mg.require(
        action in ("restore", "purge") and re.fullmatch("[a-f0-9]{32}", batch), "Invalid batch"
    )
    at = timestamp(token)
    folder = base(cfg) / batch
    record, pairs = load(folder, cfg)
    work = []
    conflicts = missing = 0
    states = {}
    for payload, target, expected in pairs:
        if not mg.present(payload):
            missing += 1
            continue
        mg.require(fingerprint(payload) == expected, "Damaged batch. Retain for manual review.")
        if action == "restore" and mg.present(target):
            conflicts += 1
            continue
        if action == "purge":
            states[payload.name] = original_state(target, expected)
        work.append((payload, target, expected))
    check = ticket(action, at, [batch, cfg, record, states, [p.name for p, _, _ in work]])
    result = dict(
        action=action,
        batch=batch,
        conflicts=conflicts,
        missing=missing,
        count=len(work),
        bytes=sum(v[2][0] for v in work),
        risk="high" if action == "purge" else "medium",
    )
    if action == "purge":
        result.update(
            original_absent=list(states.values()).count("absent"),
            original_different_or_unverified=list(states.values()).count("different_or_unverified"),
        )
    if token is None:
        return dict(result, token=check if work else None, expires=at + cleanup.TTL)
    mg.require(work and token == check and time.time() - at <= cleanup.TTL, "No matching preview")
    if action == "restore":
        idle(record["group"])
    done = 0
    for payload, target, expected in work:
        try:
            if action == "restore":
                mg.require(
                    not mg.present(target) and fingerprint(payload) == expected, "Changed restore"
                )
                target.parent.mkdir(parents=True, exist_ok=True)
                copy_verified(payload, target, expected)
            else:
                mg.require(
                    plain(payload) and fingerprint(payload) == expected, "Changed quarantine file"
                )
                mg.require(
                    original_state(target, expected) == states[payload.name], "Original changed"
                )
                mg.remove_verified(payload, expected)
            done += 1
        except (OSError, ValueError):
            break
    return dict(
        result,
        completed=done,
        status="complete" if done == len(work) and not conflicts and not missing else "partial",
    )
