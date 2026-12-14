"""Local coordination and bounded, path-free history for changes."""

import json
import msvcrt
import os
import platform
import shutil
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import migration as mg
import preferences
from audit import plain


def home():
    return preferences.default_path().parent


def safe(path):
    if mg.present(path):
        mg.require(
            plain(path) and path.is_file() and path.stat().st_nlink == 1, "Unexpected state file"
        )
        return True
    return False


def read(path, default):
    if not safe(path):
        return default
    mg.require(path.stat().st_size < 16 * 1024**2, "Oversized state")
    return json.loads(path.read_text(encoding="utf8"))


def save(path, value):
    safe(path)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp) / "state"
        with stage.open("x", encoding="utf8") as f:
            json.dump(value, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(stage, path)


@contextmanager
def exclusive():
    root = home()
    mg.require(plain(root.parent), "Unsafe local data parent")
    root.mkdir(exist_ok=True)
    mg.require(plain(root), "Unsafe local state")
    path = root / "changes.lock"
    safe(path)
    with path.open("a+b") as handle:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as e:
            raise ValueError("Another task owns the write lock or locking is unavailable") from e
        yield


def history(limit=50):
    rows = read(home() / "operations-v1.json", [])
    mg.require(
        isinstance(rows, list) and all(isinstance(row, dict) for row in rows),
        "Invalid operation history",
    )
    return rows[-limit:][::-1]


@contextmanager
def transaction(action, group=None):
    with exclusive():
        path = home() / "operations-v1.json"
        rows = history(499)[::-1]
        for old in rows:
            if old.get("status") == "started":
                old["status"] = "interrupted"
        record = dict(
            id=uuid.uuid4().hex, action=action, started=int(time.time()), status="started"
        )
        if group:
            record["group"] = group
        rows.append(record)
        save(path, rows)
        result = {}
        try:
            yield result
            record["status"] = result.get("status", "complete")
            if result.get("skipped"):
                record["status"] = "partial"
            for k in (
                "batch",
                "count",
                "bytes",
                "files",
                "moved",
                "retained",
                "removed",
                "completed",
                "skipped",
                "restore_action",
                "free_before",
                "free_after",
                "logical_bytes",
            ):
                if k in result and isinstance(result[k], (str, int)):
                    record[k] = result[k]
        except BaseException as exc:
            record.update(status="stopped", error=type(exc).__name__)
            raise
        finally:
            record["finished"] = int(time.time())
            try:
                save(path, rows)
            except (OSError, ValueError):
                print(
                    "Operation history incomplete. Check current state before retrying.",
                    file=sys.stderr,
                )


def doctor(config=None):
    import subprocess
    from types import SimpleNamespace

    import monitoring
    import trends
    import vault

    checks = {}

    def check(key, fn):
        try:
            checks[key] = dict(ok=True, detail=fn())
        except (
            ValueError,
            OSError,
            KeyError,
            TypeError,
            subprocess.SubprocessError,
            RecursionError,
        ) as e:
            checks[key] = dict(ok=False, error=type(e).__name__)
            return None
        return checks[key]["detail"]

    root = home()

    def storage():
        p = root if mg.present(root) else root.parent
        mg.require(plain(p) and p.is_dir() and os.access(p, os.W_OK), "Local storage unavailable")
        return dict(free=shutil.disk_usage(p).free, write_access_estimate=True)

    check("storage", storage)
    check("history", lambda: len(trends.load(root / "history-v1.json")))

    def recent():
        rows = history(500)
        return dict(
            count=len(rows),
            unconfirmed=sum(
                r.get("status") in ("started", "interrupted", "partial", "stopped") for r in rows
            ),
        )

    check("operations", recent)
    cfg = check("settings", lambda: preferences.load(config))
    if cfg:
        checks["settings"] = dict(ok=True)
        summary = check("quarantine", lambda: vault.batches(cfg)["summary"])
        if summary and any(summary[k] for k in ("unknown", "interrupted", "review", "over_limit")):
            checks["quarantine"]["ok"] = False

        def check_ntfs():
            folder = Path(cfg["quarantine_dir"])
            mg.volume(folder)
            return dict(
                drive=folder.drive, filesystem="NTFS", free=shutil.disk_usage(folder.parent).free
            )

        check("volume", check_ntfs)
    from scanning import Session

    check("inventory_cache", lambda: Session(incremental=True).load())
    check(
        "scheduler",
        lambda: monitoring.schedule(
            SimpleNamespace(operation="status", at="09:00", backup_reminder=False, config=None)
        ),
    )
    check(
        "assets",
        lambda: mg.require(
            all(Path(__file__).with_name(n).is_file() for n in ("dashboard.html", "schedule.ps1")),
            "Missing runtime file",
        ),
    )
    return dict(
        status="ok" if all(c["ok"] for c in checks.values()) else "review",
        python=platform.python_version(),
        windows=platform.version(),
        checks=checks,
    )
