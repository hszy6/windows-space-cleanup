"""Build and verify a versioned skill bundle from an explicit file list."""

import argparse
import hashlib
import re
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))
from setup_skill import FILES, NAME  # noqa: E402


def version():
    value = (ROOT / "VERSION").read_text(encoding="utf8").strip()
    if not re.fullmatch(
        r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-rc\.[1-9]\d*)?", value, re.ASCII
    ):
        raise ValueError("Invalid VERSION")
    return "v" + value


def payload():
    files = {}
    for name in sorted(FILES):
        path = ROOT / name
        if not path.is_file() or path.resolve() != path or path.is_symlink():
            raise ValueError("Missing or redirected package file: " + name)
        files[NAME + "/" + name] = path.read_bytes().replace(b"\r\n", b"\n")
    return files


def build(out, tag=None):
    expected = version()
    if tag is not None and tag != expected:
        raise ValueError("The tag must match VERSION")
    files = payload()
    out.mkdir(exist_ok=True, parents=True)
    archive = out / f"{NAME}-{expected}.zip"
    check = out / (archive.name + ".sha256")
    if archive.exists() or check.exists():
        raise FileExistsError("Use a new output directory")
    with tempfile.TemporaryDirectory(dir=out) as temp:
        staged = Path(temp) / archive.name
        with ZipFile(staged, "x") as z:
            for name, data in files.items():
                info = ZipInfo(name)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                z.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
        with ZipFile(staged) as z:
            if z.namelist() != list(files) or any(z.read(n) != b for n, b in files.items()):
                raise ValueError("Archive validation failed")
        digest = hashlib.sha256(staged.read_bytes()).hexdigest()
        with check.open("x", encoding="ascii", newline="\n") as f:
            f.write(f"{digest}  {archive.name}\n")
        staged.rename(archive)
    return archive


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tag")
    args = parser.parse_args()
    print(build(args.output, args.tag))
