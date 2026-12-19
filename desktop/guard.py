"""A separate, opt-in scheduled check. The task accepts no plan or operation parameters."""

import subprocess
import sys
import time
from argparse import Namespace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "desktop")]

import migration as mg  # noqa: E402
import monitoring  # noqa: E402
import operations  # noqa: E402
import organize  # noqa: E402
import preferences  # noqa: E402

LAST = "storage-check-v1.json"


def schedule(action, at="09:00"):
    mg.require(
        action in ("status", "preview", "install", "pause", "resume", "uninstall"),
        "Invalid daily check",
    )
    history = organize.history() if action in ("install", "resume") else None
    if history is not None:
        mg.require(
            history["rules"]
            and history["stack"]
            and history["stack"][-1]["status"] == "applied"
            and "seen" in history["stack"][-1],
            "请先在首页确认并保存存储规范 / Save your storage rules first",
        )
        organize.validate(history["rules"], preferences.load())
    result = monitoring.schedule(Namespace(operation=action, at=at), storage=True)
    result.pop("xml", None)
    try:
        last = operations.read(operations.home() / LAST, {})
        if type(last) is dict and type(last.get("time")) is int and type(last.get("count")) is int:
            result["last"] = {k: last[k] for k in ("time", "count")}
    except (OSError, ValueError):
        pass
    return result


def daily():
    # A single bounded, path-free snapshot, independent of the space-report history.
    with operations.exclusive():
        status = "ok"
        changes = []
        try:
            db = organize.history()
            if not db["stack"] or not db["rules"]:
                status = "unconfigured"
            elif db["stack"][-1]["status"] != "applied":
                status = "interrupted"
            else:
                data = organize.survey(preferences.load())
                if not data["drives"] or data.get("invalid"):
                    status = "unavailable"
                else:
                    changes = sorted((r["key"], r["event"]) for r in data["rows"] if r["event"])
                    changes.extend([("missing", "review")] * data["events"].get("missing", 0))
        except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
            status = "unavailable"
        count = len(changes)
        path = operations.home() / LAST
        old = operations.read(path, {})
        signature = mg.signature([status, changes])
        sent = type(old) is dict and old.get("signature") == signature and old.get("sent") is True
        notify = count or status in ("interrupted", "unavailable")
        record = dict(
            time=int(time.time()), count=count, status=status, signature=signature, sent=sent
        )
        operations.save(path, record)
    if notify and not sent:
        message = (
            f"空间助手发现 {count} 个存储位置需要核对。请打开首页查看。"
            if count
            else "空间助手未能完成存储检查，请打开首页核对。"
        )
        try:
            monitoring.powershell(monitoring.NOTIFY, WSC_MESSAGE=message)
        except (ValueError, OSError, subprocess.SubprocessError):
            return record
        with operations.exclusive():
            if operations.read(path, {}) == record:
                record["sent"] = True
                operations.save(path, record)
    return record


if __name__ == "__main__":
    if sys.argv[1:] != ["--daily"]:
        raise SystemExit(2)
    daily()
