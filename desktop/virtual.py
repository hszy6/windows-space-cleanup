"""Offline Windows disk safeguards. Only WSL itself can move a distribution."""

import ctypes
import json
import os
import re
import subprocess
import uuid
import winreg
from pathlib import Path

import cleanup
import locations
import migration as mg
import preferences
import staging
from locations import local_path, plain_path
from migration import require

LXSS = r"Software\Microsoft\Windows\CurrentVersion\Lxss"
DOCKER = ("Docker Desktop.exe", "com.docker.backend.exe", "dockerd.exe", "com.docker.proxy.exe")
ERRORS = (OSError, ValueError, subprocess.SubprocessError, RecursionError)
DISKS = ("docker_data.vhdx", "DockerDesktop.vhdx")
# VIRTUAL_STORAGE_TYPE_DEVICE_VHDX and VIRTUAL_STORAGE_TYPE_VENDOR_MICROSOFT.
VHDX = (3).to_bytes(4, "little") + uuid.UUID("ec984aec-a0f9-47e9-901f-71415a66345b").bytes_le


def validate_container(path):
    """Read provider metadata without attaching a disk or following a differencing parent."""
    api = ctypes.WinDLL("virtdisk")
    handle = ctypes.c_void_p()
    # OPEN_VIRTUAL_DISK_PARAMETERS v2, GetInfoOnly, ReadOnly, zero ResiliencyGuid.
    params = (ctypes.c_uint32 * 7)(2, 1, 1)
    rc = api.OpenVirtualDisk(
        ctypes.create_string_buffer(VHDX), str(path), 0, 1, params, ctypes.byref(handle)
    )
    require(rc == 0, "Windows cannot read the virtual disk")
    try:
        # GET_VIRTUAL_DISK_INFO_PROVIDER_SUBTYPE (union at offset 8).
        info = (ctypes.c_uint64 * 8)(7)
        length = ctypes.c_uint32(ctypes.sizeof(info))
        rc = api.GetVirtualDiskInformation(handle, ctypes.byref(length), info, None)
        require(rc == 0 and info[1] in (2, 3), "A standalone fixed or dynamic VHDX is required")
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def registrations():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LXSS) as root:
            for index in range(winreg.QueryInfoKey(root)[0]):
                try:
                    uid = winreg.EnumKey(root, index)
                    with winreg.OpenKey(root, uid) as key:
                        name = winreg.QueryValueEx(key, "DistributionName")[0]
                        version = winreg.QueryValueEx(key, "Version")[0]
                        base = winreg.QueryValueEx(key, "BasePath")[0]
                        if not isinstance(name, str) or not isinstance(base, str):
                            continue
                        path = local_path(base.removeprefix("\\\\?\\"))
                        yield uid, name, version, path
                except ERRORS:
                    continue
    except OSError:
        return


def wsl(*args, moving=False):
    system = ctypes.create_unicode_buffer(32768)
    require(
        ctypes.windll.kernel32.GetSystemDirectoryW(system, len(system)), "Missing system directory"
    )
    # Never terminate an in-progress move on a timer. No shell, scripts, Linux commands or shutdown.
    proc = subprocess.run(
        [str(Path(system.value) / "wsl.exe"), *args],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=None if moving else 12,
        check=True,
    )
    output = proc.stdout
    if not output:
        return ""
    return output.decode("utf-16-le" if b"\0" in output else "utf-8").lstrip("\ufeff")


def stopped(name, cache=None):
    cache = {} if cache is None else cache
    if "wsl" not in cache:
        help_text = wsl("--help")
        require("--manage" in help_text and "--move" in help_text, "Unsupported WSL")
        installed = wsl("--list", "--quiet").splitlines()
        active = wsl("--list", "--running", "--quiet").splitlines()
        cache["wsl"] = (
            [v.strip() for v in installed if v.strip()],
            [v.strip() for v in active if v.strip()],
        )
    installed, active = cache["wsl"]
    require(
        installed.count(name) == 1 and set(active).issubset(installed),
        "Unconfirmed WSL registration",
    )
    require(name.casefold() not in {v.casefold() for v in active}, "Close app")


def disk_meta(p):
    require(plain_path(p) and p.is_file(), "Virtual disk not found")
    mg.volume(p)
    st = p.lstat()
    require(
        st.st_nlink == 1
        and st.st_size >= 1024**2
        and not st.st_file_attributes & (1 | 0x800)
        and not mg.streams(p),
        "Unsupported virtual disk",
    )
    require(staging.unlocked(p), "Close app")
    validate_container(p)
    return staging.identity(p)


def fingerprint(p):
    identity = disk_meta(p)
    digest = mg.digest(p)
    require(disk_meta(p) == identity, "Disk changed during verification")
    return [identity, digest]


class Disk(locations.Binding):
    @property
    def docker(self):
        return self.field == "DockerBackup"

    @property
    def filename(self):
        return self.default.name if self.docker else "ext4.vhdx"

    def current(self, raw):
        return local_path(raw)

    def value(self, path):
        return str(path)

    def base(self):
        if self.docker:
            return self.default.parent
        matches = [
            path
            for uid, name, version, path in registrations()
            if version == 2 and uid == self.policy and name == self.app
        ]
        require(len(matches) == 1, "WSL registration changed")
        return matches[0]

    def idle(self, cache=None):
        if self.docker:
            require(not any(cleanup.running(p, cache) for p in DOCKER), "Close app")
        else:
            stopped(self.app, cache)

    def read(self):
        base = self.base()
        image = base / self.filename
        if not self.docker:
            require(
                plain_path(base) and list(base.iterdir()) == [image], "Nonstandard WSL directory"
            )
        return str(base), disk_meta(image)

    def write(self, before, after, stamp):
        raise ValueError("Use the supported disk workflow")

    def move(self, source, dest, stamp, digest):
        require(not self.docker, "Use Docker Desktop to move its disk")
        require(
            plain_path(dest.parent)
            and (not plain_path(dest) or (dest.is_dir() and not any(dest.iterdir()))),
            "WSL target changed",
        )
        self.idle()
        require(self.read() == (str(source), stamp), "WSL disk changed")
        wsl("--manage", self.app, "--move", str(dest), moving=True)
        self.idle()
        require(
            self.base() == dest and not mg.present(source / self.filename),
            "WSL location was not switched",
        )
        require(fingerprint(dest / self.filename)[1] == digest, "WSL disk verification failed")


def docker_locations(avoid):
    local = Path(os.environ["LOCALAPPDATA"]) / "Docker"
    roots = [local / "wsl", local / "vm-data"]
    for filename in ("settings-store.json", "settings.json"):
        file = Path(os.environ["APPDATA"]) / "Docker" / filename
        try:
            if preferences.excluded(file, avoid) or not plain_path(file):
                continue
            raw = json.loads(locations.load_file(file)[0], object_pairs_hook=preferences.unique)
            require(type(raw) is dict, "Invalid Docker settings")
            for key, value in raw.items():
                if (
                    key.casefold() in {"diskimagelocation", "datafolder", "wsldistroroot"}
                    and isinstance(value, str)
                    and value
                ):
                    roots.append(local_path(value))
            break
        except ERRORS:
            continue
    seen = set()
    for root in roots:
        for leaf in (
            "disk/docker_data.vhdx",
            "docker_data.vhdx",
            "DockerDesktop.vhdx",
            "wsl/disk/docker_data.vhdx",
            "vm-data/DockerDesktop.vhdx",
        ):
            p = root / leaf
            try:
                if (
                    p in seen
                    or preferences.excluded(p, avoid)
                    or not plain_path(p)
                    or not p.is_file()
                ):
                    continue
                seen.add(p)
                yield p
            except ERRORS:
                continue


def discover(avoid):
    for uid, name, version, path in registrations():
        if version != 2 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}", name):
            continue
        if name.casefold().startswith(("docker-desktop", "rancher-desktop", "podman-")):
            continue
        if preferences.excluded(path, avoid, True):
            continue
        yield Disk(
            "wsl-" + mg.signature([uid, name])[:16],
            name,
            "virtual",
            "WSL2",
            "WSL-" + name,
            default=path,
            policy=uid,
        )
    disks = list(docker_locations(avoid))
    if len(disks) == 1:
        p = disks[0]
        yield Disk(
            "docker-backup", "Docker Desktop", "virtual", "DockerBackup", "Docker", default=p
        )


def guidance(avoid, rules, bindings):
    for uid, name, _version, path in registrations():
        if name.casefold().startswith(
            ("docker-desktop", "rancher-desktop", "podman-")
        ) or preferences.excluded(path, avoid, True):
            continue
        if not any(isinstance(b, Disk) and b.policy == uid for b in bindings):
            yield dict(kind="wsl", app="WSL · " + name, path=str(path))
    if any(isinstance(b, Disk) and b.docker for b in bindings):
        return
    local = Path(os.environ["LOCALAPPDATA"]) / "Docker"
    try:
        if not preferences.excluded(local, avoid) and plain_path(local):
            yield dict(
                kind="docker", app="Docker Desktop", path=str(Path(rules["virtual"]) / "Docker")
            )
    except ERRORS:
        pass


def followup(item, avoid):
    """Report observable paths only. Never infer that a container is healthy from a file."""
    result = dict(backup=item["backup"], destination=item["destination"], evidence="review")
    try:
        name = item["filename"]
        require(name in DISKS, "Unknown Docker disk")
        backup = local_path(item["backup"]) / name
        target = local_path(item["destination"])
        original = local_path(item["source"]) / name
        require(
            not any(preferences.excluded(p, avoid) for p in (backup, target, original)), "Excluded"
        )
        require(
            plain_path(backup) and backup.is_file() and backup.stat().st_size == item["bytes"],
            "Backup not found",
        )
        result["evidence"] = "prepared"
        if plain_path(original):
            return result
        for disk in docker_locations(avoid):
            if disk.is_relative_to(target) and disk.name == name and disk.stat().st_size > 0:
                result["evidence"] = "located"
                break
    except ERRORS:
        pass
    return result


def inspect(binding, row, avoid, processes, rules):
    root = binding.base()
    dst = Path(row["destination"])
    row.update(mode="docker" if binding.docker else "wsl", optional=True, source=str(root))
    try:
        require(not preferences.excluded(root / binding.filename, avoid, True), "Excluded disk")
        require(plain_path(root) and plain_path(root / binding.filename), "Unverified disk")
        if root.drive.upper() != Path(os.environ["SystemRoot"]).drive.upper():
            row["status"] = "matched" if root == dst else "elsewhere"
            return row
        require(
            Path.home() in root.parents
            and not any(part.casefold().startswith("onedrive") for part in root.parts),
            "Nonstandard disk location",
        )
        binding.idle(processes)
        _, stamp = binding.read()
        backup = Path(rules["backup"]) / (binding.key + "-" + mg.signature(stamp)[:12])
        row.update(backup=str(backup), diskBytes=(root / binding.filename).stat().st_size)
        require(
            not any(preferences.excluded(p, avoid, True) for p in (dst, backup)),
            "Excluded destination",
        )
        require(not plain_path(backup) and not plain_path(dst), "Disk target occupied")
        require(len(str(dst)) < 200 and len(str(backup)) < 200, "Path too long")
        row["status"] = "ready"
    except ERRORS as exc:
        row["status"] = {"Close app": "busy", "Disk target occupied": "conflict"}.get(
            str(exc), "disk-review"
        )
    return row


def plan(b, item, needed):
    src, dst = Path(item["source"]), Path(item["destination"])
    identity, digest = fingerprint(src / b.filename)
    require(
        identity == item["stamp"] and os.stat(src.anchor).st_dev != os.stat(dst.anchor).st_dev,
        "Disk changed or volumes are identical",
    )
    backup = Path(item["backup"])
    require(
        os.stat(backup.anchor).st_dev != os.stat(src.anchor).st_dev, "Use a different backup drive"
    )
    size = (src / b.filename).stat().st_size
    item.update(
        digest=digest, bytes=size, files=1, filename=b.filename, parent_id=mg.file_id(src.parent)
    )
    needed[backup.drive.upper()] += size
    needed[dst.drive.upper()] += size


def copy_backup(src, folder, stamp, digest):
    require(plain_path(folder.parent) and not mg.present(folder), "Backup target occupied")
    require(disk_meta(src) == stamp, "Disk changed before backup")
    mg.private_directory(folder)
    dst = folder / src.name
    # Hold the source open without write/delete sharing until the verified copy is durable.
    kernel, handle = staging.open_file(src, 0x80000000, 1)
    require(handle != ctypes.c_void_p(-1).value, "Disk in use")
    try:
        require(plain_path(folder) and not mg.present(dst), "Backup target changed")
        if not ctypes.windll.kernel32.CopyFileW(str(src), str(dst), True):
            raise ctypes.WinError()
        with dst.open("r+b") as backup:
            os.fsync(backup.fileno())
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))
    require(
        fingerprint(dst)[1] == digest and fingerprint(src) == [stamp, digest],
        "磁盘备份校验失败，未切换 / Backup verification failed",
    )


def prepare(b, item):
    src = Path(item["source"]) / b.filename
    b.idle()
    require(b.read() == (item["source"], item["stamp"]), "Registration changed")
    copy_backup(src, Path(item["backup"]), item["stamp"], item["digest"])
    if b.docker:
        target = local_path(item["destination"])
        require(plain_path(target.parent) and not mg.present(target), "Docker target changed")
        mg.private_directory(target)


def switch(b, item):
    require(fingerprint(Path(item["backup"]) / b.filename)[1] == item["digest"], "Backup changed")
    if b.docker:
        b.idle()
        require(b.read() == (item["source"], item["stamp"]), "Docker disk changed")
        return
    b.move(Path(item["source"]), Path(item["destination"]), item["stamp"], item["digest"])


def undo_plan(b, item, rules, avoid, needed, *, interrupted):
    src, dst = local_path(item["source"]), local_path(item["destination"])
    folder = local_path(item["backup"])
    require(
        not b.docker
        and item["mode"] == "wsl"
        and item["before"] == str(src)
        and Path(item["after"]) == dst
        and folder == Path(rules["backup"]) / (b.key + "-" + mg.signature(item["stamp"])[:12])
        and Path.home() in src.parents
        and src.drive.lower() != dst.drive.lower()
        and not any(preferences.excluded(p, avoid, True) for p in (src, dst, folder)),
        "Invalid WSL recovery",
    )
    b.idle()
    current, stamp = b.read()
    if Path(current) == src:
        require(
            fingerprint(src / b.filename)[1] == item.get("restore_digest", item["digest"]),
            "Check original WSL disk",
        )
        return None
    require(
        Path(current) == dst
        and plain_path(src.parent)
        and mg.file_id(src.parent) == item["parent_id"]
        and (not plain_path(src) or (src.is_dir() and not any(src.iterdir()))),
        "Original WSL location unavailable",
    )
    require(fingerprint(folder / b.filename)[1] == item["digest"], "Backup changed")
    digest = fingerprint(dst / b.filename)[1]
    if interrupted:
        require(
            digest == item["digest"],
            "迁移中断后磁盘内容不符，请保留备份并手动核对 / Interrupted WSL move, verify backup",
        )
    if item.get("restoring"):
        require(digest == item["restore_digest"], "Current WSL disk changed")
    amount = (dst / b.filename).stat().st_size
    needed[src.drive.upper()] += amount
    if digest != item["digest"]:
        extra = folder / ("current-" + digest[:16])
        if mg.present(extra):
            require(fingerprint(extra / b.filename)[1] == digest, "Recovery backup changed")
        else:
            needed[folder.drive.upper()] += amount
    return [stamp, digest]


def restore(b, item, stamp):
    current, digest = stamp
    src, dst = Path(item["source"]), Path(item["destination"])
    folder = Path(item["backup"])
    if digest != item["digest"]:
        folder = folder / ("current-" + digest[:16])
        if not mg.present(folder):
            copy_backup(dst / b.filename, folder, current, digest)
    require(fingerprint(folder / b.filename)[1] == digest, "No verified WSL backup")
    b.move(dst, src, current, digest)
