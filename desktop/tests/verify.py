"""Check both artifacts, including the installed executable. Run from the source checkout."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from build import NAME, VERSION  # noqa: E402


def run(build, scratch):
    if not scratch.is_dir() or scratch.drive.lower() == Path(tempfile.gettempdir()).drive.lower():
        raise ValueError("Choose an existing test folder on a second NTFS volume")
    if sys.getwindowsversion().product_type != 1:
        raise ValueError("Desktop client required")
    portable = build / (NAME + ".zip")
    wizard = build / (NAME + "-Setup.exe")
    expected = "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in (wizard, portable)
    )
    if (build / "SHA256SUMS.txt").read_text(encoding="ascii") != expected:
        raise ValueError("Wrong package digest")
    work = Path(tempfile.mkdtemp(prefix="桌面测试 ", dir=scratch))
    # Keep the test installation and the captured windows for local inspection.
    env = dict(os.environ, TEMP=str(work), TMP=str(work))
    subprocess.run(
        [str(wizard), "--self-test"],
        env=env,
        check=True,
        timeout=45,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    (folder,) = list(work.glob("WindowsSpaceCleanup-*"))
    with ZipFile(portable) as z:
        if z.read("VERSION").decode("ascii").strip() != VERSION:
            raise ValueError("Version mismatch")
        files = set(z.namelist())
        if (
            len(files) != len(z.namelist())
            or z.testzip()
            or any(n.startswith(("/", "\\")) or ":" in n or ".." in Path(n).parts for n in files)
        ):
            raise ValueError("Unexpected portable archive")
        actual = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
        if actual != files | {"setup-test.png"}:
            raise ValueError("Unexpected installation file list")
        for name in files:
            if z.read(name) != (folder / name).read_bytes():
                raise ValueError("Unexpected installation contents")
    subprocess.run(
        [str(folder / "SpaceCleanup.exe"), "--self-test", "--capture"],
        check=True,
        timeout=45,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    for name in ("setup-test.png", "overview.png"):
        if (folder / name).stat().st_size < 10000:
            raise ValueError("Missing desktop capture")
    for suite in ("test_desktop.py", "test_organize.py", "test_phase3.py", "test_phase4.py"):
        subprocess.run(
            [str(folder / "runtime/python.exe"), "-I", "-B", str(HERE / suite)],
            env=dict(os.environ, WSC_TEST_TARGET=str(work), WSC_APP=str(folder)),
            check=True,
            timeout=150,
        )
    print(
        json.dumps(
            dict(
                build=sys.getwindowsversion().build,
                files=len(files),
                folder=str(folder),
                installer="passed",
                native_startup="passed",
                engine="passed",
                archive_match=True,
            )
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    args = parser.parse_args()
    run(args.build.resolve(), args.scratch.resolve())
