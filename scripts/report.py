"""Export standalone HTML from an allowlist, never embed the raw scan."""

import json
import re
from datetime import datetime
from pathlib import Path

from adapters import describe
from cleanup import LOGS
from specialists import risk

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
    **{k: v[2] + " 日志" for k, v in LOGS.items()},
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
    from views import public_tree

    for key, fields in (
        (
            "quarantine",
            ("bytes", "limit", "over_limit", "review", "interrupted", "unknown", "unavailable"),
        ),
        ("performance", ("entries", "files", "seconds", "workers", "reused", "incremental")),
    ):
        if key in report:
            result[key] = {k: report[key][k] for k in fields if k in report[key]}
    if "plan" in report:
        result["plan"] = report["plan"]
    if "tree" in report:
        result["tree"] = public_tree(report["tree"], show_paths)
    if "comparison" in report:
        result["comparison"] = report["comparison"]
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
            risk=row.get("risk", risk({**row, **meta})),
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
        if key in LOGS and (not plan or plan.get("reason") == "missing_or_nonstandard"):
            continue
        result["cleanup"].append(
            dict(
                key=key,
                risk=plan.get("risk", "medium"),
                days=plan.get("days", 30),
                title=title,
                enabled=plan.get("enabled", False),
                count=plan.get("count", 0),
                size=plan.get("bytes", 0),
                errors=plan.get("errors", 0),
                reason=plan.get("reason", ""),
                included=key == "temp",
            )
        )
    for section, summary, fields in (
        (
            "projects",
            ("projects", "skipped", "errors", "stale_days"),
            (
                "project",
                "artifact",
                "tool",
                "bytes",
                "files",
                "age_days",
                "stale",
                "partial",
                "risk",
            ),
        ),
        (
            "ai",
            ("missing",),
            ("app", "kind", "drive", "target", "bytes", "files", "risk", "status"),
        ),
    ):
        if section in report:
            source = report[section]
            result[section] = {k: source[k] for k in summary}
            result[section]["rows"] = [
                {key: r[key] for key in (*fields, *(("path",) if show_paths else ())) if key in r}
                for r in source["rows"]
            ]
    if "history" in report:
        # Only numeric samples, catalogue labels and fixed alert codes leave the history layer.
        history = report["history"]
        h = dict(
            days=history["days"],
            free_percent=history["free_percent"],
            recorded=history["recorded"],
            unavailable=bool(history.get("error")),
            volumes={},
        )
        for letter, values in history["volumes"].items():
            h["volumes"][drive(letter)] = {
                k: values[k]
                for k in ("reserve", "rate", "delta", "last_delta", "days_to_reserve", "alerts")
            }
            h["volumes"][drive(letter)]["intraday_delta"] = values.get("intraday_delta")
            h["volumes"][drive(letter)].update(
                points=[dict(time=v["time"], free=v["free"]) for v in values["points"]],
                changes=[
                    dict(app=v["app"], kind=v["kind"], delta=v["delta"]) for v in values["changes"]
                ],
            )
        result["history"] = h
    if "duplicates" in report:
        d = report["duplicates"]
        public = {
            k: d[k]
            for k in (
                "minimum",
                "roots",
                "eligible",
                "skipped",
                "errors",
                "hardlinks",
                "hashed",
                "group_count",
                "extra_bytes",
            )
        }
        public["groups"] = []
        for m in d["groups"]:
            group = {k: m[k] for k in ("size", "count", "extra_bytes")}
            group["drives"] = [drive(v) for v in m["drives"]]
            if show_paths:
                group["paths"] = m.get("paths", [])
            public["groups"].append(group)
        result["duplicates"] = public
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
            excluded=p.get("excluded", 0),
            duplicates=p["hardlink_duplicates"],
        )
    return result


def export(report, path, show_paths=False, *, demo=False, language="zh"):
    path = Path(path)
    if path.suffix.lower() not in (".html", ".csv", ".xlsx") or ":" in str(path)[len(path.drive) :]:
        raise ValueError("Choose a new HTML, CSV or XLSX file without alternate streams")
    data = public_data(report, show_paths)
    data["language"] = language
    if demo:
        data["demo"] = True
    if path.suffix.lower() != ".html":
        from sheets import write

        return write(data, path)
    template = Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
    encoded = (
        json.dumps(data, ensure_ascii=True, separators=(",", ":"))
        .replace("<", r"\u003c")
        .replace(">", r"\u003e")
        .replace("&", r"\u0026")
    )
    from english import compile_dashboard

    if demo:
        template = template.replace(
            "<h1>磁盘空间报告</h1>", "<h1>示例报告 · 全部为模拟数据</h1>"
        ).replace("扫描时间 ", "生成时间 ")
    html = compile_dashboard(template, data).replace("/*REPORT_DATA*/", encoded)
    with path.open("x", encoding="utf-8") as f:
        f.write(html)
    return dict(
        status="created",
        file=str(path.absolute()),
        entries=len(data["rows"]),
        includes_private_paths=show_paths,
        deep="profile" in data,
    )
