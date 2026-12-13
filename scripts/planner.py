"""Read-only space budgets. No operation tokens or executable commands."""

import re
from pathlib import Path

from adapters import describe
from preferences import protected

GIB = 1024**3
MIB = 1024**2
STRATEGIES = ("conservative", "balanced", "deep")


def drive(value):
    if not re.fullmatch("[a-zA-Z]:?", value):
        raise ValueError("Choose a drive letter, for example C:")
    return value[0].upper() + ":"


def score(disk, history):
    """Capacity headroom, with a separate trend penalty. Never a SMART reading."""
    free = disk["free"]
    total = disk["total"]
    reserve = history.get("reserve", total // 10)
    base = min(100, round(100 * free / max(1, 2 * reserve)))
    alerts = sorted(
        set(history.get("alerts", [])) & {"sudden_growth", "reserve_soon", "above_baseline"}
    )
    penalty = min(30, 10 * len(alerts))
    value = max(0, base - penalty)
    return dict(
        score=value,
        base=base,
        penalty=penalty,
        reserve=reserve,
        signals=alerts,
        level="critical" if free <= reserve or value < 40 else "watch" if value < 75 else "good",
    )


def candidates(data, source):
    # Reserve all cleanup roots before considering whole-directory app estimates.
    claimed = []
    items = []

    def add(path, action, label, size, risk, level, count=0):
        if (
            size <= 0
            or not path.is_absolute()
            or path.drive.upper() != source
            or path == Path(path.anchor)
            or protected(path)
        ):
            return
        if any(path.is_relative_to(other) or other.is_relative_to(path) for other in claimed):
            return
        claimed.append(path)
        items.append(
            dict(action=action, label=label, bytes=size, risk=risk, level=level, count=count)
        )

    groups = data["cleanup"]
    for key, group in groups.items():
        if not group.get("enabled") or group.get("errors") or not group.get("path"):
            continue
        if key == "temp-tree":
            continue
        risk = "medium" if key == "dumps" or (key == "temp" and group.get("recursive")) else "low"
        add(
            Path(group["path"]),
            "quarantine",
            key,
            group["bytes"],
            risk,
            int(risk == "medium"),
            group.get("count", 0),
        )
    for row in sorted(data["folders"], key=lambda r: -r.get("bytes", 0)):
        if (
            row.get("status") != "ok"
            or row.get("also_under")
            or row.get("risk") == "protected"
            or not row.get("path")
        ):
            continue
        meta = describe(row["labels"])
        kind = meta["kind"]
        if kind == "文件":
            add(
                Path(row["path"]),
                "relocate",
                meta["app"],
                row["bytes"],
                "high",
                1,
                row.get("files", 0),
            )
        elif kind in ("聊天数据", "模型"):
            add(
                Path(row["path"]),
                "app_move",
                meta["app"],
                row["bytes"],
                "high",
                2,
                row.get("files", 0),
            )
        elif kind in (
            "缓存",
            "依赖与缓存",
            "代码缓存",
            "GPU 缓存",
            "构建缓存",
            "着色器缓存",
            "编译缓存",
        ):
            add(Path(row["path"]), "inspect_cache", meta["app"], row["bytes"], "medium", 1)
    return items


def build(data, source="C:", goal=None, destination=None, strategy="balanced", quarantine=None):
    source = drive(source)
    disks = {name[:2].upper(): v for name, v in data["drives"].items() if v["total"] > 0}
    if source not in disks or strategy not in STRATEGIES:
        raise ValueError("Source drive unavailable or invalid strategy")
    if destination:
        destination = drive(destination)
        if destination not in disks or destination == source:
            raise ValueError("Select another available fixed drive")
    history = data.get("history", {}).get("volumes", {})
    health = {d: score(v, history.get(d, {})) for d, v in disks.items()}
    disk = disks[source]
    target = health[source]["reserve"] if goal is None else goal
    if type(target) is not int or target <= 0 or target > disk["total"]:
        raise ValueError("Free-space goal must be positive and within disk capacity")
    budgets = {d: max(0, v["free"] - health[d]["reserve"]) for d, v in disks.items()}
    if not destination:
        destination = max((d for d in disks if d != source), key=budgets.get, default=None)
    qdrive = Path(quarantine).drive.upper() if quarantine else source
    gap = max(0, target - disk["free"])
    options = {}
    for level, mode in enumerate(STRATEGIES):
        scope = dict(data)
        groups = dict(data["cleanup"])
        tree = groups.get("temp-tree", {})
        if (
            level
            and tree.get("enabled")
            and tree.get("path")
            and not tree.get("errors")
            and tree.get("bytes", 0)
        ):
            groups["temp"] = dict(tree, recursive=True)
        scope["cleanup"] = groups
        costs = {d: 0 for d in disks}
        steps = []
        gain = instant = 0
        for item in sorted(
            candidates(scope, source),
            key=lambda r: ({"low": 0, "medium": 1, "high": 2}[r["risk"]], -r["bytes"]),
        ):
            if item["level"] > level:
                continue
            clean = item["action"] == "quarantine"
            if clean and item["label"] == "temp" and groups["temp"].get("recursive"):
                item.update(label="temp-tree", risk="medium")
            dest = qdrive if clean else destination
            size = item["bytes"]
            required = (
                size + item["count"] * 4096 + MIB
                if clean
                else 2 * size + item["count"] * 8192 + 64 * MIB
            )
            if item["action"] == "inspect_cache":
                reason = "review"
                required = 0
                dest = None
            elif not dest or dest not in disks:
                reason = "no_destination"
            elif required + costs[dest] > (disk["free"] if dest == source else budgets[dest]):
                reason = "short_space"
            elif gain >= gap:
                reason = "optional"
            elif size > disk["total"] - disk["free"] - gain:
                reason = "logical_only"
            else:
                reason = "selected"
                costs[dest] += required
                gain += size
                if clean and dest != source:
                    instant += size
            steps.append(dict(**item, destination=dest, required=required, reason=reason))
        options[mode] = dict(
            steps=steps,
            gain=gain,
            immediate=instant,
            projected=disk["free"] + gain,
            remaining=max(0, gap - gain),
            required={k: v for k, v in costs.items() if v},
        )
    return dict(
        source=source,
        destination=destination,
        free=disk["free"],
        total=disk["total"],
        target=target,
        gap=gap,
        strategy=strategy,
        health=health,
        options=options,
        estimated=bool(data.get("performance", {}).get("incremental")),
        read_only=True,
    )
