"""Read-only inventory. No cloud recalls or descending through junctions."""

import ctypes
import heapq
import os
import stat
from pathlib import Path

BLOCK = 0x400 | 0x1000 | 0x40000 | 0x400000


def fixed(path):
    return (
        path.is_absolute()
        and len(path.drive) == 2
        and ".." not in path.parts
        and ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == 3
    )


def plain(path):
    return fixed(path) and all(
        not x.lstat().st_file_attributes & BLOCK for x in [*reversed(path.parents), path]
    )


def measure(path, top=0, show_names=False, exclude=(), tree=False):
    import scanning
    from preferences import excluded

    if excluded(path, exclude):
        return dict(path=str(path), status="excluded", skipped=1)
    result = dict(path=str(path), skipped=0, links=0, errors=0, hardlink_duplicates=0)
    try:
        if not fixed(path):
            return dict(result, status="remote_or_relative")
        if not plain(path):
            # Resolve only the immediate link, not its descendants or remote target.
            for component in [*reversed(path.parents), path]:
                attrs = component.lstat().st_file_attributes
                if attrs & BLOCK:
                    if attrs & 0x400:
                        target = os.readlink(component)
                        if target.startswith("\\\\?\\"):
                            target = target[4:]
                        result["target"] = str(Path(target) / path.relative_to(component))
                    break
            return dict(result, status="link_or_offline")
        if not path.is_dir():
            return dict(result, status="not_directory")
    except FileNotFoundError:
        return dict(result, status="missing")
    except (OSError, RuntimeError, ValueError):
        return dict(result, status="unavailable")
    if tree:
        from views import Tree

        index = Tree(path)
    pending = [(path, "", None)]
    seen, largest, buckets = set(), [], {}
    total = count = 0
    while pending:
        current, group, own = pending.pop()
        if own is not None:
            index.finish(current, own)
            continue
        marker = len(pending)
        direct = 0
        try:
            with os.scandir(current) as entries:
                for e, s in scanning.entries(entries, exclude, result, BLOCK):
                    try:
                        if s is None:
                            result["errors"] += 1
                            continue
                        if s.st_file_attributes & BLOCK:
                            result["links"] += 1
                        elif stat.S_ISDIR(s.st_mode):
                            pending.append((e.path, group or e.name, None))
                        elif stat.S_ISREG(s.st_mode):
                            if s.st_nlink > 1 and s.st_ino:
                                key = (s.st_dev, s.st_ino)
                                if key in seen:
                                    result["hardlink_duplicates"] += 1
                                    continue
                                seen.add(key)
                            total += s.st_size
                            direct += s.st_size
                            count += 1
                            if top:
                                bucket = group or "[root files]"
                                buckets[bucket] = buckets.get(bucket, 0) + s.st_size
                                item = (s.st_size, e.path if show_names else bucket)
                                heapq.heappush(largest, item)
                                if len(largest) > top:
                                    heapq.heappop(largest)
                    except OSError:
                        result["errors"] += 1
        except OSError:
            result["errors"] += 1
        if tree:
            pending.insert(marker, (current, group, direct))
    if tree:
        result["tree"] = index.render()
    if top:
        result["by_directory"] = dict(sorted(buckets.items(), key=lambda x: -x[1]))
        result["largest_files"] = [
            dict(bytes=n, **{"path" if show_names else "group": p})
            for n, p in sorted(largest, reverse=True)
        ]
    result["skipped"] = result["links"] + result["errors"] + result.get("excluded", 0)
    return dict(result, status="partial" if result["skipped"] else "ok", files=count, bytes=total)


def extra_locations(exclude=()):
    from preferences import excluded

    home = Path.home()
    local = Path(os.environ["LOCALAPPDATA"])
    roaming = Path(os.environ["APPDATA"])
    defaults = {
        "Videos-standard": home / "Videos",
        "Pictures-standard": home / "Pictures",
        "Music-standard": home / "Music",
        "CrashDumps": local / "CrashDumps",
        "DirectX-cache": local / "D3DSCache",
        "VSCode-cache": roaming / "Code/Cache",
        "Steam-web": local / "Steam/htmlcache",
        "Docker-desktop": roaming / "Docker",
        "LM-Studio": home / ".lmstudio/models",
        "ModelScope": home / ".cache/modelscope",
        "Gradle": home / ".gradle/caches",
        "Conda": home / ".conda/pkgs",
        "NuGet": home / ".nuget/packages",
        "Playwright": local / "ms-playwright",
        "Go-cache": local / "go-build",
        "Go-mod": home / "go/pkg/mod",
        "Yarn": local / "Yarn/Cache",
        "pnpm-standard": local / "pnpm/store",
        "WeGame": roaming / "Tencent/WeGame",
        "QQ-components": roaming / "QQ",
    }
    for label, var in {
        "NuGet": "NUGET_PACKAGES",
        "Playwright": "PLAYWRIGHT_BROWSERS_PATH",
        "Go-cache": "GOCACHE",
        "Go-mod": "GOMODCACHE",
        "Yarn": "YARN_CACHE_FOLDER",
        "ModelScope": "MODELSCOPE_CACHE",
    }.items():
        if os.getenv(var):
            defaults[label] = Path(os.environ[var])
    if os.getenv("GRADLE_USER_HOME"):
        defaults["Gradle"] = Path(os.environ["GRADLE_USER_HOME"]) / "caches"
    for var in ("CONDA_PKGS_DIRS", "HF_HUB_CACHE", "npm_config_cache", "NPM_CONFIG_STORE_DIR"):
        for i, value in enumerate(os.getenv(var, "").split(os.pathsep)):
            if value:
                defaults[f"{var}-{i}"] = Path(value)
    for browser, base in (
        ("Chrome", local / "Google/Chrome/User Data"),
        ("Edge", local / "Microsoft/Edge/User Data"),
    ):
        try:
            if not excluded(base, exclude) and plain(base):
                for profile in base.iterdir():
                    if profile.name == "Default" or profile.name.startswith("Profile "):
                        for name in ("Cache", "Code Cache", "GPUCache"):
                            defaults[f"{browser}-{profile.name}-{name}"] = profile / name
        except OSError:
            continue
    return defaults


def inventory(paths, exclude=()):
    groups = {}
    for label, path in paths.items():
        groups.setdefault(path, []).append(label)
    from concurrent.futures import ThreadPoolExecutor

    import scanning

    def one(item):
        path, labels = item
        # An invalid application override must never widen the audit to a whole drive.
        if path.anchor and path == Path(path.anchor):
            row = dict(path=str(path), status="root_excluded", labels=labels, drive=path.drive)
        else:
            row = dict(measure(path, exclude=exclude), labels=labels, drive=path.drive)
        if "bytes" in row:
            parents = [p for p in path.parents if p in groups]
            if parents:
                row["also_under"] = str(parents[0])
        if row["status"] == "link_or_offline":
            row["review"] = "check_target"
        elif "bytes" not in row:
            row["review"] = "unconfirmed"
        elif any(label.endswith("-components") for label in labels):
            row["review"] = "keep"
        elif any(label.startswith(("Docker", "WSL", "Codex")) for label in labels):
            row["review"] = "app_specific_only"
        elif any(
            label.startswith(
                (
                    "QQ",
                    "WeCom",
                    "WeChat",
                    "Weixin",
                    "Downloads",
                    "Desktop",
                    "Videos",
                    "Pictures",
                    "Music",
                    "Ollama",
                    "Torch",
                    "HF",
                    "ModelScope",
                    "LM-Studio",
                )
            )
            for label in labels
        ):
            row["review"] = "consider_relocation" if path.drive.upper() == "C:" else "off_c"
        else:
            row["review"] = "inspect_cache_in_app"
        return row

    task = scanning.active
    if task and task.workers > 1:
        with ThreadPoolExecutor(max_workers=task.workers) as pool:
            try:
                rows = list(pool.map(one, groups.items()))
            except BaseException:
                task.stopped.set()
                raise
    else:
        rows = list(map(one, groups.items()))
    return sorted(rows, key=lambda row: -row.get("bytes", -1))
