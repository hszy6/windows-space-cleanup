"""Reclaim only a confirmed, still-identical original. Restore never overwrites a file."""

import ctypes
import json
import os
import shutil
import time
from pathlib import Path

import cleanup
import locations
import migration as mg
import operations
import organize as rules
import personal
import preferences
import space
import staging
import standard
from migration import require


def candidates(db):
    # No recursive I/O or personal paths in status responses.
    results = []
    for batch in reversed(db["stack"]):
        if batch["status"] != "applied":
            continue
        for item in batch["items"]:
            state = item.get("offload")
            if state or (
                batch is db["stack"][-1]
                and item.get("source_scope")
                and not item.get("restored_originals")
                and item.get("active_id")
                and item["mode"] in ("copy", "link")
                and item["bytes"] > 0
                and item.get("started")
            ):
                results.append(
                    dict(
                        batch=batch["batch"],
                        key=item["key"],
                        bytes=item["bytes"],
                        state=state["status"] if state else "retained",
                    )
                )
    return results


def roots(batch, item, cfg, restoring):
    b = rules.adapters(cfg).get(item["key"])
    require(b and b.group == item["group"] and b.field == item["field"], "Unknown location")
    src = locations.local_path(item["source"])
    dest = locations.local_path(item["destination"])
    saved = rules.validate(batch["rules"], cfg)
    require(
        dest == Path(saved[b.group]) / b.leaf and b.value(dest) == item["after"],
        "Unrecognized destination",
    )
    require(
        src.drive.upper() == rules.source_drive() and src.is_relative_to(Path.home()),
        "Invalid original drive",
    )
    if isinstance(b, personal.PersonalFolder):
        require(item["mode"] == "link" and src == b.default, "Invalid linked location")
        job = b.job(item)
        origin, backup = job.old, job.backup
        if not restoring:
            receipt = job.load()
            require(
                receipt["hash"] == item["digest"] and receipt["source_id"] == item["source_id"][1],
                "Unrecognized backup",
            )
    else:
        require(item["mode"] == "copy", "Not a copied folder")
        if b.key in locations.MEDIA:
            require(
                src == Path.home() / b.field and item["before"] == str(src),
                "Unexpected personal folder",
            )
        else:
            require(b.key in locations.TOOLS, "Unsupported app")
            rules.data_source(b, src, cfg)
        origin = src
        backup = (
            Path(saved["backup"])
            / "SpaceCleanup-Originals"
            / mg.signature([batch["batch"], item["key"], item["source_id"]])
        )
    avoid = [*rules.exclusions(cfg), *cfg["projects"]]
    for path in (origin, dest, backup):
        mg.volume(path)
        require(not preferences.excluded(path, avoid, True), "Protected or overlapping path")
    require(
        backup.drive.upper() != rules.source_drive()
        and not preferences.excluded(backup, [origin, dest], True)
        and os.stat(origin.anchor).st_dev
        not in {os.stat(dest.anchor).st_dev, os.stat(backup.anchor).st_dev}
        and locations.plain_path(origin)
        and mg.file_id(origin) == item["source_id"][1],
        "Original or backup volume changed",
    )
    if not restoring:
        require(
            b.read()[0] == item["after"]
            and locations.plain_path(dest)
            and item["active_id"] == mg.file_id(dest),
            "迁移位置已变化 / Live folder changed",
        )
    b.idle()
    return b, origin, dest, backup


def run(q, cfg, token, db):
    require(
        set(q) <= {"verb", "op", "lang", "batch", "key"}
        and all(type(q.get(k)) is str and q[k] for k in ("key", "batch")),
        "Only one confirmed item is permitted",
    )
    restoring = q["verb"] == "restore-originals"
    matches = [
        (batch, i)
        for batch in db["stack"]
        if batch["batch"] == q["batch"]
        for i in batch["items"]
        if i["key"] == q["key"]
    ]
    require(len(matches) == 1, "Unknown batch or selection")
    batch, item = matches[0]
    state = item.get("offload")
    require(
        batch["status"] == "applied"
        and item.get("started")
        and item.get("source_scope")
        and not item.get("restored_originals")
        and bool(state) == restoring
        and item["bytes"] > 0
        and (restoring or batch is db["stack"][-1]),
        "No eligible original",
    )
    b, origin, dest, backup = roots(batch, item, cfg, restoring)
    require(
        not standard.excluded(standard.current(db), standard.app_id(b), b.group),
        "该项已受保护 / App protected",
    )
    existing, _, required = rules.snapshot(origin)
    copy_backup = not restoring and item["mode"] == "copy"
    if copy_backup:
        require(not locations.plain_path(backup), "Backup already exists")
        files = existing
    else:
        require(
            locations.plain_path(backup)
            and (
                not state or (state["backup"] == str(backup) and mg.file_id(backup) == state["id"])
            ),
            "备份缺失或已替换 / Backup changed",
        )
        files, _, required = rules.snapshot(backup)
    require(mg.signature(files) == item["digest"], "内容发生变化，已停止 / Snapshot changed")
    if restoring:
        require(
            all(name in files and info == files[name] for name, info in existing.items())
            and all(name in existing for name, info in files.items() if info is None),
            "原目录存在冲突，未覆盖 / Restore conflict",
        )
    else:
        require(
            files == existing and rules.tree_scope(origin, existing) == item["source_scope"],
            "原件已变化 / Original changed",
        )
        # New files saved in the live directory stay there. Every original still needs two matches.
        live = rules.snapshot(dest)[0]
        require(
            all(name in live and live[name] == info for name, info in files.items()),
            "新位置的副本已变化 / Active copy changed",
        )
    selected = set(state["selected"]) if restoring else set()
    targets = {}
    for name, info in files.items():
        if info is None or (restoring and name in existing):
            continue
        path = mg.member(origin, name)
        if restoring:
            require(mg.signature(name) in selected, "未授权恢复此文件 / Not part of this release")
            require(not mg.present(path), "Restore conflict")
        elif path.lstat().st_file_attributes & 7 or not info[0]:
            continue  # hidden, system, read-only and empty files stay on the source disk
        targets[name] = info
    require(restoring or targets, "没有可以安全释放的文件 / No eligible files")
    if not restoring:
        require(
            len(json.dumps(db)) + 70 * len(targets) + 4096 < 15 * 2**20,
            "Insufficient journal capacity",
        )
    total = sum(info[0] for info in targets.values())
    need = 0
    if restoring or copy_backup:
        need = required if targets else 0
        if need:
            rules.enough({(origin if restoring else backup).drive.upper(): need}, cfg)
    ids = {name: mg.file_id(mg.member(origin, name)) for name in targets} if not restoring else {}
    at = int(token.split(".", 1)[0]) if token is not None else int(time.time())
    require(0 <= time.time() - at <= cleanup.TTL, "Preview expired")
    key = mg.signature(
        [
            at,
            q,
            db,
            cfg,
            rules.identity(backup),
            rules.tree_scope(origin, existing),
            mg.signature(existing),
            sorted(targets),
            ids,
            need,
            None if restoring else rules.tree_scope(dest, live),
        ]
    )
    expected = f"{at}.{key}"
    result = dict(
        action=q["verb"],
        count=len(targets),
        bytes=total,
        batch=batch["batch"],
        source=str(origin),
        destination=str(dest),
        backup=str(backup),
        required_free=need,
    )
    if token is None:
        en = q.get("lang") == "en"
        if restoring:
            msg = (
                "Restore missing originals only. Keep backup and active location."
                if en
                else "只补回缺失原件。保留备份，不切换当前保存位置。"
            )
        else:
            msg = (
                "Remove verified originals only after checking the active copy and separate backup. "
                "Confirm the app works at the new location first."
                if en
                else "请先确认新位置能正常使用。核实新位置与独立备份后，仅移除以下原目录中的已核实文件。可恢复原件。"
            )
        label = (
            ("Original", "Active", "Backup", "Extra disk space")
            if en
            else ("原目录", "使用中", "备份", "另需空间")
        )
        summary = (
            f"{msg}\n\n{b.app}   {len(targets)}  ·  {total:,} bytes\n"
            f"{label[0]}  {origin}\n{label[1]}  {dest}\n{label[2]}  {backup}\n{label[3]}  {need:,} bytes"
        )
        return dict(result, token=expected, summary=summary)
    require(token == expected, "已超出确认范围或数据已变化 / Recheck the selection")
    before = shutil.disk_usage(origin.anchor).free
    if copy_backup:
        rules.create(backup.parent)
        mg.copy_tree(origin, backup, files)
    if not restoring:
        require(mg.manifest(backup) == files and mg.manifest(origin) == files, "Backup changed")
        state = dict(
            status="releasing",
            backup=str(backup),
            id=mg.file_id(backup),
            selected=sorted(mg.signature(name) for name in targets),
        )
        item["offload"] = state
    else:
        state["status"] = "restoring"
    require(len(json.dumps(db)) < 15 * 2**20, "Insufficient journal capacity")
    operations.save(rules.history_file(), db)
    b.idle()
    require(restoring or b.read()[0] == item["after"], "App location changed")
    for name, info in targets.items():
        path, saved = mg.member(origin, name), mg.member(backup, name)
        require(
            locations.plain_path(path.parent)
            and locations.plain_path(backup)
            and mg.file_id(origin) == item["source_id"][1]
            and mg.file_id(backup) == state["id"],
            "A parent folder was replaced",
        )
        with mg.pinned_parent(path), mg.pinned_parent(saved), staging.read_guard(saved, info):
            if restoring:
                require(not mg.present(path), "Restore name conflict")
                if not ctypes.windll.kernel32.CopyFileW(str(saved), str(path), True):
                    raise ctypes.WinError()
            else:
                require(
                    mg.file_id(dest) == item["active_id"]
                    and locations.plain_path(dest)
                    and locations.plain_path(path)
                    and mg.file_id(path) == ids[name],
                    "Path or original replaced",
                )
                active = mg.member(dest, name)
                with mg.pinned_parent(active), staging.read_guard(active, info):
                    mg.remove_verified(path, info, ids[name][:2])
    if restoring:
        require(mg.manifest(origin) == files, "Recovery incomplete. Keep the backup.")
        del item["offload"]
        item["restored_originals"] = True
    else:
        state["status"] = "released"
    operations.save(rules.history_file(), db)
    after = shutil.disk_usage(origin.anchor).free
    return dict(
        result,
        status="restored" if restoring else "released",
        free_before=before,
        free_after=after,
        measured_drives=dict(space.drives()),
        delta=after - before,
    )
