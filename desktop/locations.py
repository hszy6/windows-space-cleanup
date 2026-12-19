"""Allowlisted, user-scoped storage settings. A request can select IDs, never keys or files."""

import ctypes
import hashlib
import json
import os
import re
import tempfile
import uuid
import winreg
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import escape

import adapters
import audit
import cleanup
import migration as mg
import preferences
import staging
from migration import require

ENV_KEY = "Environment"
MEDIA = {
    "pictures": ("Pictures", "33E28130-4E1E-4676-835A-98395C3BC3BB"),
    "music": ("Music", "4BD8D571-6D19-48D3-BE97-422220080E43"),
    "videos": ("Videos", "18989B1D-99B5-455B-841C-AB7C74E4DDFC"),
}
BROWSERS = {
    "chrome": ("Chrome", "Google/Chrome", r"Software\Policies\Google\Chrome", "chrome.exe"),
    "edge": ("Edge", "Microsoft/Edge", r"Software\Policies\Microsoft\Edge", "msedge.exe"),
}
# Only relocatable cache/model directories. Never redirect a whole account, runtime or token store.
TOOLS = {
    "pip": ("pip", "PIP_CACHE_DIR", "pip/Cache", "pip", ("pip.exe", "pip3.exe")),
    "uv": ("uv", "UV_CACHE_DIR", "uv/cache", "uv", ("uv.exe", "uvx.exe")),
    "npm": ("npm", "npm_config_cache", "npm-cache", "npm", ("node.exe",)),
    "go": ("Go", "GOCACHE", "go-build", "Go", ("go.exe",)),
    "gradle": (
        "Gradle",
        "GRADLE_USER_HOME",
        "~/.gradle",
        "Gradle",
        ("java.exe", "javaw.exe", "gradle.exe"),
    ),
    "nuget": (
        "NuGet",
        "NUGET_PACKAGES",
        "~/.nuget/packages",
        "NuGet",
        ("dotnet.exe", "devenv.exe", "nuget.exe"),
    ),
    "ollama": (
        "Ollama",
        "OLLAMA_MODELS",
        "~/.ollama/models",
        "Ollama",
        ("ollama.exe", "ollama app.exe"),
    ),
    "hf": (
        "Hugging Face",
        "HF_HUB_CACHE",
        "~/.cache/huggingface/hub",
        "HuggingFace",
        ("hf.exe", "huggingface-cli.exe"),
    ),
}
IDEPATTERN = (
    r"(?:PyCharm|IntelliJIdea|IdeaIC|WebStorm|CLion|GoLand|Rider|RubyMine|PhpStorm)[a-z]*[0-9].*"
)
IDE_FIELD = re.compile(r'(<option\s+name="defaultProjectDirectory"\s+value=")([^"]*)("\s*/>)')


def reg_value(hive, subkey, name):
    try:
        with winreg.OpenKey(hive, subkey) as key:
            return list(winreg.QueryValueEx(key, name))
    except FileNotFoundError:
        return None


def persist_env(name, value):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ENV_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if value is None:
            winreg.DeleteValue(key, name)
        else:
            require(
                type(value) is list
                and len(value) == 2
                and value[1] in (winreg.REG_SZ, winreg.REG_EXPAND_SZ),
                "Unsupported environment type",
            )
            winreg.SetValueEx(key, name, 0, value[1], value[0])


def broadcast():
    return bool(
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "Environment", 0x02, 1000, None)
    )


def known_folder(key):
    uid = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(MEDIA[key][1]).bytes_le)
    result = ctypes.c_wchar_p()
    try:
        require(
            ctypes.windll.shell32.SHGetKnownFolderPath(
                ctypes.byref(uid), 0, None, ctypes.byref(result)
            )
            == 0,
            "Windows folder unavailable",
        )
        return local_path(result.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(result)


def set_known_folder(guid, path):
    uid = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(guid).bytes_le)
    require(
        ctypes.windll.shell32.SHSetKnownFolderPath(ctypes.byref(uid), 0, None, str(path)) == 0,
        "Windows rejected the folder location",
    )


def set_downloads(path):
    set_known_folder("374de290-123f-4565-9164-39c4925e467b", path)


def plain_path(p):
    """Check each existing ancestor before touching a possibly missing child."""
    mg.validate_name(p)
    require(not preferences.protected(p), "Protected location")
    for part in (*reversed(p.parents), p):
        if not mg.present(part):
            return False
        require(
            not part.lstat().st_file_attributes & (audit.BLOCK | 0x4000),
            "Linked, offline or encrypted path",
        )
    return True


def local_path(text):
    require(
        isinstance(text, str)
        and len(text) > 3
        and text[1:3] in (":\\", ":/")
        and not any(
            part in ("", ".", "..") for part in text[3:].replace("/", "\\").rstrip("\\").split("\\")
        )
        and not any(
            ord(c) < 32 or c in "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
            for c in text
        ),
        "Invalid path",
    )
    p = preferences.valid_path(text)
    mg.validate_name(p)
    return p


def load_file(p):
    require(plain_path(p) and p.is_file(), "Missing configuration")
    st = p.stat()
    require(
        st.st_nlink == 1
        and st.st_size <= 8 * 1024**2
        and not st.st_file_attributes & 1
        and not mg.streams(p),
        "Unsafe settings file",
    )
    with p.open("rb") as f:
        b = f.read(8 * 1024**2 + 1)
    require(len(b) <= 8 * 1024**2, "Settings file too large")
    return b.decode("utf-8-sig"), mg.signature(
        [mg.file_id(p), st.st_mtime_ns, hashlib.sha256(b).hexdigest()]
    )


def decode_profile(text):
    obj = json.loads(text, object_pairs_hook=preferences.unique)
    require(
        isinstance(obj, dict) and type(obj.get("download", {})) is dict,
        "Unsupported browser profile",
    )
    section = obj.get("download", {})
    require(
        "default_directory" not in section or isinstance(section["default_directory"], str),
        "Invalid preference",
    )
    return obj


def project_value(text):
    require("<!" not in text and len(IDE_FIELD.findall(text)) == 1, "Unknown project field")
    try:
        values = [
            e.get("value")
            for e in ElementTree.fromstring(text).iter("option")
            if e.get("name") == "defaultProjectDirectory"
        ]
    except ElementTree.ParseError as exc:
        raise ValueError("Unsupported project settings") from exc
    require(len(values) == 1 and values[0], "Unknown project preference")
    return values[0]


def replace_config(p, expected, content):
    # ReplaceFile preserves the file's DACL. The old field is in the durable batch journal.
    require(plain_path(p) and staging.unlocked(p), "Settings in use")
    with tempfile.TemporaryDirectory(dir=p.parent) as folder:
        new = Path(folder) / "preferences"
        with new.open("xb") as f:
            f.write(content.encode("utf8"))
            f.flush()
            os.fsync(f.fileno())
        require(load_file(p)[1] == expected, "Settings changed")
        if not ctypes.windll.kernel32.ReplaceFileW(str(p), str(new), None, 0, None, None):
            raise ctypes.WinError()


@dataclass(frozen=True)
class Binding:
    key: str
    app: str
    group: str
    field: str
    leaf: str = ""
    processes: tuple = ()
    file: Path | None = None
    default: Path | None = None
    policy: str = ""

    def idle(self, cache=None):
        if self.policy:
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                for branch in (self.policy, self.policy + r"\Recommended"):
                    for name in ("DownloadDirectory", "DefaultDownloadDirectory"):
                        require(reg_value(hive, branch, name) is None, "Managed browser")
        require(not any(cleanup.running(p, cache) for p in self.processes), "Close app")
        if self.file:
            require(staging.unlocked(self.file), "Settings in use")

    def read(self):
        if self.file:
            text, stamp = load_file(self.file)
            if self.group == "projects":
                return project_value(text), stamp
            data = decode_profile(text)
            return [data.get("download", {}).get("default_directory"), "download" in data], stamp
        if self.key == "downloads":
            return str(staging.downloads()), None
        if self.key in MEDIA:
            return str(known_folder(self.key)), None
        val = reg_value(winreg.HKEY_CURRENT_USER, ENV_KEY, self.field)
        require(
            val is None or val[1] in (winreg.REG_SZ, winreg.REG_EXPAND_SZ),
            "Unsupported storage setting",
        )
        return val, None

    def value(self, path):
        if self.file:
            return str(path).replace("\\", "/") if self.group == "projects" else [str(path), True]
        if self.key == "downloads" or self.key in MEDIA:
            return str(path)
        return [str(path), winreg.REG_SZ]

    def current(self, raw):
        if self.group == "projects":
            return local_path(raw.replace("$USER_HOME$", str(Path.home())))
        if self.key == "downloads" or self.key in MEDIA:
            return local_path(raw)
        if self.file:
            return local_path(raw[0]) if raw[0] else staging.downloads()
        if raw is None:
            return self.default
        return local_path(os.path.expandvars(raw[0]) if raw[1] == winreg.REG_EXPAND_SZ else raw[0])

    def write(self, before, after, stamp):
        self.idle()
        require(self.read() == (before, stamp), "Setting changed before switch")
        if self.file:
            text, actual = load_file(self.file)
            require(actual == stamp, "Profile changed")
            if self.group == "projects":
                encoded = escape(after, {'"': "&quot;"})
                result = IDE_FIELD.sub(lambda m: m[1] + encoded + m[3], text)
                require(project_value(result) == after, "Project preference not round-trippable")
            else:
                data = decode_profile(text)
                section = data.setdefault("download", {})
                if after[0] is None:
                    section.pop("default_directory", None)
                    if not section and not after[1]:
                        data.pop("download")
                else:
                    section["default_directory"] = after[0]
                result = json.dumps(
                    data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
                )
                require(decode_profile(result) == data, "Profile validation failed")
            replace_config(self.file, stamp, result)
        elif self.key == "downloads":
            set_downloads(local_path(after))
        elif self.key in MEDIA:
            set_known_folder(MEDIA[self.key][1], local_path(after))
        else:
            persist_env(self.field, after)
        require(self.read()[0] == after, "Settings readback failed")


def discover(exclude):
    home = Path.home()
    local = Path(os.environ["LOCALAPPDATA"])
    roaming = Path(os.environ["APPDATA"])
    yield Binding("downloads", "Windows", "downloads", "Downloads")
    for key, (name, _) in MEDIA.items():
        yield Binding(key, "Windows · " + name, key, name)
    for key, (name, env, base, leaf, processes) in TOOLS.items():
        path = home / base[2:] if base.startswith("~/") else local / base
        if key == "hf" and os.getenv("HF_HOME"):
            path = Path(os.environ["HF_HOME"]) / "hub"
        # A process-only override is not a persistent user setting. Detect it as a source,
        # but never trust inherited values to prove a successful registry change.
        if os.getenv(env):
            path = Path(os.environ[env])
        try:
            exists = reg_value(winreg.HKEY_CURRENT_USER, ENV_KEY, env) is not None or (
                not preferences.excluded(path, exclude) and plain_path(path)
            )
        except (OSError, ValueError):
            exists = True
        if exists:
            yield Binding(
                key,
                name,
                "models" if key in ("ollama", "hf") else "cache",
                env,
                leaf,
                processes,
                default=path,
            )
    for key, (name, base, policy, proc) in BROWSERS.items():
        parent = local / base / "User Data"
        if preferences.excluded(parent, exclude):
            continue
        for profile in adapters.children(parent, r"Default|Profile [0-9]+"):
            f = profile / "Preferences"
            if not preferences.excluded(f, exclude):
                yield Binding(
                    key + "-" + profile.name,
                    name + " · " + profile.name,
                    "downloads",
                    "download.default_directory",
                    processes=(proc,),
                    file=f,
                    policy=policy,
                )
    parent = roaming / "JetBrains"
    if not preferences.excluded(parent, exclude):
        for ide in adapters.children(parent, IDEPATTERN):
            for name in ("recentProjects.xml", "other.xml", "ide.general.xml"):
                f = ide / "options" / name
                try:
                    if preferences.excluded(f, exclude) or not plain_path(f):
                        continue
                    project_value(load_file(f)[0])
                except (OSError, ValueError):
                    continue
                yield Binding(
                    "ide-" + mg.signature(str(f))[:16],
                    ide.name,
                    "projects",
                    "defaultProjectDirectory",
                    processes=(
                        "idea64.exe",
                        "pycharm64.exe",
                        "webstorm64.exe",
                        "clion64.exe",
                        "goland64.exe",
                        "rider64.exe",
                        "phpstorm64.exe",
                        "rubymine64.exe",
                    ),
                    file=f,
                )
