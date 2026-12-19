"""Install a skill without overwriting data. Uninstall moves it out of skills."""

import argparse
import hashlib
import os
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path

NAME = "windows-space-cleanup"
FILES = """VERSION SKILL.md README.md README.en.md NOTICE.md CHANGELOG.md SECURITY.md CONTRIBUTING.md
agents/openai.yaml docs/experience.md docs/insights.md docs/preferences.md docs/preview.svg
docs/planning.md docs/testing.md docs/stability.md references/migration.md examples/demo.py tools/benchmark.py
references/storage.md desktop/storage_plan.py desktop/organize.py desktop/originals.py desktop/locations.py desktop/personal.py desktop/standard.py desktop/virtual.py desktop/workapps.py
references/checkup.md scripts/checkup.py scripts/checkup_report.py scripts/storage.py
scripts/staging.py scripts/goals.py scripts/guidance.py scripts/picker.py references/routine.md references/goals.md scripts/english.py scripts/planner.py scripts/adapters.py scripts/audit.py scripts/cleanup.py scripts/dashboard.html scripts/duplicates.py
scripts/operations.py scripts/scanning.py scripts/migration.py scripts/monitoring.py scripts/preferences.py scripts/report.py scripts/schedule.ps1
scripts/sheets.py scripts/space.py scripts/specialists.py scripts/trends.py scripts/vault.py scripts/views.py
setup_skill.py""".split()


ROOT = Path(__file__).resolve().parent
REQUIRED = (
    "SKILL.md",
    "VERSION",
    "scripts/space.py",
    "scripts/dashboard.html",
    "agents/openai.yaml",
)
BLOCK = 0x400 | 0x1000 | 0x40000 | 0x400000


def check(path):
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Use an absolute directory")
    for p in [*reversed(path.parents), path]:
        try:
            attrs = p.lstat().st_file_attributes
        except FileNotFoundError:
            continue
        if attrs & BLOCK:
            raise ValueError("Choose the actual local directory, not a link or placeholder")


def verify(root):
    check(root)
    for name in REQUIRED:
        check(root / name)
        if not (root / name).is_file():
            raise ValueError("Incomplete installation")
    if "name: " + NAME not in (root / "SKILL.md").read_text(encoding="utf8").splitlines()[:5]:
        raise ValueError("Unexpected skill name")


def version(root):
    verify(root)
    value = (root / "VERSION").read_text(encoding="utf8").strip()
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-rc\.(\d+))?", value, re.ASCII)
    if not match:
        raise ValueError("Invalid version")
    return (*map(int, match.groups()[:3]), match[4] is None, int(match[4] or 0))


def digest(root):
    verify(root)
    result = hashlib.sha256()

    def visit(folder):
        for p in sorted(folder.iterdir()):
            check(p)
            result.update(p.relative_to(root).as_posix().encode() + b"\0")
            if p.is_dir():
                result.update(b"D")
                visit(p)
            else:
                h = hashlib.sha256()
                with p.open("rb") as f:
                    for block in iter(lambda: f.read(1024**2), b""):
                        h.update(block)
                result.update(b"F" + h.digest())

    visit(root)
    return result.hexdigest()


def backup_list(folder):
    check(folder)
    result = []
    if folder.exists():
        for p in folder.iterdir():
            if re.fullmatch(NAME + "-[0-9a-f]{32}", p.name):
                check(p)
                manifest = p.with_suffix(".sha256")
                check(manifest)
                if manifest.is_file():
                    result.append((manifest.stat().st_mtime_ns, p))
    return [p for _, p in sorted(result, reverse=True)]


def stage_package(stage):
    for name in FILES:
        source = ROOT / name
        check(source)
        target = stage / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        if target.read_bytes() != source.read_bytes():
            raise ValueError("Copy verification failed")
    verify(stage)


def rename_checked(source, dest):
    # Temporary open handles can block a directory rename on Windows.
    # Never replace an occupied destination or switch to a non-atomic copy.
    for delay in (0, 0.04, 0.12, 0.3):
        if delay:
            time.sleep(delay)
        check(source)
        check(dest)
        if os.path.lexists(dest):
            raise FileExistsError("Installation or backup path is occupied")
        try:
            return source.rename(dest)
        except PermissionError as exc:
            if getattr(exc, "winerror", None) not in (5, 32) or delay == 0.3:
                raise


def change(action, home, dest, apply, backup):
    folder = home / "skill-backups"
    check(folder)
    if action == "versions":
        result = []
        for p in backup_list(folder):
            try:
                valid = digest(p) == p.with_suffix(".sha256").read_text(encoding="ascii").strip()
                label = (p / "VERSION").read_text(encoding="utf8").strip()
            except (ValueError, OSError):
                valid, label = False, "unknown"
            result.append((p.name, label, valid))
        return result
    archive = folder / (NAME + "-" + uuid.uuid4().hex)
    check(archive)
    if action == "rollback":
        choices = backup_list(folder)
        source = next((p for p in choices if backup is None or p.name == backup), None)
        if not source:
            raise ValueError("No matching backup")
        expected = source.with_suffix(".sha256").read_text(encoding="ascii").strip()
        if digest(source) != expected:
            raise ValueError("Backup changed")
    elif action == "upgrade":
        if dest.is_relative_to(ROOT) or ROOT.is_relative_to(dest) or version(ROOT) <= version(dest):
            raise ValueError("Run upgrade from a separate, newer package")
        source = ROOT
    elif action == "uninstall":
        source = None
    else:
        raise ValueError("Unknown operation")
    existing = os.path.lexists(dest)
    if existing or action != "rollback":
        previous = digest(dest)
    if not apply:
        return archive if not source else source
    folder.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp) / NAME
        if action == "upgrade":
            stage_package(stage)
        elif action == "rollback":
            shutil.copytree(source, stage, symlinks=True)
            if digest(stage) != expected:
                raise ValueError("Rollback copy changed")
        if existing:
            if previous != digest(dest):
                raise ValueError("Installation changed")
            with archive.with_suffix(".sha256").open("x", encoding="ascii") as f:
                f.write(previous)
            rename_checked(dest, archive)
        try:
            if source:
                rename_checked(stage, dest)
        except OSError:
            if existing and not os.path.lexists(dest):
                rename_checked(archive, dest)
            raise
    return archive if existing else dest


def manage(action, home, apply=False, backup=None):
    if os.name != "nt":
        raise OSError("Windows required")
    import ctypes

    if len(home.drive) != 2 or ctypes.windll.kernel32.GetDriveTypeW(home.anchor) != 3:
        raise ValueError("Choose a local fixed drive")
    check(home)
    dest = home / "skills" / NAME
    check(dest)
    if backup and action != "rollback":
        raise ValueError("--backup is only valid for rollback")
    if action != "install":
        if apply and action != "versions":
            import msvcrt

            lock = home / ".windows-space-cleanup.lock"
            check(lock)
            with lock.open("a+b") as f:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                return change(action, home, dest, True, backup)
        return change(action, home, dest, False, backup)
    verify(ROOT)
    if os.path.lexists(dest) or dest.is_relative_to(ROOT):
        raise FileExistsError(
            "Existing or overlapping installation. Keep a backup before upgrading."
        )
    if apply:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            stage = Path(tmp) / NAME
            stage_package(stage)
            rename_checked(stage, dest)
    return dest


if __name__ == "__main__":
    import sys

    if sys.stdout is not None:
        sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("install", "uninstall", "upgrade", "versions", "rollback")
    )
    parser.add_argument(
        "--home", type=Path, default=Path(os.getenv("CODEX_HOME") or Path.home() / ".codex")
    )
    parser.add_argument("--backup", help="Exact directory name from versions (defaults to latest)")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(
        "Applied" if args.apply else "Preview",
        manage(args.action, args.home, args.apply, args.backup),
    )
