"""Build an x64 desktop preview independently of the CLI/Skill release."""

import argparse
import base64
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import urllib.request
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from setup_skill import FILES  # noqa: E402

CSC = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
VERSION = (HERE / "VERSION").read_text(encoding="ascii").strip()
if not re.fullmatch(r"0\.\d+\.\d+-preview\.\d+", VERSION):
    raise ValueError("Invalid Desktop preview version")
ASSEMBLY = VERSION.split("-")[0] + "." + VERSION.split(".")[-1]
PREVIEW = ASSEMBLY.split(".")[1]
if ASSEMBLY.split(".")[2] != "0":
    PREVIEW += "." + ASSEMBLY.split(".")[2]
NAME = f"SpaceCleanup-Desktop-Preview{PREVIEW}-x64"
RUNTIME = (
    "https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip",
    "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964",
)
WEB = (
    "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.3537.50/"
    "microsoft.web.webview2.1.0.3537.50.nupkg",
    "5ea526bbd728adda0da4d31219267e96460494a427e4894c4e09d9f320f4b9aa",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dependency(cache, spec):
    url, expected = spec
    path = cache / url.rsplit("/", 1)[1]
    if not path.exists():
        with urllib.request.urlopen(url, timeout=90) as source:
            data = source.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Downloaded package changed")
        with path.open("xb") as output:
            output.write(data)
    if digest(path) != expected:
        raise ValueError("Unexpected dependency hash: " + path.name)
    return path


def runtime(cache, dest):
    folder = dest / "runtime"
    folder.mkdir()
    with ZipFile(dependency(cache, RUNTIME)) as archive:
        for name in archive.namelist():
            if Path(name).name != name:
                raise ValueError("Unexpected runtime layout")
            (folder / name).write_bytes(archive.read(name))
    with ZipFile(dependency(cache, WEB)) as archive:
        for name in (
            "lib/net462/Microsoft.Web.WebView2.Core.dll",
            "lib/net462/Microsoft.Web.WebView2.WinForms.dll",
            "runtimes/win-x64/native/WebView2Loader.dll",
            "LICENSE.txt",
            "NOTICE.txt",
        ):
            target = Path(name).name if name.endswith(".dll") else "WebView2-" + name
            (dest / target).write_bytes(archive.read(name))


def document():
    template = (HERE / "index.html").read_text(encoding="utf-8")
    script = (
        (HERE / "guide.js").read_text(encoding="utf-8")
        + "\n"
        + (HERE / "goal.js").read_text(encoding="utf-8")
        + "\n"
        + (HERE / "organize.js").read_text(encoding="utf-8")
        + "\n"
        + (HERE / "preferences.js").read_text(encoding="utf-8")
        + "\n"
        + (HERE / "dashboard.js").read_text(encoding="utf-8")
        + "\n"
        + (HERE / "app.js").read_text(encoding="utf-8")
    )
    style = (
        (HERE / "style.css").read_text(encoding="utf-8")
        + "\n"
        + (HERE / "goal.css").read_text(encoding="utf-8")
        + "\n"
        + (HERE / "organize.css").read_text(encoding="utf-8")
    )
    script = script.replace("PREVIEW_NUMBER", PREVIEW)
    key = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    return (
        template.replace("APP_HASH", key)
        .replace("/* APP_CODE */", script)
        .replace("/* APP_STYLE */", style)
    )


def icon(path):
    # Original layered-drive mark in a 64px Windows icon.
    pixels = bytearray()
    for y in reversed(range(64)):
        for x in range(64):
            a, b = abs(x - 31.5), y
            color = (38, 102, 237, 255)
            if max(0, a - 13) ** 2 + max(0, abs(b - 31.5) - 13) ** 2 > 18.5**2:
                color = (0, 0, 0, 0)
            for center, ink in (
                (41, (134, 230, 212, 255)),
                (31, (198, 219, 255, 255)),
                (21, (255, 255, 255, 255)),
            ):
                if a / 2 + abs(b - center) < 11.5:
                    color = ink
                elif a / 2 + abs(b - center) < 16 and a < 23 and color[3]:
                    color = (38, 102, 237, 255)
            r, g, blue, alpha = color
            pixels.extend((blue, g, r, alpha))
    dib = (
        struct.pack("<IIIHH6I", 40, 64, 128, 1, 32, 0, len(pixels), 0, 0, 0, 0)
        + pixels
        + bytes(512)
    )
    path.write_bytes(struct.pack("<HHHBBBBHHII", 0, 1, 1, 64, 64, 0, 0, 1, 32, len(dib), 22) + dib)


def compile_exe(src, exe, ico, resources, refs):
    subprocess.run(
        [
            str(CSC),
            "/nologo",
            "/platform:x64",
            "/target:winexe",
            "/optimize+",
            "/codepage:65001",
            "/win32manifest:" + str(HERE / "app.manifest"),
            "/win32icon:" + str(ico),
            "/out:" + str(exe),
            *["/r:" + str(r) for r in refs],
            *["/resource:" + str(p) + "," + n for n, p in resources.items()],
            str(src),
        ],
        check=True,
        timeout=90,
        cwd=HERE,
    )


def build(folder, cache):
    folder.mkdir(parents=True)
    cache.mkdir(parents=True, exist_ok=True)
    app = folder / "portable"
    app.mkdir()
    runtime(cache, app)
    (app / "VERSION").write_text(VERSION + "\n", encoding="ascii")
    for name in [n for n in FILES if n.startswith("scripts/")] + [
        "NOTICE.md",
        "SECURITY.md",
        "desktop/engine.py",
        "desktop/guard.py",
        "desktop/standard.py",
        "desktop/storage_plan.py",
        "desktop/locations.py",
        "desktop/organize.py",
        "desktop/originals.py",
        "desktop/personal.py",
        "desktop/workapps.py",
        "desktop/virtual.py",
        "desktop/README.md",
    ]:
        src = ROOT / name
        if src.resolve() != src:
            raise ValueError("Redirected input")
        (app / name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(src, app / name)
    html = folder / "app.html"
    html.write_bytes(document().encode("utf-8"))
    ico = folder / "app.ico"
    icon(ico)
    host = folder / "Host.cs"
    host.write_bytes(
        (HERE / "Host.cs").read_bytes().replace(b"ASSEMBLY_VERSION", ASSEMBLY.encode())
    )
    compile_exe(
        host,
        app / "SpaceCleanup.exe",
        ico,
        {"app.html": html},
        ["System.Web.Extensions.dll", *app.glob("Microsoft.Web.WebView2.*.dll")],
    )
    bundle = folder / (NAME + ".zip")
    with ZipFile(bundle, "x", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for file in sorted(app.rglob("*")):
            if file.is_file():
                archive.write(file, file.relative_to(app).as_posix())
    setup = folder / "Setup.cs"
    setup.write_bytes(
        (HERE / "Setup.cs")
        .read_text(encoding="utf8")
        .replace("ASSEMBLY_VERSION", ASSEMBLY)
        .replace("PREVIEW_NUMBER", PREVIEW)
        .replace("ARCHIVE_DIGEST", digest(bundle).upper())
        .encode()
    )
    wizard = folder / (NAME + "-Setup.exe")
    compile_exe(
        setup,
        wizard,
        ico,
        {"app.zip": bundle},
        ["System.IO.Compression.dll", "Microsoft.CSharp.dll"],
    )
    (folder / "SHA256SUMS.txt").write_text(
        "".join(f"{digest(p)}  {p.name}\n" for p in [wizard, bundle]), encoding="ascii"
    )
    print(wizard)
    print(bundle)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    build(args.output.resolve(), args.cache.resolve())
