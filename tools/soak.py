"""Repeated real NTFS scans and a simulated calendar, using synthetic data only."""

import argparse
import ctypes
import gc
import json
import sys
import tempfile
import time
import tracemalloc
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit  # noqa: E402
import migration  # noqa: E402
import monitoring  # noqa: E402
import operations  # noqa: E402
import preferences  # noqa: E402
import scanning  # noqa: E402
import trends  # noqa: E402


def desktop():
    osver = sys.getwindowsversion()
    major, minor, build = osver[:3]
    if osver.product_type != 1 or (major, minor) != (10, 0) or build < 10240:
        raise ValueError("Requires Windows 10 or 11 client")
    return dict(client=11 if build >= 22000 else 10, build=build, python=sys.version.split()[0])


def resources():
    gc.collect()
    count = ctypes.c_ulong()
    if not ctypes.windll.kernel32.GetProcessHandleCount(ctypes.c_void_p(-1), ctypes.byref(count)):
        raise ctypes.WinError()
    return count.value, tracemalloc.get_traced_memory()[0]


def calendar(folder, days):
    cfg = preferences.defaults()
    start = datetime(2023, 12, 20, 12)
    periods = set()
    data = dict(cleanup={}, folders=[], drives={folder.anchor: dict(total=100 * trends.GIB)})
    volume = data["drives"][folder.anchor]
    notified = 0
    with patch.object(monitoring, "powershell", return_value="") as notify:
        for i in range(days):
            now = start + timedelta(days=i)
            volume["free"] = (5 if i % 30 == 0 else 55) * trends.GIB
            volume["used"] = volume["total"] - volume["free"]
            iso = now.isocalendar()
            names = {now.strftime("%Y-%m.html"), f"{iso.year}-W{iso.week:02d}.html"}
            result = monitoring.run(data, cfg, directory=folder, now=now)
            if set(result["reports"]) != {"latest.html"} | (names - periods):
                raise ValueError("Unexpected report rotation")
            if i % 30 == 0 and not result["notification_requested"]:
                raise ValueError("Missing capacity alert")
            periods.update(names)
            if i % 30 == 0:
                repeat = monitoring.run(data, cfg, directory=folder, now=now)
                if repeat["reports"] != ["latest.html"]:
                    raise ValueError("Duplicate period")
            notify.reset_mock()
            notified += int(result["notification_requested"])
    history = trends.load(folder / "history-v1.json")
    if len(history) != min(days, trends.MAX_HISTORY) or history[-1]["time"] != int(now.timestamp()):
        raise ValueError("Invalid retained history")
    if {p.name for p in (folder / "monitor").iterdir()} != periods | {"latest.html"}:
        raise ValueError("Unexpected monitor output")
    return dict(
        simulated_days=days, reports=len(periods) + 1, retained=len(history), alert_days=notified
    )


def awake_time():
    # Exclude sleep and hibernation from timed soak evidence.
    ticks = ctypes.c_ulonglong()
    if not ctypes.windll.kernel32.QueryUnbiasedInterruptTime(ctypes.byref(ticks)):
        raise ctypes.WinError()
    return ticks.value / 10_000_000


def cycles(folder, rounds, seconds, log):
    root = folder / "fixture"
    root.mkdir()
    for i in range(64):
        (root / f"中文 {i}.dat").write_bytes(b"sample")
    changing = root / "changing.dat"
    start = time.monotonic()
    awake_start = awake_time()
    n = 0
    reused = 0
    baseline = None
    while n < rounds or awake_time() - awake_start < seconds:
        size = 1 + n % 127
        changing.write_bytes(b"x" * size)
        with operations.exclusive():
            for mode in (False, True, True):
                with scanning.session(incremental=mode) as session:
                    row = audit.measure(root)
                if row.get("status") != "ok" or row["bytes"] != 384 + size or row["files"] != 65:
                    raise ValueError("Incorrect scan result")
            reused += session.stats["reused"]
        n += 1
        if n == min(50, rounds):
            baseline = resources()
        if n % (20 if seconds else 500) == 0 or n == 1:
            log(
                dict(
                    event="progress",
                    cycles=n,
                    elapsed=round(time.monotonic() - start, 2),
                    awake=round(awake_time() - awake_start, 2),
                )
            )
        if seconds:
            time.sleep(max(0, min(30, seconds / rounds, seconds - (awake_time() - awake_start))))
    handles, mem = resources()
    if not reused or handles > baseline[0] + 8 or mem > baseline[1] + 8 * 1024**2:
        raise ValueError(
            f"Resource check failed: reused={reused}, handles={handles - baseline[0]}, bytes={mem - baseline[1]}"
        )
    return dict(
        cycles=n,
        awake=round(awake_time() - awake_start, 2),
        scans=3 * n,
        reused=reused,
        handle_delta=handles - baseline[0],
        python_bytes_delta=mem - baseline[1],
        elapsed=round(time.monotonic() - start, 2),
    )


def run(folder, rounds, days, seconds, log):
    system = desktop()
    if (
        not audit.plain(folder)
        or not folder.is_dir()
        or rounds < 1
        or not 1 <= days <= 3650
        or seconds < 0
    ):
        raise ValueError("Invalid local folder or workload")
    migration.volume(folder)
    log(dict(event="start", **system))
    with tempfile.TemporaryDirectory(dir=folder, prefix="wsc-soak-") as tmp:
        state = Path(tmp) / "state"
        state.mkdir()
        # A Mock records every lookup and skews retained allocation measurements.
        with patch.object(operations, "home", new=lambda: state):
            simulated = calendar(state, days)
            log(dict(event="calendar", **simulated))
            tracemalloc.start()
            try:
                stress = cycles(state, rounds, seconds, log)
            finally:
                tracemalloc.stop()
    log(dict(event="passed", **system, **simulated, **stress))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=Path, required=True)
    parser.add_argument("--cycles", type=int, default=10000)
    parser.add_argument("--days", type=int, default=400)
    parser.add_argument("--seconds", type=int, default=0)
    args = parser.parse_args()
    run(
        args.parent,
        args.cycles,
        args.days,
        args.seconds,
        lambda item: print(json.dumps(item), flush=True),
    )
