"""One read-only disk inventory for the Skill and desktop. No action tokens or writes."""

import heapq
import os
import stat
from collections import Counter
from pathlib import Path

import audit
import cleanup
import goals
import operations
import preferences
import scanning
import storage

IGNORE = preferences.SECRET_NAMES | {"$windows.~bt", "recovery", "config.msi"}
NON_SOURCE = {
    "node_modules",
    "vendor",
    "site-packages",
    ".venv",
    "venv",
    ".npm",
    "packages",
    "__pycache__",
    "third_party",
    ".cache",
    "dist",
    "bin",
    "obj",
    "build",
    "lib",
    "toolchain",
    "runtime",
    "builtin",
    "extensions",
    "plugins",
    "resources",
    "nodejs",
    "windowsapps",
}
TYPES = {
    "安装包及程序": ".exe .msi .msix .appx .msixbundle",
    "压缩包及镜像": ".zip .7z .rar .tar .gz .iso .bz2 .xz",
    "音视频": ".mp4 .avi .mov .mkv .wav .mp3 .m4a .webm .flac .wmv",
    "图片": ".jpg .jpeg .png .heic .webp .gif .bmp .tiff .raw",
    "文档": ".pdf .ppt .pptx .doc .docx .xls .xlsx .odt .csv .txt",
    "虚拟磁盘": ".vhd .vmdk .vdi .vhdx .qcow2",
    "模型格式": ".safetensors .gguf .onnx .pt .ckpt",
    "临时文件及日志": ".log .tmp .dmp",
}
FILE_TYPES = {suffix: kind for kind, items in TYPES.items() for suffix in items.split()}
SYSTEM_FILES = {"hiberfil.sys", "pagefile.sys", "swapfile.sys", "dumpstack.log.tmp", "bootmgr"}
TITLES = {
    "temp": "旧临时文件",
    "temp-tree": "旧临时文件（含子目录）",
    "dumps": "崩溃转储",
    "npm-logs": "npm 日志",
    **{k: v[2] + " 日志" for k, v in cleanup.LOGS.items()},
}


def overview(root, catalog, exclude, home=None):
    """One non-following pass. Directory and project views overlap and are never added."""
    home = home or Path.home()
    counters = Counter(
        files=0, bytes=0, folders=0, errors=0, links=0, excluded=0, hardlinks=0, system_bytes=0
    )
    roots = {Path(p) for p in exclude}
    system = {
        Path(os.environ[k])
        for k in ("SystemRoot", "ProgramData", "ProgramFiles", "ProgramFiles(x86)")
        if os.getenv(k)
    }
    system.update(
        root / name
        for name in (
            "Windows",
            "Program Files",
            "Program Files (x86)",
            "ProgramData",
            "Boot",
            "PerfLogs",
        )
    )
    measurements = {}
    projects = []
    largest = []
    buckets = Counter()
    app_dirs = Counter()
    by_kind = Counter()
    files_by_kind = Counter()
    app_roots = {home / "AppData" / part for part in ("Local", "Roaming", "LocalLow")}
    seen = set()
    if preferences.excluded(root, roots) or not audit.plain(root):
        raise ValueError("Unavailable or excluded drive")

    def visit(folder, protected=False, ignore_code=False, depth=0):
        scanning.poll()
        if depth > 256:
            counters["errors"] += 1
            return 0
        if (
            folder in roots
            or folder.name.casefold() in IGNORE
            or folder.name.casefold().startswith("spacecleanup-hold-")
        ):
            counters["excluded"] += 1
            return 0
        if (
            folder.parent in (home.parent, root / "Users")
            and folder not in (home, Path(os.getenv("PUBLIC", str(home.parent / "Public"))))
            and folder != root
        ):
            counters["excluded"] += 1
            return 0
        protected = (
            protected
            or folder in system
            or folder.name.casefold() in {"$recycle.bin", "system volume information"}
        )
        entries = catalog.get(folder, ())
        known_project = any(e["action"] == "project" for e in entries)
        ignore_code = (
            ignore_code
            or protected
            or folder == home / "AppData"
            or folder.name.casefold() in NON_SOURCE
            or bool(
                entries and not all(x["kind"] in ("文件", "保存位置", "下载位置") for x in entries)
            )
        )
        before = counters["files"]
        skipped = counters["links"] + counters["errors"] + counters["excluded"]
        direct = 0
        children = []
        marker = None
        designs = Counter()
        try:
            if folder.lstat().st_file_attributes & audit.BLOCK:
                counters["links"] += 1
                return 0
            with os.scandir(folder) as it:
                counters["folders"] += 1
                for entry, s in scanning.entries(it, (), counters, audit.BLOCK):
                    if s is None:
                        counters["errors"] += 1
                        continue
                    if s.st_file_attributes & audit.BLOCK:
                        counters["links"] += 1
                        continue
                    if stat.S_ISDIR(s.st_mode):
                        if not ignore_code and entry.name.casefold() == ".git" and not marker:
                            marker = "Git 仓库"
                        children.append(folder / entry.name)
                        continue
                    if not stat.S_ISREG(s.st_mode):
                        continue
                    if entry.path.lower() in file_excludes:
                        counters["excluded"] += 1
                        continue
                    if s.st_nlink > 1 and s.st_ino:
                        key = s.st_dev, s.st_ino
                        if key in seen:
                            counters["hardlinks"] += 1
                            continue
                        seen.add(key)
                    size = s.st_size
                    counters["files"] += 1
                    direct += size
                    if protected or entry.name.casefold() in SYSTEM_FILES:
                        counters["system_bytes"] += size
                        continue
                    ext = os.path.splitext(entry.name)[1].casefold()
                    category = FILE_TYPES.get(ext, "其他文件")
                    by_kind[category] += size
                    files_by_kind[category] += 1
                    if size >= 100 * 1024**2:
                        heapq.heappush(largest, (size, entry.path, category))
                        if len(largest) > 50:
                            heapq.heappop(largest)
                    if not ignore_code:
                        name = entry.name.casefold()
                        if name in storage.MARKERS:
                            marker = (
                                storage.MARKERS[name]
                                if not marker or marker == "Git 仓库"
                                else min(marker, storage.MARKERS[name])
                            )
                        app = storage.DESIGN.get(ext)
                        if app:
                            designs[app] += size
        except OSError:
            counters["errors"] += 1
        size = direct
        # A loose file on Desktop or at the drive root cannot identify every sibling.
        project = (
            marker and folder not in (home, root) and not entries and folder.parent != home.parent
        )
        for child in children:
            n = visit(child, protected, ignore_code or bool(project), depth + 1)
            size += n
            if folder == root and n:
                buckets[child] += n
        if project and size:
            projects.append((marker, folder, size, "工程标记"))
        elif not known_project:
            for app, n in designs.items():
                if n:
                    projects.append((app, folder, n, "工程文件"))
        if folder.parent in app_roots and size >= 100 * 1024**2:
            app_dirs[folder] = size
        if folder in catalog:
            measurements[folder] = (
                size,
                counters["files"] - before,
                counters["links"] + counters["errors"] + counters["excluded"] > skipped,
            )
        if folder == root and direct:
            buckets[root] = direct
        return size

    file_excludes = {str(p).lower() for p in roots}
    counters["bytes"] = visit(root)
    return dict(
        counts=dict(counters),
        measured=measurements,
        projects=projects,
        largest=sorted(largest, reverse=True),
        buckets=buckets,
        apps=app_dirs,
        types=[dict(kind=k, bytes=v, count=files_by_kind[k]) for k, v in by_kind.most_common()],
    )


def location(path):
    """Classify an unmeasured path without following links or walking other drives."""
    try:
        if not audit.fixed(path):
            return "unknown", ""
        for part in [*reversed(path.parents), path]:
            attrs = part.lstat().st_file_attributes
            if attrs & audit.BLOCK:
                if attrs & 0x400:
                    value = os.readlink(part)
                    if value.startswith("\\\\?\\"):
                        value = value[4:]
                    dest = Path(value)
                    if audit.fixed(dest):
                        return "link", dest.drive.upper()
                return "offline", ""
        if path.is_dir():
            return "present", path.drive.upper()
    except FileNotFoundError:
        return "missing", ""
    except (ValueError, OSError):
        pass
    return "unknown", ""


def disk_category(path, root, home):
    if path == root:
        return "根目录文件"
    if path == root / "Users" or home.is_relative_to(path):
        return "用户目录"
    if path.name.casefold() in (
        "program files",
        "program files (x86)",
        "windows",
        "programdata",
        "perflogs",
        "boot",
    ):
        return path.name
    return "其他目录"


def alternatives(source, cfg):
    import space

    rows = []
    for disk, usage in space.drives():
        drive = disk[:2].upper()
        if drive == source:
            continue
        try:
            goals.mg.volume(Path(disk))
        except (OSError, ValueError):
            continue
        room = max(0, usage["free"] - (usage["total"] * cfg["warn_free"] + 99) // 100)
        rows.append(dict(drive=drive, free=usage["free"], budget=room))
    return sorted(rows, key=lambda x: -x["budget"])


def build(root, catalog, excludes, report, groups, other, unreadable=0, private=False):
    data = overview(root, catalog, excludes)
    source = report["source"]
    sections = {k: [] for k in ("clean", "move", "settings", "elsewhere", "keep")}

    def put(section, item, path=None):
        if private and path is not None:
            item = dict(item, path=str(path))
        sections[section].append(item)

    # Prefer the recursive snapshot when valid. It includes the top level.
    chosen = next(iter(report.get("steps", [])), {})
    if "temp-tree" in groups:
        groups = {k: v for k, v in groups.items() if k != "temp"}
    cleaning_dirs = set()
    for key, group in groups.items():
        info, items = group
        days = info["days"]
        cleaning_dirs.add(Path(info["path"]))
        advice = goals.guidance.explain({"key": key, "days": days})
        row = dict(
            app=TITLES[key],
            kind="可预览隔离",
            action="preview",
            group=key,
            drive=source,
            immediate=chosen.get("bytes", 0)
            if chosen.get("key") == key or (key == "temp-tree" and chosen.get("key") == "temp")
            else 0,
            evidence=f"超过 {days} 天，检查时未被占用",
            bytes=info["bytes"],
            count=len(items),
            how=advice["meaning"] + advice["impact"] + " 先预览，保留可恢复副本。",
        )
        if private:
            row["items"] = [
                dict(path=p, bytes=v[2]) for p, v in sorted(items.items(), key=lambda x: -x[1][2])
            ]
        put("clean", row, Path(info["path"]))

    for path, items in catalog.items():
        measured = data["measured"].get(path)
        if measured:
            n, count, partial = measured
            state, target = "measured", source
        else:
            state, target = location(path)
            n, count, partial = None, None, True
        for item in items:
            action = item["action"]
            if state == "missing" and item["evidence"] not in (
                "配置字段",
                "系统设置",
                "应用配置",
                "环境变量",
                "用户配置",
            ):
                continue
            if path in cleaning_dirs and action == "keep":
                continue
            info = dict(
                item, drive=path.drive.upper(), bytes=n, count=count, partial=partial, status=state
            )
            if target and target != source and state in ("present", "link"):
                if action != "keep":
                    put(
                        "elsewhere",
                        dict(
                            info,
                            target=target,
                            how="链接指向其他盘，未跟随。"
                            if state == "link"
                            else "位置在其他盘，本次不建议搬动。",
                        ),
                        path,
                    )
                continue
            if not measured or preferences.protected(path):
                if (
                    state == "missing"
                    and item["evidence"] in ("配置字段", "用户配置")
                    and path.drive.upper() == source
                ):
                    put(
                        "settings",
                        dict(info, how="配置指向本盘，但目录未找到。先在软件中确认是否仍使用。"),
                        path,
                    )
                elif state != "missing" and (n or not measured):
                    put(
                        "keep",
                        dict(
                            info,
                            how="该位置由系统或软件管理，建议保留。"
                            if measured
                            else "未跟随链接或无法读取，保留并在软件内核实。",
                        ),
                        path,
                    )
                continue
            if item["evidence"] == "配置字段":
                # A configured folder can be shared by many programs.
                info.update(bytes=None, count=None)
            if action == "setting":
                put("settings", info, path)
                continue
            if not n:
                continue
            if any(
                parent in data["measured"]
                and any(
                    (p["app"], p["kind"], p["action"]) == (item["app"], item["kind"], action)
                    for p in catalog[parent]
                )
                for parent in path.parents
            ):
                continue
            if action == "app":
                put("clean", info, path)
            elif action in ("move", "project"):
                choices = report.get("allowed", [])
                target_disk = next(
                    (
                        d["drive"]
                        for d in other
                        if not partial
                        and d["budget"] >= n
                        and (not choices or d["drive"] in choices)
                    ),
                    None,
                )
                how = (
                    info["how"]
                    if action == "move"
                    else "先备份并在软件中验证工程、素材及引用，不能直接删除。"
                )
                put("move", dict(info, target=target_disk, how=how), path)
            elif action == "keep":
                put("keep", info, path)
            if item["setting"] and action in ("project", "move", "app"):
                how = "在软件内核对后为新文件选其他盘，旧数据仍需单独处理。"
                if item["evidence"] == "常见位置":
                    how = "这里只发现已有数据。先在软件中核对新文件的保存位置。"
                put("settings", dict(info, how=how, bytes=None, count=None), path)

    for app, folder, n, kind in data["projects"]:
        put(
            "settings",
            dict(
                app=app,
                kind=kind,
                drive=source,
                bytes=n,
                action="project",
                evidence=kind,
                setting="新建或克隆项目时的保存位置",
                how="本盘发现已有工程，无法据此确认默认值。新建时选择其他盘，旧工程保留。",
            ),
            folder,
        )

    for section, rows in sections.items():
        rows.sort(
            key=lambda r: (
                section == "clean" and r["action"] != "preview",
                section == "clean"
                and r["action"] == "app"
                and r["app"] not in ("Chrome", "Edge", "Brave", "Vivaldi", "DirectX"),
                section == "settings" and r["evidence"] != "配置字段",
                section == "settings" and r["kind"] == "文件",
                -(r["bytes"] or 0),
                r["app"],
            )
        )
    return dict(
        source=source,
        allowed=report.get("allowed", []),
        current=report["current"],
        total=report["total"],
        counts=data["counts"],
        sections=sections,
        configuration_skipped=unreadable,
        other=other,
        areas=[
            dict(
                name=disk_category(p, root, Path.home()),
                bytes=n,
                **({"path": str(p)} if private else {}),
            )
            for p, n in data["buckets"].most_common(20)
        ],
        types=data["types"],
        large=[
            dict(bytes=n, kind=k, **({"path": p} if private else {})) for n, p, k in data["largest"]
        ],
        app_dirs=[dict(path=str(path), bytes=n) for path, n in data["apps"].most_common(30)]
        if private
        else [],
        download_items=[dict(path=r["path"], bytes=r["bytes"]) for r in report["files"]]
        if private
        else [],
        downloads=dict(
            count=report["pending"],
            bytes=report["pending_bytes"],
            drive=report.get("downloads_drive"),
        ),
        immediate=report["immediate"],
        warnings=sorted(
            set(
                report["warnings"]
                + [s["reason"] for s in report["skipped"] if s["reason"] != "deferred"]
            )
        ),
    )


def compact(data):
    """No filenames, raw config, arbitrary keys or individual project names in chat."""
    safe = {
        key: data[key]
        for key in (
            "source",
            "allowed",
            "total",
            "current",
            "counts",
            "configuration_skipped",
            "other",
            "types",
            "downloads",
            "immediate",
            "warnings",
        )
    }
    safe["highlights"] = highlights(data)
    safe["areas"] = [dict(name=row["name"], bytes=row["bytes"]) for row in data["areas"]]
    safe["large"] = [dict(bytes=r["bytes"], kind=r["kind"]) for r in data["large"][:10]]
    safe["sections"] = {}
    for name, rows in data["sections"].items():
        grouped = {}
        for entry in rows:
            item = {k: v for k, v in entry.items() if k not in ("items", "path")}
            key = tuple(
                item.get(k)
                for k in (
                    "app",
                    "kind",
                    "setting",
                    "action",
                    "drive",
                    "target",
                    "status",
                    "evidence",
                    "group",
                )
            )
            if key not in grouped:
                grouped[key] = dict(item, locations=1)
                continue
            existing = grouped[key]
            existing["locations"] += 1
            for kind in ("count", "bytes"):
                if existing.get(kind) is not None:
                    existing[kind] += item[kind]
            if item.get("partial"):
                existing["partial"] = True
        safe["sections"][name] = list(grouped.values())
    return safe


def run(q, cfg, lang="zh", private=False):
    if q.get("mode") != "routine" or q.get("only", "all") != "all" or q.get("selected"):
        raise ValueError("Checkup needs an unselected everyday review")
    spec = goals.normalize(q)
    root = Path(spec["source"] + "\\")
    excludes = [*cfg["exclude"], cfg["quarantine_dir"], str(operations.home()), *spec["exclude"]]
    catalog, missed = storage.catalogue(excludes, cfg["projects"])
    protected = set(q.get("protect", []))
    # An explicit exclusion overrides every catalogue alias and project detector.
    protected_apps = {
        "wechat": {"微信", "微信（旧版）"},
        "qq": {"QQ"},
        "wecom": {"企业微信"},
        "downloads": {"下载"},
        "temp": {"用户临时文件", "本地临时文件"},
        "dumps": {"崩溃转储"},
        "chat": {"QQ", "微信", "微信（旧版）", "企业微信"},
        "photos": {"图片"},
        "video": {"视频"},
    }
    for key in protected:
        for p, items in catalog.items():
            if any(
                i["app"] in protected_apps.get(key, ())
                or (key == "models" and "模型" in i["kind"])
                or (key == "projects" and i["action"] == "project")
                or (
                    key == "virtual_disks"
                    and i["app"] in ("Docker Desktop", "WSL", "Android 模拟器")
                )
                or (key == "logs" and i["kind"] == "日志")
                or (key == "downloads" and i["kind"] == "下载位置")
                for i in items
            ):
                excludes.append(str(p))
    catalog = {p: items for p, items in catalog.items() if not preferences.excluded(p, excludes)}
    groups = {}
    # The rules engine is the sole authority on eligible files and immediate gain.
    report = goals.plan(q, cfg, private, lang, groups)
    check = build(
        root, catalog, excludes, report, groups, alternatives(spec["source"], cfg), missed, private
    )
    if "projects" in protected:
        check["sections"]["settings"] = [
            i for i in check["sections"]["settings"] if i["action"] != "project"
        ]
    return report, check


def highlights(data):
    """Rank strong signals ahead of tiny folders and uncertain product attribution."""
    s = data["sections"]
    previews = [r for r in s["clean"] if r["action"] == "preview"]
    browsers = Counter()
    for r in s["clean"]:
        if r["action"] == "app" and r["app"] in ("Chrome", "Edge", "Brave", "Vivaldi"):
            browsers[r["app"]] += r["bytes"]
    moves = [r for r in s["move"] if r["kind"] != "文件" or r["bytes"] >= 2**30]
    settings = [r for r in s["settings"] if r["evidence"] == "配置字段" or r["action"] == "project"]
    return dict(
        preview=sum(r["count"] for r in previews),
        browsers=[dict(app=a, bytes=n) for a, n in browsers.most_common()],
        relocation=moves[0]["app"] if moves else None,
        setting=settings[0]["app"] if settings else None,
    )


def desktop_view(data, lang):
    """Bound the WebView payload, keeping user paths out of the public CLI."""
    import english

    groups = {}
    hidden = 0
    for key, rows in data["sections"].items():
        groups[key] = [{k: v for k, v in r.items() if k != "items"} for r in rows[:150]]
        for item, row in zip(groups[key], rows[:150], strict=True):
            if "items" in row:
                item["items"] = row["items"][:50]
        hidden += max(0, len(rows) - 150)
    if lang == "en":
        groups = english.localized(groups, private=True)
    return dict(
        sections=groups,
        highlights=highlights(data),
        counts=data["counts"],
        large=data["large"],
        hidden=hidden,
        configuration_skipped=data["configuration_skipped"],
    )
