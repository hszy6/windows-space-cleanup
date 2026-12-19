"""Exercise a packaged skill in disposable directories, without personal data."""

import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from package_skill import NAME, payload, version


def check(folder):
    archive = folder / f"{NAME}-{version()}.zip"
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if archive.with_suffix(".zip.sha256").read_text(encoding="ascii").split() != [
        digest,
        archive.name,
    ]:
        raise ValueError("Checksum mismatch")
    expected = payload()
    with tempfile.TemporaryDirectory(prefix="空间 测试 ") as tmp:
        root = Path(tmp)
        with ZipFile(archive) as z:
            if z.namelist() != list(expected) or any(z.read(k) != v for k, v in expected.items()):
                raise ValueError("Unexpected archive contents")
            z.extractall(root)
        home = root / "Codex Home"
        installed = home / "skills" / NAME

        def run(*args):
            subprocess.run(
                [sys.executable, "-B", *args], cwd=root, check=True, timeout=90, capture_output=True
            )

        setup = root / NAME / "setup_skill.py"
        run(setup, "install", "--home", home, "--apply")
        for ext in ("html", "csv", "xlsx"):
            target = root / ("demo." + ext)
            run(installed / "examples/demo.py", target)
            if target.stat().st_size < 100:
                raise ValueError("Empty demo")
        run(installed / "scripts/space.py", "--help")
        for command in ("check", "plan", "undo"):
            run("-I", installed / "desktop/storage_plan.py", command, "--help")
        for action in ("checkup", "goal", "goal-step", "holds", "unstage"):
            run(installed / "scripts/space.py", action, "--help")
        run(setup, "uninstall", "--home", home, "--apply")
        if installed.exists() or len(list((home / "skill-backups").glob("*/SKILL.md"))) != 1:
            raise ValueError("Unexpected uninstall state")
    print("Verified archive, installation, CLI, three demo formats and backup")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
