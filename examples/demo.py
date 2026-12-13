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
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report.export(sample(), args.output, demo=True)
