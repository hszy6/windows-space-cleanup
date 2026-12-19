"""Format one tracked Python file via stdin. Directory arguments are never passed to Ruff."""

import argparse
import ast
import hashlib
import os
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]


def target(root, name):
    rel = PurePosixPath(name)
    if (
        not isinstance(name, str)
        or rel.as_posix() != name
        or rel.suffix != ".py"
        or ".." in rel.parts
        or any(ch in name for ch in "\\:*?[]<>|\0")
        or (
            name != "setup_skill.py"
            and rel.parts[0] not in {"desktop", "scripts", "tests", "examples", "tools"}
        )
    ):
        raise ValueError(
            "Pass exactly one repository-relative Python filename using forward slashes"
        )
    path = root / name
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("Linked or invalid file")
    for part in (path, *path.parents):
        if part.is_symlink() or getattr(part.lstat(), "st_file_attributes", 0) & 1024:
            raise ValueError("Redirected path")
    tracked = subprocess.check_output(
        ["git", "--literal-pathspecs", "ls-files", "-z", "--", name], cwd=root
    )
    if tracked != name.encode() + b"\0":
        raise ValueError("Only an explicitly tracked file can be formatted")
    return path


def snapshot(root, name):
    path = target(root, name)
    st = path.stat()
    return (path, st.st_dev, st.st_ino, st.st_mtime_ns, path.read_bytes())


def run(name, apply=None):
    before = snapshot(ROOT, name)
    path, *ids, data = before
    formatted = subprocess.run(
        [
            "ruff",
            "format",
            "--isolated",
            "--no-cache",
            "--line-length",
            "100",
            "--target-version",
            "py310",
            "--stdin-filename",
            "input.py",
            "-",
        ],
        input=data,
        stdout=subprocess.PIPE,
        cwd=ROOT,
        check=True,
    ).stdout
    if ast.dump(ast.parse(data)) != ast.dump(ast.parse(formatted)):
        raise ValueError("Formatting changed Python semantics")
    digest = hashlib.sha256(repr((path, ids, data, formatted)).encode()).hexdigest()
    if apply is None:
        return "unchanged" if data == formatted else digest
    if digest != apply or snapshot(ROOT, name) != before:
        raise ValueError("Review the exact path and changes again")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as pending:
        pending.write(formatted)
        pending.flush()
        os.fsync(pending.fileno())
    if snapshot(ROOT, name) != before or Path(pending.name).read_bytes() != formatted:
        raise ValueError("Files changed during formatting")
    os.replace(pending.name, path)
    return "formatted"


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("file")
    parser.add_argument("--apply")
    args = parser.parse_args()
    print(args.file, run(args.file, args.apply))


if __name__ == "__main__":
    main()
