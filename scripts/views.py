"""Bounded directory views and explicit before/after observations."""

import heapq
import json
import time
from pathlib import Path

import trends
from audit import plain


class Tree:
    def __init__(self, root):
        self.root = root
        self.totals = {root: 0}
        self.children = {}
        self.own = {}

    def finish(self, path, size):
        folder = Path(path)
        self.own[folder] = size
        total = self.totals.get(folder, 0) + size
        self.totals[folder] = total
        if folder != self.root and total:
            parent = folder.parent
            self.totals[parent] = self.totals.get(parent, 0) + total
            self.children.setdefault(parent, []).append(folder)

    def render(self, limit=2000):
        # Largest-first frontier keeps every retained node connected to its parent.
        rows = []
        queue = [(-self.totals[self.root], self.root, -1)]
        while queue and len(rows) < limit:
            negative, path, parent = heapq.heappop(queue)
            i = len(rows)
            if parent >= 0:
                rows[parent]["other"] += negative
            own = self.own[path]
            rows.append(
                dict(
                    parent=parent,
                    name=path.name or path.drive,
                    size=-negative,
                    own=own,
                    other=-negative - own,
                )
            )
            for child in self.children.get(path, []):
                heapq.heappush(queue, (-self.totals[child], child, i))
        return rows


def public_tree(section, private):
    rows = []
    for i, r in enumerate(section["tree"]):
        alias = "扫描目录" if not i else f"目录 {i:03d}"
        if r["name"] in {
            "Users",
            "Windows",
            "Program Files",
            "Documents",
            "Downloads",
            "AppData",
            "Pictures",
            "Videos",
            "Desktop",
        }:
            alias = r["name"]
        rows.append(
            dict(
                name=r["name"] if private else alias,
                **{k: r[k] for k in ("parent", "size", "own", "other")},
            )
        )
    return dict(rows=rows, skipped=section["skipped"], files=section["files"])


def snapshot(report, path):
    if (
        path.suffix.lower() != ".json"
        or ":" in str(path)[len(path.drive) :]
        or not plain(path.absolute().parent)
    ):
        raise ValueError("Use a new local JSON file")
    current, _ = trends.observation(report, int(time.time()))
    if not current["volumes"]:
        raise ValueError("No disk readings")
    with path.open("x", encoding="utf8") as f:
        json.dump(dict(version=1, samples=trends.checked([current])), f)
    return dict(status="created", file=str(path), time=current["time"])


def compare(report, path):
    samples = trends.load(path.absolute())
    now, names = trends.observation(report, int(time.time()))
    if len(samples) != 1 or samples[0]["time"] > now["time"]:
        raise ValueError("Expected one earlier snapshot")
    before = samples[0]
    rows = []
    for key in sorted(before["volumes"].keys() | now["volumes"].keys()):
        a, b = before["volumes"].get(key), now["volumes"].get(key)
        if not a or not b or a["volume"] != b["volume"] or a["total"] != b["total"]:
            rows.append(dict(drive=key, matched=False))
            continue
        items = []
        for folder in a["folders"].keys() & b["folders"].keys():
            delta = b["folders"][folder] - a["folders"][folder]
            if delta:
                app, kind = names[folder]
                items.append(dict(app=app, kind=kind, delta=delta))
        rows.append(
            dict(
                drive=key,
                matched=True,
                before=a["free"],
                after=b["free"],
                gain=b["free"] - a["free"],
                changes=sorted(items, key=lambda v: -abs(v["delta"]))[:10],
            )
        )
    return dict(start=before["time"], end=now["time"], rows=rows)
