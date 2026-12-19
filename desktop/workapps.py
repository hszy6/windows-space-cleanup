"""Project and creative locations. Only discovered IDs can be selected by the UI."""

import configparser
import json
import os
import re
from pathlib import Path

import adapters
import locations
import migration as mg
import personal
import preferences
import staging
from locations import local_path, plain_path
from migration import require

CLONE = "git.defaultCloneDirectory"
EDITORS = (("Code", "VS Code"), ("Cursor", "Cursor"))
PROJECTS = {
    "source/repos": "Visual Studio",
    "Documents/Visual Studio 2022/Projects": "Visual Studio",
    "Documents/Visual Studio 2026/Projects": "Visual Studio",
    "IdeaProjects": "IntelliJ IDEA",
    "PycharmProjects": "PyCharm",
    "WebstormProjects": "WebStorm",
    "AndroidStudioProjects": "Android Studio",
    "Projects": "Projects",
    "Documents/Projects": "Projects",
}
IDLE = (
    "devenv.exe",
    "idea64.exe",
    "pycharm64.exe",
    "webstorm64.exe",
    "studio64.exe",
    "Code.exe",
    "Cursor.exe",
    "git.exe",
    "MSBuild.exe",
)
PREMIERE = ("Documents/Premiere Projects", "Documents/Premiere Pro", "Videos/Premiere Projects")
DRAFTS = {"JianyingPro": "剪映", "CapCut": "CapCut"}
TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|//[^\r\n]*|/\*[\s\S]*?\*/')
TRAILING = re.compile(r'"(?:[^"\\]|\\.)*"|,(?=\s*[}\]])')
WHITESPACE = re.compile(r"\s*")
SKIP = (OSError, ValueError, RecursionError, configparser.Error)


def clone_field(text, replace=False, value=None):
    """Use a same-length JSONC view to locate only the top-level Git setting."""
    clean = TOKEN.sub(lambda m: m[0] if m[0][0] == '"' else " " * len(m[0]), text)
    masked = TRAILING.sub(lambda m: " " if m[0] == "," else m[0], clean)
    decoder = json.JSONDecoder(object_pairs_hook=preferences.unique)
    data = decoder.decode(masked)
    require(type(data) is dict, "Invalid editor settings")
    start = masked.index("{") + 1
    if CLONE not in data:
        if not replace:
            return None
        require(isinstance(value, str), "No editor path to restore")
        entry = json.dumps(CLONE) + ":" + json.dumps(value, ensure_ascii=False)
        return text[:start] + entry + ("," if data else "") + text[start:]
    require(type(data[CLONE]) is str and data[CLONE], "Custom clone setting")
    if not replace:
        return data[CLONE]
    pos = start
    for _ in data:
        key_start = WHITESPACE.match(masked, pos).end()
        key, end = decoder.raw_decode(masked, key_start)
        pos = masked.index(":", end) + 1
        pos = WHITESPACE.match(masked, pos).end()
        _, end = decoder.raw_decode(masked, pos)
        comma = WHITESPACE.match(clean, end).end()
        if key == CLONE:
            if value is not None:
                return text[:pos] + json.dumps(value, ensure_ascii=False) + text[end:]
            # We only remove a field that this app inserted. Keep adjacent comments.
            if text[comma] == ",":
                return text[:key_start] + text[end:comma] + text[comma + 1 :]
            if key_start > start and masked[:key_start].rstrip().endswith(","):
                last = masked.rindex(",", start, key_start)
                return text[:last] + text[last + 1 : key_start] + text[end:]
            return text[:key_start] + text[end:]
        pos = comma + 1
    raise ValueError("Unknown editor layout")


def obs_field(text, replace=False, value=None, *, identity=False):
    config = configparser.ConfigParser(interpolation=None, strict=True)
    config.optionxform = str
    try:
        config.read_string(text)
        mode = config.get("Output", "Mode").casefold()
        if mode == "simple":
            section, key = "SimpleOutput", "FilePath"
        elif mode == "advanced":
            section, key = "AdvOut", "RecFilePath"
            kind = config.get(section, "RecType", fallback="Standard").casefold()
            if kind == "ffmpeg":
                require(config.getboolean(section, "FFOutputToFile"), "Streaming profile")
                key = "FFFilePath"
            else:
                require(kind == "standard", "Unsupported recording mode")
        else:
            raise ValueError("Unknown OBS mode")
        old = config.get(section, key)
    except configparser.Error as exc:
        raise ValueError("Unknown OBS profile") from exc
    require(old and "\n" not in old, "Invalid recording folder")
    region = re.search(r"(?ms)^\[" + section + r"\][ \t]*\r?\n(.*?)(?=^\[|\Z)", text)
    require(region, "Unknown OBS layout")
    match = re.search(r"(?m)^" + key + r"[ \t]*=[ \t]*(.*?)[ \t]*\r?$", region[1])
    require(match and match[1] == old, "Unverified OBS field")
    if identity:
        return section + "." + key
    if not replace:
        return old
    require(isinstance(value, str), "Recording path required")
    return text[: region.start(1) + match.start(1)] + value + text[region.start(1) + match.end(1) :]


class Setting(locations.Binding):
    def parse(self, text, *args):
        return (clone_field if self.field == CLONE else obs_field)(text, *args)

    def read(self):
        text, stamp = locations.load_file(self.file)
        return self.parse(text), stamp

    def current(self, raw):
        # An absent key has no verified source folder. Use home only as a local identity anchor.
        if raw is None and self.field == CLONE:
            return Path.home()
        require(isinstance(raw, str), "Unexpected path")
        return local_path(raw.replace("${userHome}", str(Path.home())))

    def value(self, path):
        return str(path) if self.field == CLONE else path.as_posix()

    def write(self, before, after, stamp):
        self.idle()
        text, current = locations.load_file(self.file)
        require(current == stamp and self.parse(text) == before, "Profile changed")
        result = self.parse(text, True, after)
        require(self.parse(result) == after, "Could not verify setting")
        if self.file.read_bytes().startswith(b"\xef\xbb\xbf"):
            result = "\ufeff" + result
        locations.replace_config(self.file, stamp, result)
        require(self.read()[0] == after, "Setting not saved")


def present(p, avoid, folder=True):
    try:
        return (
            not preferences.excluded(p, avoid)
            and plain_path(p)
            and (p.is_dir() if folder else p.is_file())
        )
    except SKIP:
        return False


def settings(avoid):
    roaming = Path(os.environ["APPDATA"])
    for brand, app in EDITORS:
        file = roaming / brand / "User/settings.json"
        if present(file, avoid, False):
            yield Setting(
                "clone-" + brand.lower(),
                app,
                "projects",
                CLONE,
                processes=(brand + ".exe",),
                file=file,
            )
    profiles = roaming / "obs-studio/basic/profiles"
    if present(profiles, avoid):
        for profile in adapters.children(profiles, ".+"):
            file = profile / "basic.ini"
            if present(file, avoid, False):
                try:
                    mode = obs_field(locations.load_file(file)[0], identity=True)
                except SKIP:
                    mode = "unknown"
                yield Setting(
                    "obs-" + mg.signature([str(file), mode])[:16],
                    "OBS · " + profile.name,
                    "creative",
                    "Recording",
                    "OBS",
                    ("obs64.exe", "obs32.exe"),
                    file,
                )


def marker(folder):
    for p in folder.iterdir():
        if p.name.lower() in staging.MARKERS or p.suffix.lower() in {
            ".sln",
            ".slnx",
            ".csproj",
            ".iml",
            ".code-workspace",
        }:
            return True
    return False


def project_folders(avoid):
    # Scan only immediate children. Include a switched path and a missing path during recovery.
    for base, app in {**PROJECTS, **dict.fromkeys(PREMIERE, "Premiere Pro")}.items():
        creative = base in PREMIERE
        root = Path.home() / base
        if not present(root, avoid):
            continue
        try:
            names = {
                p.name.removesuffix(".wsc-original")
                for p in root.iterdir()
                if not p.name.endswith((".wsc-pending", ".wsc-restored"))
            }
        except OSError:
            continue
        for name in sorted(names):
            folder = root / name
            try:
                if not name or preferences.excluded(folder, avoid, True):
                    continue
                local_path(str(folder))
                old = folder.with_name(folder.name + ".wsc-original")
                if not mg.present(old):
                    if not present(folder, avoid):
                        continue
                    if creative:
                        if not any(
                            present(f, avoid, False) and f.stat().st_size
                            for f in folder.glob("*.prproj")
                        ):
                            continue
                    elif not marker(folder):
                        continue
                yield personal.PersonalFolder(
                    "project-" + mg.signature(str(folder))[:16],
                    app + " · " + name,
                    "creative" if creative else "projects",
                    "PremiereProject" if creative else "ExistingProject",
                    str(Path("Premiere") / name) if creative else name,
                    ("Adobe Premiere Pro.exe", "Adobe Media Encoder.exe", "AfterFX.exe")
                    if creative
                    else IDLE,
                    default=folder,
                )
            except SKIP:
                continue


def creative_folders(avoid):
    for brand, app in DRAFTS.items():
        folder = Path(os.environ["LOCALAPPDATA"]) / brand / "User Data/Projects/com.lveditor.draft"
        try:
            if preferences.excluded(folder, avoid, True) or not plain_path(folder.parent):
                continue
            if not (
                mg.present(folder) or mg.present(folder.with_name(folder.name + ".wsc-original"))
            ):
                continue
            yield personal.PersonalFolder(
                "draft-" + brand.lower(),
                app,
                "creative",
                "Drafts",
                brand,
                (brand + ".exe", brand + "Helper.exe", "VECreator.exe"),
                default=folder,
            )
        except SKIP:
            continue


def identified_drafts(root):
    return any(
        present(folder / name, (), False)
        for folder in adapters.children(root, ".+")
        for name in ("draft_content.json", "draft_info.json")
    )


def hints(avoid, rules):
    docs = personal.documents()
    local = Path(os.environ["LOCALAPPDATA"])
    roaming = Path(os.environ["APPDATA"])
    if present(local / "Microsoft/VisualStudio", avoid) or present(
        Path.home() / "source/repos", avoid
    ):
        yield dict(kind="visualstudio", app="Visual Studio", path=rules["projects"])
    for base in (
        docs / "Adobe/Premiere Pro",
        roaming / "Adobe/Premiere Pro",
        *(Path.home() / p for p in PREMIERE),
    ):
        if present(base, avoid):
            target = Path(rules["creative"]) / "Premiere"
            found = False
            if present(target, avoid):
                try:
                    found = any(
                        present(file, avoid, False) and file.stat().st_size
                        for folder in (target, *adapters.children(target, ".+"))
                        if not preferences.excluded(folder, avoid)
                        for file in folder.glob("*.prproj")
                    )
                except OSError:
                    pass
            yield dict(kind="premiere", app="Premiere Pro", path=str(target), found=found)
            break
