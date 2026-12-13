"""Install a skill without overwriting data. Uninstall moves it out of skills."""

import argparse
import os
import shutil
import tempfile
import uuid
from pathlib import Path

NAME = "windows-space-cleanup"
FILES = """VERSION SKILL.md README.md README.en.md NOTICE.md CHANGELOG.md SECURITY.md CONTRIBUTING.md
agents/openai.yaml docs/experience.md docs/insights.md docs/preferences.md docs/preview.svg
docs/testing.md docs/stability.md references/migration.md examples/demo.py tools/benchmark.py
scripts/adapters.py scripts/audit.py scripts/cleanup.py scripts/dashboard.html scripts/duplicates.py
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


def manage(action, home, apply=False):
    if os.name != "nt":
        raise OSError("Windows required")
    import ctypes

    if len(home.drive) != 2 or ctypes.windll.kernel32.GetDriveTypeW(home.anchor) != 3:
        raise ValueError("Choose a local fixed drive")
    check(home)
    dest = home / "skills" / NAME
    check(dest)
    if action == "uninstall":
        verify(dest)
        archive = home / "skill-backups" / (NAME + "-" + uuid.uuid4().hex)
        check(archive)
        if apply:
            archive.parent.mkdir(parents=True, exist_ok=True)
            dest.rename(archive)
        return archive
    if action != "install":
        raise ValueError("Unknown operation")
    verify(ROOT)
    if os.path.lexists(dest) or dest.is_relative_to(ROOT):
        raise FileExistsError(
            "Existing or overlapping installation. Keep a backup before upgrading."
        )
    if apply:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            stage = Path(tmp) / NAME
            for name in FILES:
                source = ROOT / name
                check(source)
                target = stage / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
            verify(stage)
            stage.rename(dest)
    return dest


if __name__ == "__main__":
    import sys

    if sys.stdout is not None:
        sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "uninstall"))
    parser.add_argument(
        "--home", type=Path, default=Path(os.getenv("CODEX_HOME") or Path.home() / ".codex")
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print("Applied" if args.apply else "Preview", manage(args.action, args.home, args.apply))
