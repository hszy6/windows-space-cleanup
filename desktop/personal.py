"""Known attachment subfolders only. Never redirect a messenger's account or database."""

import os
import stat
from pathlib import Path

import adapters
import locations
import migration as mg
import preferences
import space
import staging
from locations import local_path, plain_path
from migration import require

# Names and paths come from discovery, never from a UI request or the journal.
CHAT = {
    "wechat": ("微信", "xwechat_files", r"wxid_[\w-]+", ["msg/file"], ("Weixin.exe", "WeChat.exe")),
    "legacy": (
        "微信",
        "WeChat Files",
        r"wxid_[\w-]+",
        ["FileStorage/File"],
        ("WeChat.exe", "Weixin.exe"),
    ),
    "qq": (
        "QQ",
        "Tencent Files",
        r"[0-9]{5,16}",
        ["FileRecv", "nt_qq/nt_data/File"],
        ("QQ.exe", "QQNT.exe"),
    ),
    "wecom": (
        "企业微信",
        "WXWork",
        r"[0-9]{4,24}",
        ["Cache/File"],
        ("WXWork.exe", "WXWorkWeb.exe"),
    ),
}
CODEX = ("Codex.exe", "codex-cli.exe", "codex-app-server.exe")
SKIP = (ValueError, OSError)


def junction(p):
    """Resolve a single existing local junction for reporting, never for recursive discovery."""
    require(plain_path(p.parent), "Missing parent")
    if not mg.present(p) or p.lstat().st_reparse_tag != stat.IO_REPARSE_TAG_MOUNT_POINT:
        return None
    target = local_path(os.readlink(p).removeprefix("\\\\?\\"))
    require(plain_path(target) and target.is_dir(), "Unverified link")
    mg.check_link(p, target)
    return target


class PersonalFolder(locations.Binding):
    def read(self):
        target = junction(self.default)
        if target is None:
            require(plain_path(self.default) and self.default.is_dir(), "Original unavailable")
        return str(target or self.default), None

    def value(self, path):
        return str(path)

    def current(self, raw):
        return local_path(raw)

    def write(self, before, after, stamp):
        raise ValueError("Use verified migration only")

    def job(self, item):
        require(str(self.default) == item["source"], "Unknown personal folder")
        job = mg.Migration(self.default, local_path(item["destination"]))
        job.idle = self.idle
        return job


def documents():
    return space.setting(space.SHELL, "Personal", Path.home() / "Documents")


def discover(exclude):
    docs = documents()
    if docs != Path.home() / "Documents" or preferences.excluded(docs, exclude):
        return
    try:
        if not plain_path(docs):
            return
    except SKIP:
        return
    workspace = docs / "Codex"
    if not preferences.excluded(workspace, exclude, True) and (
        mg.present(workspace) or mg.present(docs / "Codex.wsc-original")
    ):
        yield PersonalFolder(
            "codex-work", "Codex", "workspace", "Workspace", processes=CODEX, default=workspace
        )
    for kind, (app, folder, accounts, suffixes, processes) in CHAT.items():
        root = docs / folder
        try:
            if preferences.excluded(root, exclude) or not plain_path(root):
                continue
        except SKIP:
            continue
        for account in adapters.children(root, accounts):
            if preferences.excluded(account, exclude):
                continue
            for suffix in suffixes:
                source = account / suffix
                if preferences.excluded(source, exclude, True):
                    continue
                try:
                    if not plain_path(source.parent):
                        continue
                    if not (
                        mg.present(source)
                        or mg.present(source.with_name(source.name + ".wsc-original"))
                    ):
                        continue
                except SKIP:
                    continue
                code = mg.signature(str(source).casefold())[:12]
                yield PersonalFolder(
                    kind + "-" + code,
                    app,
                    "apps",
                    "Attachments",
                    kind + "-" + code,
                    processes,
                    default=source,
                )


def reserved(src, dst):
    return (
        dst,
        dst.with_name(dst.name + ".wsc-state"),
        src.with_name(src.name + ".wsc-original"),
        src.with_name(src.name + ".wsc-pending"),
        src.with_name(src.name + ".wsc-restored"),
    )


def inspect(binding, row, avoid, processes):
    src = binding.default
    dst = Path(row["destination"])
    row.update(mode="link", source=str(src), optional=True)
    require(not preferences.excluded(src, avoid, True), "Protected source")
    raw, _ = binding.read()
    if raw != str(src):
        row["source"] = raw
        # A portable install inside an existing workspace blocks writes, not read-only recognition.
        if (
            binding.key == "codex-work"
            and Path(raw) == dst
            and dst.drive.upper() != src.drive.upper()
            and Path(__file__).resolve().is_relative_to(dst)
            and not preferences.excluded(
                dst, [p for p in avoid if Path(p) != Path(__file__).resolve().parents[1]], True
            )
        ):
            row["status"] = "matched"
            return row
        require(
            Path(raw).drive.upper() != src.drive.upper()
            and not preferences.excluded(Path(raw), avoid, True),
            "Unverified personal data target",
        )
        row["status"] = "matched" if Path(raw) == dst else "elsewhere"
        return row
    if binding.field == "ExistingProject":
        require(
            not any(mg.present(src / name) for name in (".git", ".hg", ".svn", ".env", ".ssh")),
            "Protected project",
        )
    else:
        require(not staging.project(src), "Project folder")
    require(src.drive.upper() == os.environ["SystemRoot"][:2].upper(), "Custom user profile")
    for p in reserved(src, dst):
        if preferences.excluded(p, avoid, True) or plain_path(p):
            row["status"] = "conflict"
            return row
    binding.idle(processes)
    row["status"] = "ready"
    return row


def verify_contents(files):
    for name in files:
        path = Path(name)
        require(
            path.suffix.lower() not in (".db", ".sqlite", ".sqlite3", ".db-wal", ".db-shm", ".kdbx")
            and path.name.casefold() not in {"auth.json", "credentials.json", ".env", "config.toml"}
            and all(
                part.casefold() not in {".codex", "db_storage", "msgattach", ".git"}
                for part in path.parts
            ),
            "检测到数据库、配置或项目，请取消此项 / Protected data detected",
        )


def switch(binding, item, files):
    job = binding.job(item)
    job.idle()
    require(
        mg.file_id(job.src) == item["source_id"][1]
        and mg.signature(files) == item["digest"]
        and not any(mg.present(p) for p in reserved(job.src, job.dst)),
        "Personal folder changed",
    )
    job.move(files)
    mg.check_link(job.src, job.dst)
    require(job.load()["hash"] == item["digest"], "Migration verification failed")


def recovery(binding, item, apply=None):
    """A cut between the two renames leaves a verified original and no source path."""
    job = binding.job(item)
    if mg.present(job.src) and plain_path(job.src.parent) and not job.src.lstat().st_reparse_tag:
        # Never mistake a recreated folder for a completed rollback.
        original = mg.file_id(job.src) == item["source_id"][1]
        if item.get("restoring") is True:
            require(
                plain_path(job.src)
                and mg.signature(mg.manifest(job.src)) == item.get("restore_digest"),
                "Restored data changed",
            )
        else:
            require(original and not mg.present(job.old), "Original replaced")
        # A crash immediately before switching or just after rolling back can leave
        # only the staging junction. Remove it only after revalidating both ends.
        if mg.present(job.pending):
            data = job.load()
            require(
                data["hash"] == item["digest"] and data["source_id"] == item["source_id"][1],
                "Unknown copy",
            )
            mg.check_link(job.pending, job.dst)
            stamp = ["pending", mg.signature(mg.manifest(job.src)), data, 0]
            if apply is not None:
                require(stamp == apply, "Pending copy changed")
                job.idle()
                mg.check_link(job.pending, job.dst)
                job.pending.rmdir()
            return stamp
        require(apply is None, "Expected junction is missing")
        return None
    data = job.load()
    require(
        data["hash"] == item["digest"]
        and data["source_id"] == item["source_id"][1]
        and mg.file_id(job.old) == data["source_id"]
        and plain_path(job.old)
        and mg.signature(mg.manifest(job.old)) == data["hash"],
        "原件已变化，请核对副本 / Original changed",
    )
    action = "rollback" if mg.present(job.src) else "recover"
    preview = job.run(action)
    # A fresh token includes the current time. Bind the batch to the actual data as well.
    stamp = [action, mg.signature(mg.manifest(job.dst)), data, preview.get("required_free", 0)]
    if apply is not None:
        require(stamp == apply, "Live data changed before recovery")
        job.run(action, preview["token"])
        require(
            plain_path(job.src) and mg.signature(mg.manifest(job.src)) == stamp[1],
            "Verify restored files",
        )
    return stamp


def overrides(exclude):
    custom = {}
    for key, path in space.chat_locations(exclude).items():
        kind = "qq" if key == "QQ-config" else "wechat"
        app, folder, *_ = CHAT[kind]
        if path != documents() / folder:
            custom.setdefault(app, []).append(path)
    return custom


def guidance(rows, exclude, custom):
    """Never treat configured paths or pre-existing junctions as write targets."""
    docs = documents()
    system = Path(os.environ["SystemRoot"]).drive.upper()
    notes = []
    seen = set()
    for app, folder, *_ in CHAT.values():
        root = docs / folder
        for candidate in [root, *custom.get(app, ())]:
            if (app, candidate) in seen or preferences.excluded(candidate, exclude):
                continue
            seen.add((app, candidate))
            try:
                local_path(str(candidate))
                target = junction(candidate) or candidate
                if (
                    preferences.excluded(target, exclude)
                    or not plain_path(target)
                    or not target.is_dir()
                ):
                    continue
                if target.drive.upper() != system:
                    if (app, target) not in {(r["app"], Path(r["source"])) for r in rows}:
                        rows.append(
                            dict(
                                key="observed-" + mg.signature([app, str(target)])[:16],
                                app=app,
                                group="chat",
                                status="elsewhere",
                                source=str(target),
                                mode="observe",
                                optional=True,
                            )
                        )
                elif not any(
                    r["group"] == "apps"
                    and r["app"] == app
                    and Path(r["source"]).is_relative_to(candidate)
                    for r in rows
                ):
                    notes.append(dict(app=app, path=str(target), kind="chat"))
            except SKIP:
                continue
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    try:
        local_path(str(home))
        if not preferences.excluded(home, exclude):
            target = junction(home) or home
            if not preferences.excluded(target, exclude) and plain_path(target):
                notes.append(dict(app="Codex", path=str(target), kind="account"))
    except SKIP:
        pass
    return notes
