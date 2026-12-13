"""Local daily observations and explainable, conservative growth estimates."""

import hashlib
import json
import math
import msvcrt
import os
import re
import tempfile
import time
from datetime import datetime
from pathlib import Path
from statistics import median

from audit import plain

DAY = 86400
GIB = 1024**3
MAX_HISTORY = 90


def identifier(text):
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def disk_id(root):
    try:
        return str(os.stat(root).st_dev)
    except OSError:
        return os.urandom(16).hex()


def observation(report, timestamp):
    """Do not persist names, paths, file digests or cleanup tokens."""
    volumes = {}
    names = {}
    for root, values in report["drives"].items():
        key = root[:2].upper()
        if not re.fullmatch("[A-Z]:", key) or values["total"] <= 0:
            continue
        volumes[key] = dict(
            total=values["total"], free=values["free"], volume=identifier(disk_id(root)), folders={}
        )
    for row in report["folders"]:
        key = row["drive"].upper()
        if key not in volumes or row["status"] != "ok" or row.get("also_under"):
            continue
        digest = identifier(os.path.normcase(row["path"]))
        volumes[key]["folders"][digest] = row["bytes"]
        names[digest] = (row["app"], row["kind"])
    return dict(time=timestamp, volumes=volumes), names


def checked(rows):
    if not isinstance(rows, list) or len(rows) > MAX_HISTORY:
        raise ValueError("Invalid history")
    last = 0
    for row in rows:
        if (
            not isinstance(row, dict)
            or set(row) != {"time", "volumes"}
            or type(row["time"]) is not int
            or not last < row["time"] < 2**35
        ):
            raise ValueError("Invalid timestamp")
        last = row["time"]
        if not isinstance(row["volumes"], dict):
            raise ValueError("Invalid volumes")
        for root, volume in row["volumes"].items():
            if (
                not re.fullmatch("[A-Z]:", root)
                or not isinstance(volume, dict)
                or set(volume) != {"total", "free", "volume", "folders"}
            ):
                raise ValueError("Invalid volume")
            if (
                any(type(volume[k]) is not int for k in ("free", "total"))
                or not 0 <= volume["free"] <= volume["total"]
                or not 0 < volume["total"] < 2**64
            ):
                raise ValueError("Invalid capacities")
            if (
                not isinstance(volume["folders"], dict)
                or not isinstance(volume["volume"], str)
                or not re.fullmatch("[a-f0-9]{64}", volume["volume"])
            ):
                raise ValueError("Invalid identity")
            for k, n in volume["folders"].items():
                if not re.fullmatch("[a-f0-9]{64}", k) or type(n) is not int or not 0 <= n < 2**80:
                    raise ValueError("Invalid folder counters")
    return rows


def load(path):
    try:
        st = path.lstat()
    except FileNotFoundError:
        return []
    if not plain(path) or st.st_nlink != 1 or st.st_size > 16 * 1024 * 1024:
        raise ValueError("Refusing unsafe history file")
    content = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(content, dict) or content.get("version") != 1:
        raise ValueError("Unsupported history version")
    return checked(content.get("samples"))


def store(path, rows):
    # A sibling temporary file allows replacement without exposing truncated JSON.
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf8", delete=False) as f:
        temp = Path(f.name)
        try:
            json.dump(dict(version=1, samples=checked(rows)), f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def summarize(series, names, free_percent):
    ts, latest = series[-1]
    total, free = latest["total"], latest["free"]
    reserve = math.ceil(total * free_percent / 100)
    points = [dict(time=t, free=v["free"]) for t, v in series]
    result = dict(
        points=points,
        reserve=reserve,
        alerts=[],
        rate=None,
        days_to_reserve=None,
        changes=[],
        delta=None,
        last_delta=None,
    )
    if free <= reserve:
        result["alerts"].append("low_free")
    if len(series) < 2:
        return result
    prev_time, previous = series[-2]
    jump = previous["free"] - free
    result.update(delta=series[0][1]["free"] - free, last_delta=jump)
    changes = []
    baseline = series[0][1]
    for folder, size in latest["folders"].items():
        if folder in baseline["folders"] and folder in names:
            delta = size - baseline["folders"][folder]
            if delta:
                app, kind = names[folder]
                changes.append(dict(app=app, kind=kind, delta=delta))
    result["changes"] = sorted(changes, key=lambda x: abs(x["delta"]), reverse=True)[:8]
    # Short intervals are not extrapolated into daily rates.
    if ts - prev_time <= 2 * DAY and jump >= max(2 * GIB, total * 0.02):
        result["alerts"].append("sudden_growth")
    recent = [p for p in series if ts - p[0] <= 30 * DAY]
    if len(recent) >= 4 and ts - recent[0][0] >= 3 * DAY:
        slopes = [
            (a["free"] - b["free"]) * DAY / (tb - ta)
            for i, (ta, a) in enumerate(recent)
            for tb, b in recent[i + 1 :]
            if tb - ta >= DAY / 2
        ]
        if len(slopes) < 4:
            return result
        rate = round(median(slopes))
        result["rate"] = rate
        rising = sum(
            a["free"] > b["free"] for (_, a), (_, b) in zip(recent, recent[1:], strict=False)
        )
        if (
            rate > 0
            and rising >= math.ceil(0.6 * (len(recent) - 1))
            and jump > 0
            and free > reserve
        ):
            days = math.ceil((free - reserve) / rate)
            result["days_to_reserve"] = days
            if days <= 30:
                result["alerts"].append("reserve_soon")
        baseline = [
            (a["free"] - b["free"]) * DAY / (tb - ta)
            for (ta, a), (tb, b) in zip(recent[:-2], recent[1:-1], strict=True)
            if tb - ta >= DAY / 2
        ]
        if len(baseline) >= 3 and DAY / 2 <= ts - prev_time <= 2 * DAY:
            typical = median(baseline)
            mad = median(abs(v - typical) for v in baseline)
            if jump * DAY / (ts - prev_time) > max(GIB, max(0, typical) + 4 * max(mad, GIB / 8)):
                result["alerts"].append("above_baseline")
    return result


def evaluate(rows, current, names, days, free_percent):
    now = current["time"]
    results = {}
    for letter, volume in current["volumes"].items():
        series = [(now, volume)]
        for row in reversed(rows):
            if now - row["time"] > days * DAY:
                break
            item = row["volumes"].get(letter)
            if not item or item["volume"] != volume["volume"] or item["total"] != volume["total"]:
                break
            series.append((row["time"], item))
        results[letter] = summarize(series[::-1], names, free_percent)
    return results


def history(report, record=False, days=30, free_percent=10, *, directory=None, now=None):
    if directory is None:
        directory = Path(os.environ["LOCALAPPDATA"]) / "WindowsSpaceCleanup"
    now = int(time.time()) if now is None else now
    current, names = observation(report, now)
    path = directory / "history-v1.json"

    def analyze():
        rows = load(path)
        if rows and rows[-1]["time"] > now:
            raise ValueError("History clock moved backwards")
        today = datetime.fromtimestamp(now).date()
        previous = [
            row
            for row in rows
            if (today - datetime.fromtimestamp(row["time"]).date()).days in range(1, MAX_HISTORY)
        ]
        result = evaluate(previous, current, names, days, free_percent)
        # Same-day samples inform short-term jumps, never inflate daily trend confidence.
        if rows and datetime.fromtimestamp(rows[-1]["time"]).date() == today:
            for letter, volume in current["volumes"].items():
                saved = rows[-1]["volumes"].get(letter)
                if (
                    not saved
                    or saved["volume"] != volume["volume"]
                    or saved["total"] != volume["total"]
                ):
                    result[letter] = summarize([(now, volume)], names, free_percent)
                    continue
                delta = saved["free"] - volume["free"]
                result[letter]["intraday_delta"] = delta
                if (
                    delta >= max(2 * GIB, volume["total"] * 0.02)
                    and "sudden_growth" not in result[letter]["alerts"]
                ):
                    result[letter]["alerts"].append("sudden_growth")
        if record:
            if not current["volumes"]:
                raise ValueError("No disk readings to save")
            store(path, previous + [current])
        return dict(days=days, free_percent=free_percent, recorded=record, volumes=result)

    try:
        if not record:
            return analyze()
        if not plain(directory.parent):
            raise ValueError("History parent is not local")
        directory.mkdir(exist_ok=True)
        if not plain(directory):
            raise ValueError("History folder is a link")
        lock = directory / "history.lock"
        if os.path.lexists(lock) and (not plain(lock) or lock.lstat().st_nlink != 1):
            raise ValueError("Unexpected lock file")
        with lock.open("a+b") as handle:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return analyze()
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        if record:
            raise ValueError(
                "History write refused. Check storage, clock and existing history."
            ) from exc
        return dict(
            days=days,
            free_percent=free_percent,
            recorded=False,
            error="history_unavailable",
            volumes=evaluate([], current, names, days, free_percent),
        )
