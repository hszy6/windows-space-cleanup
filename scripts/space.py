"""Windows 10/11, Python 3.10+. No external packages."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import time
import winreg

SHELL = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
DOWNLOAD = "{374DE290-123F-4565-9164-39C4925E467B}"
BLOCK = 0x400 | 0x1000 | 0x40000 | 0x400000  # reparse, offline, recall


def setting(key, name, fallback):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            value = winreg.QueryValueEx(handle, name)[0]
        return Path(os.path.expandvars(value))
    except (OSError, TypeError):
        return fallback


def plain(path):
    return (path.is_absolute() and len(path.drive) == 2 and '..' not in path.parts
            and all(not x.lstat().st_file_attributes & BLOCK for x in [*reversed(path.parents), path]))


def measure(path):
    result = dict(path=str(path), skipped=0)
    try:
        if (not path.is_absolute() or len(path.drive) != 2 or ".." in path.parts
                or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) != 3):
            return dict(result, status="remote_or_relative")
        if not plain(path):
            return dict(result, status="link_or_offline", target=str(path.resolve()))
        if not path.is_dir():
            return dict(result, status="not_directory")
    except FileNotFoundError:
        return dict(result, status="missing")
    except (OSError, RuntimeError):
        return dict(result, status="unavailable")
    pending, total, count = [path], 0, 0
    while pending:
        try:
            with os.scandir(pending.pop()) as entries:
                for e in entries:
                    try:
                        s = e.stat(follow_symlinks=False)
                        if s.st_file_attributes & BLOCK:
                            result["skipped"] += 1
                        elif stat.S_ISDIR(s.st_mode):
                            pending.append(e.path)
                        elif stat.S_ISREG(s.st_mode):
                            total += s.st_size
                            count += 1
                    except OSError:
                        result["skipped"] += 1
        except OSError:
            result["skipped"] += 1
    return dict(result, status="partial" if result["skipped"] else "ok", files=count, bytes=total)


def locations():
    home = Path.home()
    local = Path(os.environ["LOCALAPPDATA"])
    roaming = Path(os.environ["APPDATA"])
    docs = setting(SHELL, "Personal", home/"Documents")
    paths = {
        "Downloads": setting(SHELL, DOWNLOAD, home/"Downloads"),
        "Desktop": setting(SHELL, "Desktop", home/"Desktop"),
        "QQ-standard": docs/"Tencent Files", "WeCom-standard": docs/"WXWork",
        "WeChat-standard": docs/"WeChat Files", "Weixin-standard": docs/"xwechat_files",
        "Weixin-components": roaming/"Tencent/xwechat", "WeCom-components": roaming/"Tencent/WXWork",
        "LocalTemp": local/"Temp", "UserTemp": Path(os.environ.get("TEMP", local/"Temp")),
        "Chrome-default": local/"Google/Chrome/User Data/Default/Cache",
        "Edge-default": local/"Microsoft/Edge/User Data/Default/Cache",
        "Codex": Path(os.environ.get("CODEX_HOME", home/".codex")),
        "Codex-work": docs/"Codex", "Codex-runtime": home/".cache/codex-runtimes",
        "Docker": local/"Docker", "WSL-standard": local/"wsl",
        "npm-standard": local/"npm-cache", "pip": Path(os.getenv("PIP_CACHE_DIR", local/"pip/Cache")),
        "uv": Path(os.getenv("UV_CACHE_DIR", local/"uv/cache")),
        "Ollama": Path(os.getenv("OLLAMA_MODELS", home/".ollama/models")),
        "HF": Path(os.getenv("HF_HOME", home/".cache/huggingface")),
        "Torch": Path(os.getenv("TORCH_HOME", home/".cache/torch")),
    }
    config = roaming/"Tencent/xwechat/config"
    try:
        if plain(config):
            for i, ini in enumerate(config.glob("*.ini")):
                if not plain(ini) or ini.stat().st_size > 2048:
                    continue
                try:
                    base = Path(ini.read_text(encoding="utf-8-sig").strip())
                    if base.is_absolute() and len(base.drive) == 2 and ".." not in base.parts:
                        data = base if base.name.lower() == "xwechat_files" else base/"xwechat_files"
                        if data not in paths.values():
                            paths[f"Weixin-config-{i}"] = data
                except (OSError, ValueError):
                    continue
    except OSError:
        pass
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Lxss") as key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                with winreg.OpenKey(key, winreg.EnumKey(key, i)) as sub:
                    paths[f"WSL-{i}"] = Path(winreg.QueryValueEx(sub, "BasePath")[0])
    except OSError:
        pass
    return paths


def drives():
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        root = letter + ":\\"
        if ctypes.windll.kernel32.GetDriveTypeW(root) == 3:
            try:
                yield root, shutil.disk_usage(root)._asdict()
            except OSError:
                continue


def safe_temp():
    # Use the Windows shell LocalAppData value, never a user-supplied cleanup path.
    buf = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 28, None, 0, buf) != 0:
        return None
    root = Path(buf.value)/"Temp"
    try:
        if (root == Path.home()/"AppData/Local/Temp" and root.drive.upper() == "C:"
                and root == Path(os.environ.get("TEMP", "")) and plain(root) and root.is_dir()):
            return root
    except OSError:
        pass
    return None


def candidate(p, cutoff):
    s = p.lstat()
    if (p.suffix.lower() == ".tmp" and stat.S_ISREG(s.st_mode)
            and not s.st_file_attributes & (BLOCK | 7 | 0x4000)
            and s.st_nlink == 1 and max(s.st_birthtime if hasattr(s, "st_birthtime") else s.st_ctime, s.st_mtime) < cutoff):
        return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns,
                s.st_birthtime_ns if hasattr(s, "st_birthtime_ns") else s.st_ctime_ns)


def preview(root, cutoff):
    items = {}
    if root:
        try:
            entries = list(root.iterdir())
        except OSError:
            return {}, dict(enabled=False, count=0, bytes=0, token=None)
        for p in entries:
            try:
                key = candidate(p, cutoff)
                if key:
                    items[str(p)] = key
            except OSError:
                continue
    token = hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()
    return items, dict(enabled=bool(root), count=len(items), bytes=sum(v[2] for v in items.values()),
                       token=token if items else None)


def clean(token):
    root = safe_temp()
    cutoff = time.time() - 30*86400
    items, plan = preview(root, cutoff)
    if not items or not token or plan["token"] != token:
        raise SystemExit("No matching preview. Nothing removed.")
    removed = size = 0
    for name, key in items.items():
        p = Path(name)
        try:
            if p.parent == root == safe_temp() and candidate(p, cutoff) == key:
                p.unlink()
                removed += 1
                size += key[2]
        except OSError:
            continue
    return dict(removed=removed, logical_bytes=size, skipped=len(items)-removed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delete-approved-temp", metavar="PREVIEW_TOKEN")
    args = parser.parse_args()
    if args.delete_approved_temp is not None:
        report = clean(args.delete_approved_temp)
    else:
        sizes = {}
        for label, path in locations().items():
            if path in sizes:
                sizes[path]["labels"].append(label)
            else:
                sizes[path] = dict(measure(path), labels=[label])
        report = dict(drives=dict(drives()), folders=list(sizes.values()),
                      temp_preview=preview(safe_temp(), time.time()-30*86400)[1])
    print(json.dumps(report, ensure_ascii=True))


if __name__ == "__main__":
    main()
