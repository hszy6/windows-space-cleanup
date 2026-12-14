"""User-selected Downloads only. Separate private NTFS storage, no purge operation."""

import contextlib
import ctypes
import os
import re
import shutil
import stat
import time
import uuid
from ctypes import wintypes
from pathlib import Path

import migration as mg
import operations
import preferences
import scanning
import vault
from audit import BLOCK, plain
from migration import require

MIB = 1024**2
KINDS = {
    "installers": {".exe", ".msi", ".msix", ".msixbundle", ".appx", ".appxbundle"},
    "archives": {".zip", ".7z", ".rar", ".tar", ".gz", ".bz2", ".xz"},
    "video": {".mp4", ".mov", ".mkv", ".webm", ".avi", ".wmv"},
}
MARKERS = (
    ".git",
    ".hg",
    ".svn",
    "package.json",
    "pyproject.toml",
    "Cargo.toml",
    "go.mod",
    "pom.xml",
    "CMakeLists.txt",
)
PRIVATE = {
    "tencent files",
    "wechat",
    "qq",
    "wecom",
    "xwechat",
    "企业微信",
    "聊天记录",
    "工作文件",
    "xwechat_files",
    "wechat files",
    "wxwork",
    "node_modules",
    "venv",
    ".venv",
    "models",
    "projects",
    "pictures",
    "photos",
    "documents",
    "onedrive",
    "工作",
    "项目",
    "照片",
    "文档",
    "微信",
}
SKIP = BLOCK | 7 | 0x4000 | 0x200 | 0x800
LIMIT = 500


def downloads():
    # Windows FOLDERID_Downloads respects the user's actual redirected location.
    uid = (ctypes.c_byte * 16).from_buffer_copy(
        uuid.UUID("374de290-123f-4565-9164-39c4925e467b").bytes_le
    )
    result = ctypes.c_wchar_p()
    require(
        ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(uid), 0, None, ctypes.byref(result))
        == 0,
        "Downloads unavailable",
    )
    try:
        return Path(result.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(result)


def volume_root(drive):
    require(isinstance(drive, str) and re.fullmatch("[A-Z]:", drive), "Invalid destination")
    return Path(drive + "\\")


def identity(path):
    s = path.lstat()
    return [
        s.st_dev,
        s.st_ino,
        s.st_size,
        s.st_mtime_ns,
        getattr(s, "st_birthtime_ns", s.st_ctime_ns),
    ]


def open_file(path, access, share):
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    create = k.CreateFileW
    create.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    create.restype = wintypes.HANDLE
    return k, create(str(path), access, share, None, 3, 0x00200000, None)


def unlocked(path, require_storage=False):
    # A freshly closed download can briefly be in use. Never relax the share mode.
    for delay in (0, 0.02, 0.06):
        if delay:
            time.sleep(delay)
        k, handle = open_file(path, 0x80010000, 0)
        if handle != wintypes.HANDLE(-1).value:
            try:
                if not require_storage:
                    return True
                # FILE_STANDARD_INFO starts with AllocationSize. A resident stream
                # may have logical bytes without any data clusters to release.
                info = (ctypes.c_longlong * 3)()
                return bool(
                    k.GetFileInformationByHandleEx(
                        wintypes.HANDLE(handle), 1, ctypes.byref(info), ctypes.sizeof(info)
                    )
                    and info[0] > 0
                )
            finally:
                k.CloseHandle(wintypes.HANDLE(handle))
        if ctypes.get_last_error() != 32:
            break
    return False


@contextlib.contextmanager
def read_guard(path, expected):
    # Keep the verified main stream and ADS readable but deny writers/deletion
    # throughout the final check and source removal.
    with contextlib.ExitStack() as stack:
        for name in expected[2]:
            k, handle = open_file(str(path) + name, 0x80000000, 1)
            if handle == wintypes.HANDLE(-1).value:
                raise ctypes.WinError(ctypes.get_last_error())
            stack.callback(k.CloseHandle, wintypes.HANDLE(handle))
        require(vault.fingerprint(path) == expected, "Changed backup")
        yield


def safe_location(path, root, exclude):
    return (
        path.is_relative_to(root)
        and not preferences.protected(path)
        and not preferences.excluded(path, exclude)
        and not any(
            p.casefold() in PRIVATE or p.casefold().startswith("spacecleanup-hold-")
            for p in path.parts
        )
        and not any(
            c in str(path) for c in "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
        )
    )


def project(folder):
    return any(mg.present(folder / name) for name in MARKERS)


def root_for(drive, exclude):
    root = downloads()
    mg.validate_name(root)
    require(
        root.drive.upper() == drive
        and root != Path.home()
        and safe_location(root, root, exclude)
        and plain(root)
        and root.is_dir()
        and not project(root),
        "Downloads unavailable or protected",
    )
    mg.volume(root)
    return root


def kind_of(p):
    return next((k for k, v in KINDS.items() if p.suffix.lower() in v), None)


def inspect(p, root, exclude):
    mg.validate_name(p)
    require(safe_location(p, root, exclude) and plain(p) and kind_of(p), "Protected download")
    s = p.lstat()
    require(
        stat.S_ISREG(s.st_mode)
        and not s.st_file_attributes & SKIP
        and s.st_nlink == 1
        and s.st_ino
        and unlocked(p, require_storage=True),
        "File unavailable or open",
    )
    key = identity(p)
    overhead = sum(os.stat(str(p) + stream).st_size + 4096 for stream in mg.streams(p))
    require(key == identity(p), "File changed")
    return key, overhead


def candidates(root, minimum, exclude, protect):
    entries = []
    skipped = 0
    todo = [root]
    while todo:
        folder = todo.pop()
        try:
            if not plain(folder) or project(folder):
                skipped += 1
                continue
            for p in folder.iterdir():
                scanning.poll()
                try:
                    if not safe_location(p, root, exclude):
                        skipped += 1
                        continue
                    s = p.lstat()
                    if s.st_file_attributes & SKIP:
                        skipped += 1
                    elif stat.S_ISDIR(s.st_mode):
                        todo.append(p)
                    elif s.st_size >= minimum * MIB and kind_of(p) and kind_of(p) not in protect:
                        key, extra = inspect(p, root, exclude)
                        entries.append(
                            dict(
                                id=mg.signature([str(p), key]),
                                kind=kind_of(p),
                                path=str(p),
                                bytes=key[2],
                                required=key[2] + extra + 8192,
                            )
                        )
                except (OSError, ValueError):
                    skipped += 1
        except OSError:
            skipped += 1
    entries.sort(key=lambda row: (-row["bytes"], row["id"]))
    return entries[:LIMIT], skipped, max(0, len(entries) - LIMIT)


def journal():
    return operations.home() / "download-holds-v1"


def folder_for(drive, batch):
    require(
        isinstance(batch, str) and re.fullmatch("[a-f0-9]{32}", batch), "Invalid download batch"
    )
    return volume_root(drive) / ("SpaceCleanup-Hold-" + batch)


def batch_path(batch):
    require(
        isinstance(batch, str) and re.fullmatch("[a-f0-9]{32}", batch), "Invalid download batch"
    )
    return journal() / (batch + ".json")


def load(batch):
    require(plain(journal()), "Unsafe download journal")
    ref = operations.read(batch_path(batch), None)
    require(isinstance(ref, dict), "Missing download batch")
    folder = folder_for(ref["drive"], batch)
    require(
        plain(folder) and mg.file_id(folder) == ref["identity"], "Storage volume or folder changed"
    )
    receipt = operations.read(folder / "receipt.json", None)
    require(
        isinstance(receipt, dict)
        and mg.signature(receipt) == ref["digest"]
        and receipt["version"] == 1
        and receipt["batch"] == batch
        and receipt["drive"] == ref["drive"],
        "Invalid download receipt",
    )
    return folder, receipt


def batches(private=False):
    rows = []
    if not mg.present(journal()):
        return rows
    require(plain(journal()), "Unsafe download journal")
    for file in journal().glob("*.json"):
        try:
            folder, record = load(file.stem)
            status = (
                "complete"
                if mg.present(folder / "complete")
                else "partial"
                if mg.present(folder / "ready")
                else "interrupted"
            )
            row = dict(
                batch=file.stem,
                drive=record["drive"],
                status=status,
                created=record["created"],
                count=len(record["entries"]),
                bytes=sum(x["fingerprint"][0] for x in record["entries"]),
            )
            if private:
                row["destination"] = str(folder)
            rows.append(row)
        except (ValueError, KeyError, TypeError, OSError, IndexError):
            rows.append(dict(batch=file.stem, status="inspect_manually"))
    return sorted(rows, key=lambda r: r.get("created", 0), reverse=True)


def validate_destination(drive, root, exclude):
    target = volume_root(drive)
    mg.volume(target)
    require(
        plain(target)
        and os.stat(root).st_dev != os.stat(target).st_dev
        and not preferences.excluded(target, exclude),
        "Choose another local NTFS volume",
    )
    return target


def check_member(p, root, exclude):
    require(safe_location(p, root, exclude) and kind_of(p) and p != root, "Unsafe download path")
    mg.validate_name(p)
    for folder in p.parents:
        require(
            plain(folder) and folder.is_dir() and not project(folder), "Download folder changed"
        )
        if folder == root:
            break


def entry(row, root, exclude):
    p = Path(row["path"])
    check_member(p, root, exclude)
    key, extra = inspect(p, root, exclude)
    require(mg.signature([str(p), key]) == row["id"], "Selection changed")
    fingerprint = vault.fingerprint(p)
    require(key == identity(p), "Download changed")
    return dict(
        relative=str(p.relative_to(root)),
        identity=key,
        parent=mg.file_id(p.parent),
        fingerprint=fingerprint,
        required=key[2] + extra + 8192,
    )


def prepare(rows, source, drive, exclude):
    require(
        0 < len(rows) <= LIMIT and len({r["id"] for r in rows}) == len(rows),
        "Select individual downloads",
    )
    root = root_for(source, exclude)
    target = validate_destination(drive, root, exclude)
    items = [entry(row, root, exclude) for row in rows]
    required = sum(x["required"] for x in items) + MIB
    require(shutil.disk_usage(target).free > required, "Insufficient destination space")
    return dict(
        root=str(root),
        root_id=mg.file_id(root),
        drive=drive,
        volume=os.stat(target).st_dev,
        entries=items,
        required=required,
    )


def payload(folder, i):
    return folder / f"{i:06d}.hold"


def store(data, exclude, at):
    # No source is removed until all payloads and the indexed receipt have been verified.
    root = Path(data["root"])
    batch = uuid.uuid4().hex
    folder = folder_for(data["drive"], batch)
    require(not preferences.excluded(folder, exclude, True), "Excluded storage location")
    if not mg.present(journal()):
        mg.private_directory(journal())
    require(plain(journal()) and not mg.present(batch_path(batch)), "Unexpected download journal")
    target = validate_destination(data["drive"], root, exclude)
    require(
        os.stat(target).st_dev == data["volume"]
        and shutil.disk_usage(target).free > data["required"],
        "Destination changed or insufficient space",
    )
    mg.private_directory(folder)
    record = dict(data, batch=batch, version=1, created=int(time.time()))
    operations.save(folder / "receipt.json", record)
    operations.save(
        batch_path(batch),
        dict(drive=data["drive"], identity=mg.file_id(folder), digest=mg.signature(record)),
    )
    require(load(batch) == (folder, record), "Invalid receipt")
    items = record["entries"]
    for i, item in enumerate(items):
        src = root / item["relative"]
        check_member(src, root, exclude)
        require(identity(src) == item["identity"], "Changed download")
        vault.copy_verified(src, payload(folder, i), item["fingerprint"])
        for suffix in item["fingerprint"][2]:
            with open(str(payload(folder, i)) + suffix, "r+b") as stream:
                os.fsync(stream.fileno())
    require(
        load(batch) == (folder, record)
        and mg.file_id(root) == data["root_id"]
        and downloads() == root
        and plain(root),
        "Source or receipt changed",
    )
    vault.timestamp(str(at))
    (folder / "ready").touch(exist_ok=False)
    done = 0
    stop_reason = None
    for i, item in enumerate(items):
        try:
            src = root / item["relative"]
            check_member(src, root, exclude)
            require(
                mg.file_id(src.parent) == item["parent"] and identity(src) == item["identity"],
                "Changed file",
            )
            with read_guard(payload(folder, i), item["fingerprint"]):
                mg.remove_verified(src, item["fingerprint"], item["identity"][:2])
            done += 1
        except (ValueError, OSError) as exc:
            stop_reason = "file_busy" if getattr(exc, "winerror", None) == 32 else "check_failed"
            break
    if done == len(items):
        (folder / "complete").touch(exist_ok=False)
    return dict(
        action="stage",
        batch=batch,
        status="complete" if done == len(items) else "partial",
        count=len(items),
        moved=done,
        stop_reason=stop_reason,
        retained=len(items) - done,
        bytes=sum(x["fingerprint"][0] for x in items[:done]),
    )


def restore(batch, cfg, token=None, private=False):
    folder, record = load(batch)
    exclude = [*cfg["exclude"], *cfg["projects"], cfg["quarantine_dir"], str(operations.home())]
    root = root_for(Path(record["root"]).drive.upper(), exclude)
    require(
        str(root) == record["root"] and mg.file_id(root) == record["root_id"],
        "Downloads location changed",
    )
    require(
        not preferences.excluded(folder, exclude, True)
        and plain(folder)
        and mg.present(folder / "ready"),
        "Copy incomplete or excluded storage. Keep the originals and inspect manually.",
    )
    validate_destination(record["drive"], root, exclude)
    work = []
    conflicts = damaged = 0
    for i, item in enumerate(record["entries"]):
        p = root / item["relative"]
        check_member(p, root, exclude)
        require(mg.file_id(p.parent) == item["parent"], "Download parent changed")
        if mg.present(p):
            conflicts += 1
            continue
        try:
            if vault.fingerprint(payload(folder, i)) != item["fingerprint"]:
                damaged += 1
                continue
        except (ValueError, OSError):
            damaged += 1
            continue
        work.append((i, p, item))
    total = sum(x["fingerprint"][0] for _, _, x in work)
    required = sum(x["required"] for _, _, x in work) + MIB
    enough = shutil.disk_usage(root).free > required
    result = dict(
        action="unstage",
        batch=batch,
        count=len(work),
        conflicts=conflicts,
        damaged=damaged,
        bytes=total,
        required_free=required,
        enough_space=enough,
        backup_retained=True,
    )
    if private:
        result.update(
            source=str(folder),
            destination=str(root),
            files=[dict(path=str(p), bytes=x["fingerprint"][0]) for _, p, x in work],
        )
    at = vault.timestamp(token)
    key = vault.ticket("unstage", at, [cfg, record, [i for i, _, _ in work]])
    if token is None:
        return dict(result, token=key if work and enough else None, expires=at + vault.cleanup.TTL)
    require(
        work and enough and key == token and vault.timestamp(token) == at, "Restore preview changed"
    )
    done = 0
    stop_reason = None
    for i, p, item in work:
        try:
            check_member(p, root, exclude)
            require(
                downloads() == root
                and mg.file_id(root) == record["root_id"]
                and not mg.present(p)
                and mg.file_id(p.parent) == item["parent"],
                "Restore conflict",
            )
            vault.copy_verified(payload(folder, i), p, item["fingerprint"])
            done += 1
        except (OSError, ValueError) as exc:
            stop_reason = "file_busy" if getattr(exc, "winerror", None) == 32 else "check_failed"
            break
    return dict(
        result,
        stop_reason=stop_reason,
        completed=done,
        status="complete" if done == len(work) and not conflicts and not damaged else "partial",
    )
