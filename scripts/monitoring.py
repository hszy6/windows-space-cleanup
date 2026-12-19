"""Opt-in, interactive user only. No cleanup or migration in the scheduled action."""

import ctypes
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import report
import trends
from audit import plain

REPORT_MARKER = b"<!-- WindowsSpaceCleanup monitor v1 -->"
NOTIFY = """
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
$icon=New-Object System.Windows.Forms.NotifyIcon
try {
 $icon.Icon=[System.Drawing.SystemIcons]::Information
 $icon.Visible=$true
 $icon.ShowBalloonTip(8000,'Windows Space Cleanup',$env:WSC_MESSAGE,[System.Windows.Forms.ToolTipIcon]::Info)
 Start-Sleep -Seconds 9
} finally { $icon.Dispose() }
"""
LABELS = {
    "low_free": "空间不足",
    "sudden_growth": "用量突增",
    "above_baseline": "增长异常",
    "reserve_soon": "预计 30 天内触线",
}


def powershell(script, **env):
    folder = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetSystemDirectoryW(folder, len(folder)):
        raise OSError("Missing Windows system folder")
    exe = Path(folder.value) / "WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run(
        [
            str(exe),
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + script,
        ],
        env={**os.environ, **env},
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=45,
    )
    if result.returncode:
        raise ValueError(
            "Windows scheduler or notification error: "
            + result.stderr.decode("utf8", "replace")[:500]
        )
    return result.stdout.decode("utf-8-sig")


def schedule(args, *, storage=False):
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", args.at):
        raise ValueError("Use HH:MM in local time")
    exe = Path(sys.executable)
    if exe.with_name("pythonw.exe").is_file():
        exe = exe.with_name("pythonw.exe")
    if storage:
        script_path = Path(__file__).resolve().parents[1] / "desktop/guard.py"
        if not plain(script_path) or not script_path.is_file():
            raise ValueError("Missing storage checker")
        cmd = ["-I", "-B", str(script_path), "--daily"]
    else:
        cmd = ["-I", "-B", str(Path(__file__).resolve().with_name("space.py"))]
        if args.config:
            cmd.extend(["--config", str(args.config.absolute())])
        cmd.extend(["monitor", "run"])
        if args.backup_reminder:
            cmd.append("--backup-reminder")
    if any("%" in v for v in [str(exe), *cmd]):
        raise ValueError("Task paths must not contain environment expansion")
    script = Path(__file__).with_name("schedule.ps1").read_text(encoding="utf-8-sig")
    return json.loads(
        powershell(
            script,
            WSC_OP=args.operation,
            WSC_MODE="storage" if storage else "monitor",
            WSC_AT=args.at,
            WSC_PYTHON=str(exe),
            WSC_ARGS=subprocess.list2cmdline(cmd),
        )
    )


def run(data, cfg, remind=False, *, directory=None, now=None):
    directory = directory or Path(os.environ["LOCALAPPDATA"]) / "WindowsSpaceCleanup"
    now = now or datetime.now()
    stamp = int(now.timestamp())
    views = {}
    for key, days in [("week", 7), ("month", 30), ("latest", cfg["days"])]:
        views[key] = trends.history(
            data, key == "latest", days, cfg["warn_free"], directory=directory, now=stamp
        )
    home = directory / "monitor"
    home.mkdir(exist_ok=True)
    if not plain(home):
        raise ValueError("Invalid monitor directory")
    alerts = [
        f"{drive} {LABELS[a]}"
        for drive, v in views["latest"]["volumes"].items()
        for a in v["alerts"]
    ]
    q = data.get("quarantine", {})
    if q.get("over_limit") or q.get("review"):
        alerts.append("隔离区容量或保留期限需要复核")
    if q.get("interrupted") or q.get("unknown") or q.get("unavailable"):
        alerts.append("隔离区有未完成批次或状态异常")
    periods = {
        "week": f"{now.isocalendar().year}-W{now.isocalendar().week:02d}",
        "month": now.strftime("%Y-%m"),
        "latest": "latest",
    }
    created = []
    for key, period in periods.items():
        dest = home / (period + ".html")
        if os.path.lexists(dest):
            if not plain(dest) or not dest.is_file() or dest.stat().st_nlink != 1:
                raise ValueError("Invalid monitor output")
            with dest.open("rb") as f:
                if f.read(len(REPORT_MARKER)) != REPORT_MARKER:
                    raise ValueError("Unexpected file in monitor output directory")
            if key != "latest":
                continue
        with tempfile.TemporaryDirectory(dir=home) as tmp:
            path = Path(tmp) / "report.html"
            report.export(dict(data, history=views[key]), path)
            path.write_bytes(REPORT_MARKER + b"\n" + path.read_bytes())
            if key == "latest":
                os.replace(path, dest)
            else:
                path.rename(dest)
        created.append(dest.name)
        if key == "month" and remind:
            alerts.append("请核对迁移备份及可恢复性")
    notified = False
    if alerts:
        try:
            powershell(NOTIFY, WSC_MESSAGE=" · ".join(alerts)[:240])
            notified = True
        except (ValueError, OSError, subprocess.SubprocessError):
            pass
    return dict(
        status="recorded",
        folder=str(home),
        reports=created,
        alerts=alerts,
        notification_requested=notified,
    )
