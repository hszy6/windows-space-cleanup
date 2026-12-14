"""Explicit, time-limited cleanup previews for a closed list of locations."""

import ctypes
import hashlib
import json
import os
import shutil
import stat
import subprocess
import time
from ctypes import wintypes as wt
from pathlib import Path

from audit import BLOCK, plain
from preferences import excluded, protected

# Group, relative to LocalAppData, suffix, recursion, minimum age, application.
RULES = {
    "temp": ("Temp", ".tmp", False, 30, None),
    "temp-tree": ("Temp", ".tmp", True, 30, None),
    "dumps": ("CrashDumps", ".dmp", False, 30, None),
    "npm-logs": ("npm-cache/_logs", ".log", False, 30, "node.exe"),
}
# Additional groups are quarantine-only, never accepted by clean().
LOGS = {
    "wechat-logs": ("Tencent/xwechat/log", "Weixin.exe", "微信"),
    "wecom-logs": ("Tencent/WXWork/Log", "WXWork.exe", "企业微信"),
    "qq-logs": ("QQ/log", "QQ.exe", "QQ"),
    "meeting-logs": ("Tencent/WeMeet/Global/Logs", "WeMeetApp.exe", "腾讯会议"),
    "vscode-logs": ("Code/logs", "Code.exe", "VS Code"),
    "cursor-logs": ("Cursor/logs", "Cursor.exe", "Cursor"),
    "antigravity-logs": ("Antigravity/logs", "Antigravity.exe", "Antigravity"),
    "zoom-logs": ("Zoom/logs", "Zoom.exe", "Zoom"),
    "obs-logs": ("obs-studio/logs", "obs64.exe", "OBS Studio"),
}
ALL = {**RULES, **{k: (p, ".log", True, 30, app) for k, (p, app, _) in LOGS.items()}}
TTL = 900


def running(name, processes=None):
    if not name:
        return False
    if processes is not None and "names" in processes:
        return name.casefold() in processes["names"]
    import csv

    directory = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetSystemDirectoryW(directory, len(directory)):
        raise OSError("System directory unavailable")
    output = subprocess.check_output(
        [str(Path(directory.value) / "tasklist.exe"), "/FO", "CSV", "/NH"],
        timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ).decode("mbcs", "replace")
    rows = [r for r in csv.reader(output.splitlines()) if len(r) >= 2 and r[1].isdigit()]
    if not rows:
        raise OSError("Process list unavailable")
    names = {r[0].casefold() for r in rows}
    if processes is not None:
        processes["names"] = names
    return name.casefold() in names


def location(group, recovery=False):
    buf = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 28, None, 0, buf) != 0:
        return None
    local = Path(buf.value)
    if group in LOGS:
        if ctypes.windll.shell32.SHGetFolderPathW(None, 26, None, 0, buf) != 0:
            return None
        local = Path(buf.value)
    root = local / ALL[group][0]
    try:
        if (
            local != Path.home() / ("AppData/Roaming" if group in LOGS else "AppData/Local")
            or local.drive.upper() != "C:"
            or not plain(local)
        ):
            return None
        if recovery:
            return root
        if not plain(root) or not root.is_dir():
            return None
        if group.startswith("temp") and root != Path(os.environ.get("TEMP", "")):
            return None
        return root
    except OSError:
        return None


def identity(path, suffix, cutoff):
    s = path.lstat()
    created = s.st_birthtime_ns if hasattr(s, "st_birthtime_ns") else s.st_ctime_ns
    if (
        stat.S_ISREG(s.st_mode)
        and (not suffix or path.suffix.lower() == suffix)
        and not s.st_file_attributes & (BLOCK | 7 | 0x4000)
        and s.st_nlink == 1
        and s.st_size > 0
        and s.st_ino
        and max(created, s.st_mtime_ns) < cutoff * 1_000_000_000
    ):
        return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, created]


def snapshot(group, at, cfg=None, processes=None):
    root = location(group)
    _, suffix, recursive, days, process = ALL[group]
    cfg = cfg or {}
    days = max(days, cfg.get("retention_days", 30))
    exclude = [*cfg.get("exclude", [])]
    if cfg.get("quarantine_dir"):
        exclude.append(cfg["quarantine_dir"])
    items = {}
    info = dict(
        group=group,
        enabled=False,
        count=0,
        bytes=0,
        token=None,
        errors=0,
        days=days,
        recursive=recursive,
        suffix=suffix,
        process=process,
    )
    if not root:
        return items, dict(info, reason="missing_or_nonstandard")
    if excluded(root, exclude) or protected(root):
        return items, dict(info, reason="protected")
    info["path"] = str(root)
    try:
        if process and running(process, processes):
            return items, dict(info, reason="close_application")
    except (OSError, subprocess.SubprocessError):
        return items, dict(info, reason="cannot_check_application")
    pending = [root]
    from scanning import poll

    while pending:
        poll()
        current = pending.pop()
        try:
            if not plain(current):
                continue
            if cfg.get("goal_scope"):
                import staging

                # A development project can be unpacked inside a temporary folder.
                if staging.project(current) or any(
                    part.casefold() in staging.PRIVATE for part in current.relative_to(root).parts
                ):
                    continue
            for p in current.iterdir():
                try:
                    if excluded(p, exclude) or protected(p):
                        continue
                    s = p.lstat()
                    if s.st_file_attributes & (BLOCK | 7 | 0x4000):
                        continue
                    if recursive and stat.S_ISDIR(s.st_mode):
                        pending.append(p)
                    else:
                        key = identity(p, suffix, at - days * 86400)
                        if (
                            key
                            and cfg.get("goal_scope")
                            and (
                                s.st_file_attributes & (0x200 | 0x800)
                                or not staging.unlocked(p, require_storage=True)
                            )
                        ):
                            continue
                        if key:
                            items[str(p)] = key
                except OSError:
                    info["errors"] += 1
        except OSError:
            info["errors"] += 1
    info.update(enabled=True, count=len(items), bytes=sum(v[2] for v in items.values()))
    if items:
        text = json.dumps(
            ["permanent", group, at, days, list(map(str, exclude)), items], sort_keys=True
        )
        info.update(token=f"{at}." + hashlib.sha256(text.encode()).hexdigest(), expires=at + TTL)
    return items, info


def preview(group, details=False, cfg=None, processes=None):
    items, info = snapshot(group, int(time.time()), cfg, processes)
    if details:
        info["files"] = [dict(path=p, bytes=v[2]) for p, v in sorted(items.items())]
    return info


def remove_checked(p, key, suffix, cutoff):
    # Exclusive handle binds deletion to the checked file and skips in-use files.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE]
    create.restype = wt.HANDLE
    handle = create(str(p), 0x10000 | 0x80, 0, None, 3, 0x00200000, None)
    if handle == wt.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if identity(p, suffix, cutoff) != key:
            return False
        delete = wt.BOOL(True)
        if not kernel.SetFileInformationByHandle(
            wt.HANDLE(handle), 4, ctypes.byref(delete), ctypes.sizeof(delete)
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        return True
    finally:
        kernel.CloseHandle(wt.HANDLE(handle))


def clean(group, token, cfg=None):
    if group not in RULES:
        raise ValueError("Quarantine only")
    at = int(token.split(".", 1)[0])
    if not 0 <= time.time() - at <= TTL:
        raise ValueError("Preview expired. No changes.")
    items, plan = snapshot(group, at, cfg)
    if not items or plan["token"] != token:
        raise ValueError("Preview changed or unavailable. No changes.")
    _, suffix, _, days, process = RULES[group]
    days = plan["days"]
    root = Path(plan["path"])
    before = shutil.disk_usage(root).free
    removed = size = 0
    for i, (name, key) in enumerate(items.items()):
        p = Path(name)
        try:
            if process and i % 32 == 0 and running(process):
                break
            if (
                p.is_relative_to(root)
                and location(group) == root
                and plain(p.parent)
                and remove_checked(p, key, suffix, at - days * 86400)
            ):
                removed += 1
                size += key[2]
        except subprocess.SubprocessError:
            break
        except OSError:
            continue
    return dict(
        group=group,
        removed=removed,
        logical_bytes=size,
        skipped=len(items) - removed,
        scan_errors=plan["errors"],
        free_before=before,
        free_after=shutil.disk_usage(root).free,
    )
