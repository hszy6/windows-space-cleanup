"""Verified NTFS migration for closed, ordinary per-user data folders."""

import _winapi
import contextlib
import csv
import ctypes
import hashlib
import json
import msvcrt
import os
import shutil
import stat
import subprocess
import time
import uuid
from ctypes import wintypes as wt
from pathlib import Path

from audit import BLOCK, fixed, plain
from cleanup import TTL, running
from preferences import protected as is_protected


def require(value, reason):
    if not value:
        raise ValueError(reason)


def volume(path):
    require(fixed(path), "Use a fixed local volume")
    buf = ctypes.create_unicode_buffer(64)
    ok = ctypes.windll.kernel32.GetVolumeInformationW(
        path.anchor, None, 0, None, None, None, buf, len(buf)
    )
    require(ok and buf.value == "NTFS", "NTFS required")


def validate_name(path):
    require(fixed(path) and path != Path(path.anchor), "Absolute local paths required")
    for part in path.parts[1:]:
        require(
            not part.endswith((" ", "."))
            and not any(
                ord(c) < 32 or c in "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
                for c in part
            )
            and not any(c in part for c in ':*?"<>|')
            and not Path(part).is_reserved(),
            "Ambiguous Windows path",
        )


def private_directory(path):
    """Create with a protected ACL before writing any data."""
    system = ctypes.create_unicode_buffer(32768)
    require(ctypes.windll.kernel32.GetSystemDirectoryW(system, len(system)), "System directory")
    owner = subprocess.check_output(
        [str(Path(system.value) / "whoami.exe"), "/user", "/fo", "csv", "/nh"],
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    sid = next(csv.reader(owner.decode("mbcs", "replace").splitlines()))[1]
    require(sid.startswith("S-1-") and sid[2:].replace("-", "").isdigit(), "Missing owner SID")
    acl = "D:P" + "".join(f"(A;OICI;FA;;;{s})" for s in (sid, "SY", "BA"))

    class Security(ctypes.Structure):
        _fields_ = [("size", wt.DWORD), ("sd", wt.LPVOID), ("inherit", wt.BOOL)]

    desc = wt.LPVOID()
    require(
        ctypes.windll.advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            acl, 1, ctypes.byref(desc), None
        ),
        "Cannot protect folder",
    )
    try:
        security = Security(ctypes.sizeof(Security), desc, False)
        if not ctypes.windll.kernel32.CreateDirectoryW(str(path), ctypes.byref(security)):
            raise ctypes.WinError()
    finally:
        ctypes.windll.kernel32.LocalFree(desc)


def streams(path):
    """Include alternate streams such as Zone.Identifier in verification."""

    class Data(ctypes.Structure):
        _fields_ = [("size", ctypes.c_longlong), ("name", ctypes.c_wchar * 296)]

    data = Data()
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    first = k.FindFirstStreamW
    first.restype = wt.HANDLE
    handle = first(str(path), 0, ctypes.byref(data), 0)
    if handle == wt.HANDLE(-1).value:
        if ctypes.get_last_error() == 38:
            return []
        raise ctypes.WinError(ctypes.get_last_error())
    names = []
    try:
        while True:
            if data.name != "::$DATA":
                names.append(data.name)
            if not k.FindNextStreamW(wt.HANDLE(handle), ctypes.byref(data)):
                if ctypes.get_last_error() != 38:
                    raise ctypes.WinError(ctypes.get_last_error())
                return sorted(names)
    finally:
        k.FindClose(wt.HANDLE(handle))


@contextlib.contextmanager
def pinned_parent(path):
    """Deny renames of the local parent chain during an individual file operation."""
    validate_name(path)
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    create = k.CreateFileW
    create.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE]
    create.restype = wt.HANDLE
    with contextlib.ExitStack() as stack:
        for folder in reversed(path.parents):
            if folder == Path(folder.anchor):
                continue
            # FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT. No FILE_SHARE_DELETE.
            handle = create(str(folder), 0x80, 3, None, 3, 0x02200000, None)
            if handle == wt.HANDLE(-1).value:
                raise ctypes.WinError(ctypes.get_last_error())
            stack.callback(k.CloseHandle, wt.HANDLE(handle))
            require(
                folder.is_dir() and not folder.lstat().st_file_attributes & BLOCK, "Parent changed"
            )
        yield


def remove_verified(path, expected, file_key):
    with pinned_parent(path):
        _remove_locked(path, expected, file_key)


def _remove_locked(path, expected, file_key):
    """Prevent concurrent writes to the main stream while verifying and deleting."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    create = k.CreateFileW
    create.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE]
    create.restype = wt.HANDLE
    for delay in (0, 0.025, 0.1):
        if delay:
            time.sleep(delay)
        handle = create(str(path), 0x80010000, 0, None, 3, 0x00200000, None)
        if handle != wt.HANDLE(-1).value:
            break
        error = ctypes.get_last_error()
        if error != 32 or delay == 0.1:
            raise ctypes.WinError(error)
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except Exception:
        k.CloseHandle(wt.HANDLE(handle))
        raise
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        require([info.st_dev, info.st_ino] == file_key, "File replaced")
        require(
            stat.S_ISREG(info.st_mode)
            and info.st_nlink == 1
            and info.st_size == expected[0]
            and info.st_mtime_ns == expected[1],
            "Original changed or linked",
        )
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
        hashes = {"": h.hexdigest()}
        for stream in streams(path):
            stream_handle = create(str(path) + stream, 0x80000000, 5, None, 3, 0x00200000, None)
            if stream_handle == wt.HANDLE(-1).value:
                raise ctypes.WinError(ctypes.get_last_error())
            with os.fdopen(
                msvcrt.open_osfhandle(stream_handle, os.O_RDONLY | os.O_BINARY), "rb"
            ) as ads:
                sha = hashlib.sha256()
                for block in iter(lambda: ads.read(1024 * 1024), b""):
                    sha.update(block)
                hashes[stream] = sha.hexdigest()
        require(hashes == expected[2] and plain(path), "Original no longer matches backup")
        delete = wt.BOOL(True)
        if not k.SetFileInformationByHandle(
            wt.HANDLE(handle), 4, ctypes.byref(delete), ctypes.sizeof(delete)
        ):
            raise ctypes.WinError(ctypes.get_last_error())


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def manifest(root):
    require(plain(root) and root.is_dir(), "Not a plain local directory")
    pending = [root]
    files = {}
    while pending:
        current = pending.pop()
        require(
            plain(current)
            and not current.lstat().st_file_attributes & 0x4000
            and not streams(current),
            "Directory link or named stream",
        )
        for p in current.iterdir():
            require(not is_protected(p), "Protected migration descendant")
            validate_name(p)
            s = p.lstat()
            require(not s.st_file_attributes & (BLOCK | 0x4000), "Link, offline or encrypted item")
            rel = str(p.relative_to(root))
            if stat.S_ISDIR(s.st_mode):
                files[rel] = None
                pending.append(p)
            else:
                require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1, "Hard link or special file")
                hashes = {stream: digest(str(p) + stream) for stream in [""] + streams(p)}
                end = p.lstat()
                require(
                    (s.st_ino, s.st_size, s.st_mtime_ns)
                    == (end.st_ino, end.st_size, end.st_mtime_ns),
                    "File changed during scan",
                )
                files[rel] = [s.st_size, s.st_mtime_ns, hashes]
    return files


def signature(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def member(root, name):
    """Resolve a single manifest entry without accepting absolute paths or traversal."""
    require(type(name) is str and bool(name), "Missing member name")
    rel = Path(name)
    require(
        rel.parts and not rel.anchor and ".." not in rel.parts and str(rel) == name,
        "Member outside the approved folder",
    )
    path = root / rel
    validate_name(path)
    require(path.is_relative_to(root) and not is_protected(path), "Protected member")
    return path


def copy_tree(src, dst, files, existing=None, staging=None):
    for folder in (src, dst):
        validate_name(folder)
    require(
        not src.is_relative_to(dst) and not dst.is_relative_to(src) and plain(dst.parent),
        "Overlapping or redirected copy",
    )
    for rel in files:
        member(src, rel)
        member(dst, rel)
    if existing is None:
        private_directory(dst)
        existing = {}
    for rel, info in files.items():
        if rel in existing:
            continue
        source, target = src / rel, dst / rel
        require(plain(target.parent), "Target parent changed")
        require(plain(source), "Source changed")
        if info is None:
            target.mkdir()
        else:
            # Partial files from a power loss stay outside the two verified trees.
            next_file = target
            if staging is not None:
                require(plain(staging), "Unexpected staging directory")
                next_file = staging / ("unfinished-" + uuid.uuid4().hex + ".part")
            if not ctypes.windll.kernel32.CopyFileW(str(source), str(next_file), True):
                raise ctypes.WinError()
            if staging is not None:
                require(plain(target.parent) and plain(next_file), "Target changed during copy")
                next_file.rename(target)
    require(manifest(dst) == files, "Copy failed verification. Source retained.")


def present(path):
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def file_id(path):
    s = path.lstat()
    return [
        s.st_dev,
        s.st_ino,
        s.st_ctime_ns if not hasattr(s, "st_birthtime_ns") else s.st_birthtime_ns,
    ]


def check_link(link, dest):
    require(
        link.lstat().st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
        and os.path.samefile(link, dest),
        "Unexpected junction",
    )


def swap(source, staged, saved):
    require(not present(saved), "Previous directory or staging path exists")
    source.rename(saved)
    try:
        staged.rename(source)
    except Exception:
        if not present(source):
            saved.rename(source)
        raise


class Migration:
    def __init__(self, src, dst):
        self.src, self.dst = Path(src), Path(dst)
        for p in (self.src, self.dst):
            validate_name(p)
            volume(p)
            require(plain(p.parent) and p.parent.is_dir(), "Parent must exist without links")
        home = Path.home()
        require(home in self.src.parents, "Source must be inside the current user profile")
        for p in (self.src, self.dst):
            require(
                not p.is_relative_to(Path(os.environ["SystemRoot"]))
                and not any(
                    p.is_relative_to(Path(os.environ[k]))
                    for k in ("ProgramData", "ProgramFiles", "ProgramFiles(x86)")
                    if os.getenv(k)
                ),
                "Protected system path",
            )
            for value in (
                home,
                home / "Documents",
                home / "Desktop",
                home / "AppData",
                Path(os.environ["LOCALAPPDATA"]),
                Path(os.environ["APPDATA"]),
                Path(os.environ["TEMP"]),
                home / ".codex",
                Path.cwd(),
                Path(__file__).resolve(),
            ):
                require(not value.is_relative_to(p), "Protected location")
        require(
            not self.src.is_relative_to(self.dst) and not self.dst.is_relative_to(self.src),
            "Overlapping paths",
        )
        for protected in (
            home / ".codex",
            home / ".ssh",
            home / ".gnupg",
            home / ".aws",
            home / ".azure",
            home / ".kube",
            home / "OneDrive",
            Path(os.environ["LOCALAPPDATA"]) / "Packages",
            Path(os.environ["LOCALAPPDATA"]) / "Docker",
            Path(os.environ["LOCALAPPDATA"]) / "wsl",
            Path(os.environ["APPDATA"]) / "Microsoft",
        ):
            require(
                not any(p.is_relative_to(protected) for p in (self.src, self.dst)),
                "Use application-specific migration for protected data",
            )
        self.old = self.src.with_name(self.src.name + ".wsc-original")
        self.pending = self.src.with_name(self.src.name + ".wsc-pending")
        self.state = self.dst.with_name(self.dst.name + ".wsc-state")
        self.backup = self.state / "backup"
        self.record = self.state / "receipt.json"
        self.checkpoint = self.state / "copy-v1.json"
        require(
            not self.src.is_relative_to(self.state)
            and not self.dst.is_relative_to(self.old)
            and not self.dst.is_relative_to(self.pending),
            "Reserved staging path",
        )
        self.processes = {
            "tencent files": ["QQ.exe"],
            "wxwork": ["WXWork.exe", "WXWorkWeb.exe"],
            "xwechat_files": ["Weixin.exe"],
            "wechat files": ["WeChat.exe"],
        }

    def idle(self):
        for name in self.processes.get(self.src.name.casefold(), []):
            require(not running(name), "Close " + name)

    def report(self, action, files, at, binding):
        total = sum(v[0] for v in files.values() if v is not None)
        payload = [action, at, str(self.src), str(self.dst), files, binding]
        return dict(
            action=action,
            source=str(self.src),
            destination=str(self.dst),
            original=str(self.old),
            backup=str(self.backup),
            files=sum(v is not None for v in files.values()),
            bytes=total,
            same_drive=self.src.drive.lower() == self.dst.drive.lower(),
            token=f"{at}." + signature(payload),
            expires=at + TTL,
        )

    def load(self):
        require(plain(self.record) and self.record.stat().st_size < 8192, "Invalid receipt")
        data = json.loads(self.record.read_text(encoding="utf-8"))
        require(
            data["paths"] == [str(self.src), str(self.dst)]
            and plain(self.dst)
            and file_id(self.dst) == data["dest_id"]
            and plain(self.backup)
            and file_id(self.backup) == data["backup_id"],
            "Unexpected destination or backup",
        )
        return data

    def checkpoint_data(self, files):
        return dict(
            paths=[str(self.src), str(self.dst)],
            source=file_id(self.src),
            state=file_id(self.state),
            backup=file_id(self.backup),
            dest=file_id(self.dst),
            hash=signature(files),
        )

    def resume_data(self, files):
        require(
            not present(self.old)
            and plain(self.checkpoint)
            and self.checkpoint.stat().st_size < 16384,
            "No safe checkpoint",
        )
        data = json.loads(self.checkpoint.read_text(encoding="utf8"))
        require(data == self.checkpoint_data(files), "Changed checkpoint or source")
        existing = []
        for root in (self.backup, self.dst):
            found = manifest(root)
            require(
                all(k in files and files[k] == v for k, v in found.items()),
                "Unexpected or changed partial copy",
            )
            existing.append(found)
        if present(self.record):
            require(
                all(d == files for d in existing) and self.load()["hash"] == signature(files),
                "Invalid finished copy",
            )
        if present(self.pending):
            require(present(self.record), "Unexpected staging link")
            check_link(self.pending, self.dst)
        return existing

    def move(self, files, existing=None):
        if existing is None:
            private_directory(self.state)
            private_directory(self.backup)
            private_directory(self.dst)
            with self.checkpoint.open("x", encoding="utf8") as f:
                json.dump(self.checkpoint_data(files), f)
                f.flush()
                os.fsync(f.fileno())
            existing = [{}, {}]
        copy_tree(self.src, self.backup, files, existing[0], self.state)
        copy_tree(self.src, self.dst, files, existing[1], self.state)
        data = dict(
            paths=[str(self.src), str(self.dst)],
            source_id=file_id(self.src),
            dest_id=file_id(self.dst),
            backup_id=file_id(self.backup),
            hash=signature(files),
        )
        if present(self.record):
            require(self.load() == data, "Changed receipt")
        else:
            with self.record.open("x", encoding="utf-8") as f:
                json.dump(data, f)
                f.flush()
                os.fsync(f.fileno())
        self.idle()
        require(manifest(self.src) == files, "Source changed. Copies retained, no switch.")
        if not present(self.pending):
            _winapi.CreateJunction(str(self.dst), str(self.pending))
        check_link(self.pending, self.dst)
        self.idle()
        require(
            manifest(self.backup) == files and manifest(self.dst) == files,
            "Copies changed before switch",
        )
        swap(self.src, self.pending, self.old)
        self.checkpoint.rename(self.state / "copied-v1.json")
        check_link(self.src, self.dst)
        require(
            manifest(self.old) == files,
            "Source changed during switch. Keep both copies and reconcile before release.",
        )
        probe = self.src / (".wsc-" + uuid.uuid4().hex)
        with probe.open("xb") as f:
            f.write(b"ok")
        try:
            require((self.dst / probe.name).read_bytes() == b"ok", "Write test failed")
        finally:
            probe.unlink()

    def release(self, files, ids=None):
        import staging

        if ids is None:
            ids = {r: file_id(member(self.old, r)) for r in files}
        # Only files in the verified, immutable snapshot are eligible. Never use rmtree.
        for rel in sorted(files, key=lambda r: -len(Path(r).parts)):
            p = member(self.old, rel)
            require(plain(p) and file_id(p) == ids[rel], "Unexpected or replaced original")
            if files[rel] is None:
                p.rmdir()
            else:
                require(
                    p.lstat().st_nlink == 1 and not p.lstat().st_file_attributes & 1,
                    "Read-only or linked original retained",
                )
                with staging.read_guard(member(self.backup, rel), files[rel]):
                    remove_verified(p, files[rel], ids[rel][:2])
        self.old.rmdir()

    def rollback(self, files, intact):
        staged = self.old
        if not intact:
            staged = self.src.with_name(self.src.name + ".wsc-restored")
            require(not present(staged), "Restore staging path occupied")
            require(
                shutil.disk_usage(self.src.parent).free
                > sum(v[0] for v in files.values() if v) + 64 * 1024**2,
                "Insufficient restore space",
            )
            copy_tree(self.dst, staged, files)
        self.idle()
        check_link(self.src, self.dst)
        require(manifest(self.dst) == files, "Live data changed. Nothing switched.")
        swap(self.src, staged, self.pending)
        check_link(self.pending, self.dst)
        self.pending.rmdir()  # The verified junction only. Destination always retained.

    def run(self, action, token=None):
        at = int(token.split(".", 1)[0]) if token else int(time.time())
        require(0 <= time.time() - at <= TTL, "Preview expired")
        self.idle()
        intact = False
        binding = []
        existing = None
        if action == "resume":
            files = manifest(self.src)
            existing = self.resume_data(files)
            binding = [self.checkpoint_data(files), [signature(d) for d in existing]]
        elif action == "move":
            require(
                not any(present(p) for p in (self.old, self.pending, self.dst, self.state)),
                "Existing target, backup or staging path. No overwrite.",
            )
            files = manifest(self.src)
            binding = file_id(self.src)
        else:
            require(action in ("release", "rollback", "recover"), "Unknown action")
            data = self.load()
            binding = [data]
            if action == "recover":
                require(
                    not present(self.src)
                    and plain(self.old)
                    and file_id(self.old) == data["source_id"],
                    "Recovery preconditions failed",
                )
                files = manifest(self.old)
                require(signature(files) == data["hash"], "Original changed")
                require(
                    manifest(self.dst) == files and manifest(self.backup) == files,
                    "Active or backup data diverged. Review manually.",
                )
                if present(self.pending):
                    check_link(self.pending, self.dst)
            else:
                check_link(self.src, self.dst)
                require(not present(self.pending), "Staging path occupied")
                backup = manifest(self.backup)
                require(signature(backup) == data["hash"], "Backup changed")
                files = manifest(self.dst)
                if present(self.old):
                    require(
                        plain(self.old) and file_id(self.old) == data["source_id"],
                        "Unexpected original",
                    )
                    original = manifest(self.old)
                    intact = original == files
                    binding.append(signature(original))
                    if action == "release":
                        ids = {r: file_id(member(self.old, r)) for r in original}
                        binding.append(signature(ids))
                        require(
                            all(r in backup and backup[r] == v for r, v in original.items()),
                            "Original changed. Retain for reconciliation.",
                        )
                        binding.append(signature(files))
                        files = original
                        require(
                            all(
                                not (self.old / r).lstat().st_file_attributes & 1
                                for r in original
                                if original[r]
                            ),
                            "Read-only originals retained",
                        )
                elif action == "release":
                    raise ValueError("No original to release")
        if not token:
            at = int(time.time())
        plan = self.report(action, files, at, binding)
        if action in ("move", "resume"):
            reused = sum(v[0] for part in existing or [] for v in part.values() if v)
            plan["verified_existing_bytes"] = reused
            if action == "resume":
                plan["retained_partial_files"] = sum(
                    1 for _ in self.state.glob("unfinished-*.part")
                )
            plan["required_free"] = 2 * plan["bytes"] - reused + 8192 * len(files) + 64 * 1024**2
            require(
                shutil.disk_usage(self.dst.parent).free >= plan["required_free"],
                "Insufficient space for destination and backup",
            )
        if action == "release":
            plan["partial_original"] = len(original) != len(backup)
        if action == "rollback":
            plan["reuse_original"] = intact
            plan["required_free"] = (
                0 if intact else plan["bytes"] + 4096 * len(files) + 64 * 1024**2
            )
            require(
                shutil.disk_usage(self.src.parent).free >= plan["required_free"],
                "Insufficient restore space",
            )
        if not token:
            return plan
        require(time.time() - at <= TTL, "Preview expired during verification")
        require(plan.pop("token") == token, "Preview changed. No changes.")
        plan["free_before"] = shutil.disk_usage(self.src.parent).free
        self.idle()
        if action in ("move", "resume"):
            self.move(files, existing)
        elif action == "release":
            self.release(original, ids)
        elif action == "rollback":
            self.rollback(files, intact)
        else:
            self.old.rename(self.src)
            if present(self.pending):
                check_link(self.pending, self.dst)
                self.pending.rmdir()
        plan["free_after"] = shutil.disk_usage(self.src.parent).free
        plan.pop("expires")
        return dict(
            plan,
            status="completed",
            original_retained=present(self.old),
            backup_retained=present(self.backup),
        )
