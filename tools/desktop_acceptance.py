"""Client-only preflight and regression evidence. No task registration or uploads."""

import argparse
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
# Embedded CPython and -I omit the directory of the entrypoint.
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "scripts")]
import audit  # noqa: E402
import migration  # noqa: E402
import monitoring  # noqa: E402
import package_skill  # noqa: E402
import soak  # noqa: E402
from check_bundle import check  # noqa: E402


def preview():
    result = monitoring.schedule(
        SimpleNamespace(operation="preview", config=None, at="16:28", backup_reminder=False)
    )
    # Only parse Task Scheduler's in-memory preview for our fixed test configuration.
    xml = result["xml"]
    if len(xml) > 65536 or "<!" in xml or "\x00" in xml:
        raise ValueError("Unexpected scheduler markup")
    root = ElementTree.fromstring(xml)  # noqa: S314
    actions = root.findall(".//{*}Actions/*")
    if (
        result["status"] != "preview"
        or len(actions) != 1
        or not actions[0].tag.endswith("}Exec")
        or root.findtext(".//{*}RunLevel") != "LeastPrivilege"
        or root.findtext(".//{*}LogonType") != "InteractiveToken"
        or root.findtext(".//{*}DaysInterval") != "1"
        or not root.findtext(".//{*}Arguments", "").endswith(" monitor run")
    ):
        raise ValueError("Unexpected scheduled action")


def run(target, client):
    env = soak.desktop()
    if env["client"] != client:
        raise ValueError("Desktop version mismatch")
    temp = Path(tempfile.gettempdir())
    if not audit.plain(target) or not target.is_dir() or target.drive.upper() == temp.drive.upper():
        raise ValueError("Specify an existing plain NTFS folder on a second volume")
    for path in (temp, target):
        migration.volume(path)
    preview()
    with patch.dict(os.environ, WSC_TEST_TARGET=str(target)):
        # Cross-volume decorators are evaluated at import, so load in this context.
        suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
        result = unittest.TextTestRunner().run(suite)
    if not result.wasSuccessful() or result.skipped or not result.testsRun:
        raise ValueError("Missing or unsuccessful desktop regression tests")
    with tempfile.TemporaryDirectory(dir=target) as scratch:
        archive = package_skill.build(Path(scratch))
        check(Path(scratch))
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    return dict(
        **env,
        tests=result.testsRun,
        skipped=0,
        version=package_skill.version(),
        archive_sha256=digest,
        scheduler="preview",
        cross_volume=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--client", required=True, type=int, choices=(10, 11))
    args = parser.parse_args()
    print(json.dumps(run(args.target, args.client)))
