"""Generate a synthetic offline dashboard without scanning any personal folders."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import report  # noqa: E402
from trends import DAY, GIB, summarize  # noqa: E402


def sample():
    sizes = [48, 46, 43, 44, 40, 36, 34, 28]
    start = 1767268800
    series = [
        (
            start + i * DAY,
            dict(total=200 * GIB, free=n * GIB, folders={"a": (53 - n) * GIB, "b": (3 + i) * GIB}),
        )
        for i, n in enumerate(sizes)
    ]
    series_d = [(t, dict(total=500 * GIB, free=315 * GIB, folders={})) for t, _ in series]
    data = dict(
        drives={},
        folders=[],
        cleanup={},
        history=dict(days=30, recorded=False, free_percent=10, volumes={}),
    )
    for root, readings in [("C:", series), ("D:", series_d)]:
        last = readings[-1][1]
        data["drives"][root + "\\"] = dict(
            total=last["total"], free=last["free"], used=last["total"] - last["free"]
        )
        data["history"]["volumes"][root] = summarize(
            readings, {"a": ("下载", "文件"), "b": ("微信", "聊天数据")}, 10
        )
    for label, n in [
        ("Downloads", 25),
        ("Weixin-standard", 10),
        ("pip", 4),
        ("Chrome-default", 2),
        ("Cursor-Cache", 1),
    ]:
        data["folders"].append(
            dict(status="ok", labels=[label], drive="C:", bytes=n * GIB, files=55 * n)
        )
    for k, n in [("temp", 1), ("temp-tree", 2), ("dumps", 1)]:
        data["cleanup"][k] = dict(enabled=True, count=20 * n, bytes=n * GIB)
    data["duplicates"] = dict(
        roots=2,
        eligible=24,
        skipped=0,
        errors=0,
        hardlinks=1,
        hashed=5,
        minimum=1024**2,
        group_count=2,
        extra_bytes=3 * GIB,
        groups=[
            dict(size=2 * GIB, count=2, extra_bytes=2 * GIB, drives=["C:", "D:"]),
            dict(size=GIB // 2, count=3, extra_bytes=GIB, drives=["C:"]),
        ],
    )
    data["cleanup"]["vscode-logs"] = dict(
        enabled=True, count=12, bytes=64 * 1024**2, days=45, risk="low"
    )
    data["projects"] = dict(
        projects=2,
        skipped=1,
        errors=0,
        stale_days=90,
        rows=[
            dict(
                project="项目 01",
                artifact="node_modules",
                tool="Node.js",
                bytes=3 * GIB,
                files=16700,
                age_days=136,
                stale=True,
                partial=False,
                risk="high",
            ),
            dict(
                project="项目 02",
                artifact="__pycache__",
                tool="Python",
                bytes=GIB // 16,
                files=130,
                age_days=3,
                stale=False,
                partial=False,
                risk="medium",
            ),
        ],
    )
    data["ai"] = dict(
        missing=4,
        rows=[
            dict(
                app=app,
                kind=kind,
                drive=drive,
                target="",
                bytes=n * GIB,
                files=50,
                risk=risk,
                status="ok",
            )
            for app, kind, drive, n, risk in [
                ("Ollama", "模型", "D:", 22, "high"),
                ("Docker Desktop", "虚拟磁盘", "C:", 13, "protected"),
                ("Codex", "会话", "D:", 2, "high"),
            ]
        ],
    )
    data["tree"] = dict(
        skipped=2,
        files=7260,
        tree=[
            dict(name="C:", parent=-1, size=80 * GIB, own=4 * GIB, other=0),
            dict(name="Users", parent=0, size=52 * GIB, own=0, other=0),
            dict(name="Windows", parent=0, size=18 * GIB, own=18 * GIB, other=0),
            dict(name="Program Files", parent=0, size=6 * GIB, own=6 * GIB, other=0),
            dict(name="Documents", parent=1, size=19 * GIB, own=19 * GIB, other=0),
            dict(name="Downloads", parent=1, size=25 * GIB, own=25 * GIB, other=0),
            dict(name="AppData", parent=1, size=8 * GIB, own=8 * GIB, other=0),
        ],
    )
    data["comparison"] = dict(
        start=series[-1][0] - 3600,
        end=series[-1][0],
        rows=[
            dict(
                drive="C:",
                matched=True,
                before=23 * GIB,
                after=28 * GIB,
                gain=5 * GIB,
                changes=[dict(app="下载", kind="文件", delta=-5 * GIB)],
            ),
            dict(
                drive="D:",
                matched=True,
                before=320 * GIB,
                after=315 * GIB,
                gain=-5 * GIB,
                changes=[],
            ),
        ],
    )
    data["quarantine"] = dict(
        bytes=6 * GIB, limit=5 * GIB, over_limit=True, review=2, interrupted=0, unknown=0
    )
    data["performance"] = dict(
        entries=7412, files=7260, workers=2, incremental=True, reused=4900, seconds=2.7
    )
    import planner

    for row in data["folders"]:
        row["path"] = "C:/Example/" + row["labels"][0]
    for key, row in data["cleanup"].items():
        row["path"] = "C:/Example/" + ("Temp" if key.startswith("temp") else key)
    data["plan"] = planner.build(data, goal=60 * GIB, quarantine="D:/Example/Quarantine")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--lang", choices=("zh", "en"), default="zh")
    args = parser.parse_args()
    report.export(sample(), args.output, demo=True, language=args.lang)
