"""User preferences. No command strings, arbitrary cleanup roots or approval bypasses."""

import json
import os
from pathlib import Path

from audit import fixed, plain

LIMITS = {
    "quarantine_warn_mib": (1, 1048576, 5120),
    "quarantine_review_days": (1, 3650, 30),
    "retention_days": (30, 3650, 30),
    "stale_days": (1, 3650, 90),
    "warn_free": (1, 50, 10),
    "days": (1, 90, 30),
    "min_mib": (1, 1048576, 1),
    "top": (1, 100, 15),
}
ROOTS = {"projects", "exclude"}
SECRET_NAMES = {
    ".ssh",
    ".gnupg",
    ".aws",
    ".azure",
    ".kube",
    ".git",
    ".password-store",
    "credentials",
    "secrets",
    "vault",
    "keychains",
    "system volume information",
    "$recycle.bin",
}


def default_path():
    return Path(os.environ["LOCALAPPDATA"]) / "WindowsSpaceCleanup" / "settings.json"


def defaults():
    return {
        **{key: spec[2] for key, spec in LIMITS.items()},
        "projects": [],
        "exclude": [],
        "quarantine_dir": str(default_path().parent.parent / "WindowsSpaceCleanup-Quarantine"),
    }


def valid_path(value):
    if not isinstance(value, str):
        raise ValueError("Paths must be strings")
    p = Path(value)
    if (
        not fixed(p)
        or p == Path(p.anchor)
        or any(
            part.endswith((" ", ".")) or any(c in part for c in ':*?"<>|') for part in p.parts[1:]
        )
    ):
        raise ValueError("Choose an absolute local folder on an available fixed drive")
    return p


def parse(raw):
    cfg = defaults()
    if not isinstance(raw, dict) or raw.keys() - cfg.keys():
        raise ValueError("Unknown or invalid settings. See docs/preferences.md")
    for key, value in raw.items():
        if key in LIMITS:
            lo, hi, _ = LIMITS[key]
            if type(value) is not int or not lo <= value <= hi:
                raise ValueError(f"{key} must be an integer between {lo} and {hi}")
        elif key in ROOTS:
            if not isinstance(value, list):
                raise ValueError(f"{key} must be a list")
            value = [str(valid_path(p)) for p in value]
        else:
            value = str(valid_path(value))
        cfg[key] = value
    return cfg


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate preference: " + key)
        result[key] = value
    return result


def load(path=None, init=False):
    target = Path(path).absolute() if path else default_path()
    if not fixed(target) or target.suffix.lower() != ".json" or ":" in str(target)[2:]:
        raise ValueError("Settings must be a local .json file")
    if init:
        if path is None and not target.parent.exists() and plain(target.parent.parent):
            target.parent.mkdir()
        if not plain(target.parent):
            raise ValueError("Settings parent must be a regular folder")
        with target.open("x", encoding="utf8") as f:
            json.dump(defaults(), f, ensure_ascii=False, indent=2)
    try:
        target.lstat()
    except FileNotFoundError:
        if path is None:
            return defaults()
        raise
    if not plain(target) or not target.is_file() or target.stat().st_size > 65536:
        raise ValueError("Invalid settings file")
    return parse(json.loads(target.read_text(encoding="utf-8-sig"), object_pairs_hook=unique))


def excluded(path, roots, overlap=False):
    path = Path(path)
    return any(path.is_relative_to(p) or (overlap and Path(p).is_relative_to(path)) for p in roots)


def protected(path):
    return any(part.casefold() in SECRET_NAMES for part in path.parts) or any(
        path.is_relative_to(Path(os.environ[k]))
        for k in ("SystemRoot", "ProgramData", "ProgramFiles", "ProgramFiles(x86)")
        if os.getenv(k)
    )
