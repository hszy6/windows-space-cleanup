"""Export standalone HTML from an allowlist, never embed the raw scan."""

import json
import re
from datetime import datetime
from pathlib import Path

from adapters import describe

KNOWN = {
    "AppData": "应用数据",
    "Documents": "文档",
    "Downloads": "下载",
    "Desktop": "桌面",
    "Pictures": "图片",
    "Videos": "视频",
    "Music": "音乐",
    "[root files]": "根目录文件",
}
CLEAN = {
    "temp": "临时文件 · 顶层",
    "temp-tree": "临时文件 · 含子目录",
    "dumps": "崩溃转储",
    "npm-logs": "npm 日志",
}


def drive(value):
    return value[:2].upper() if re.match(r"^[A-Za-z]:", value or "") else "—"


def public_data(report, show_paths=False):
    result = dict(
        created=datetime.now().astimezone().isoformat(timespec="minutes"),
        private=show_paths,
        disks=[],
        rows=[],
        cleanup=[],
        missing=0,
    )
    for root, d in report["drives"].items():
        result["disks"].append(
            dict(drive=drive(root), total=d["total"], free=d["free"], used=d["used"])
        )
    for row in report["folders"]:
        if row["status"] == "missing":
            result["missing"] += 1
            continue
        meta = describe(row["labels"])
        state = row["status"]
        target = drive(row.get("target", ""))
        if state == "link_or_offline":
            meta["advice"] = "已识别路径入口，未遍历目标。请核对实际位置。"
        elif "bytes" not in row:
            meta["advice"] = "未能读取，请在应用内确认实际位置。"
        info = dict(
            **meta,
            drive=drive(row["drive"]),
            target=target,
            size=row.get("bytes"),
            files=row.get("files"),
            state=state,
            nested=bool(row.get("also_under")),
            skipped=row.get("skipped", 0),
        )
        if show_paths:
            info.update(path=row["path"], destination=row.get("target", ""))
        result["rows"].append(info)
    for key, title in CLEAN.items():
        plan = report["cleanup"].get(key, {})
        result["cleanup"].append(
            dict(
                key=key,
                title=title,
                enabled=plan.get("enabled", False),
                count=plan.get("count", 0),
                size=plan.get("bytes", 0),
                errors=plan.get("errors", 0),
                reason=plan.get("reason", ""),
                included=key == "temp",
            )
        )
    if "profile" in report:
        p = report["profile"]
        if "bytes" not in p:
            result["profileUnavailable"] = True
            return result
        names = {}

        def alias(name):
            if show_paths:
                return name
            if name in KNOWN:
                return KNOWN[name]
            return names.setdefault(name, f"其他目录 {len(names) + 1:02d}")

        groups = [dict(name=alias(k), size=v) for k, v in p["by_directory"].items()]
        files = [
            dict(
                name=alias(f.get("path", "") if show_paths else f.get("group", "其他")),
                size=f["bytes"],
            )
            for f in p["largest_files"]
        ]
        result["profile"] = dict(
            groups=groups,
            files=files,
            size=p["bytes"],
            count=p["files"],
            links=p["links"],
            errors=p["errors"],
            duplicates=p["hardlink_duplicates"],
        )
    return result


def export(report, path, show_paths=False):
    path = Path(path)
    if path.suffix.lower() != ".html" or ":" in str(path)[len(path.drive) :]:
        raise ValueError("Choose a new .html file without alternate streams")
    data = public_data(report, show_paths)
    template = Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
    encoded = (
        json.dumps(data, ensure_ascii=True, separators=(",", ":"))
        .replace("<", r"\u003c")
        .replace(">", r"\u003e")
        .replace("&", r"\u0026")
    )
    html = template.replace("/*REPORT_DATA*/", encoded)
    with path.open("x", encoding="utf-8") as f:
        f.write(html)
    return dict(
        status="created",
        file=str(path.absolute()),
        entries=len(data["rows"]),
        includes_private_paths=show_paths,
        deep="profile" in data,
    )
