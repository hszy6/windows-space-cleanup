"""Read-only duplicate search over explicitly selected local folders."""

import hashlib
import os
import stat
from collections import defaultdict
from pathlib import Path

import scanning
from audit import BLOCK, plain
from preferences import excluded, protected

CHUNK = 1024 * 1024


def signature(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def valid(path, identity):
    info = path.lstat()
    return (
        stat.S_ISREG(info.st_mode)
        and not info.st_file_attributes & (BLOCK | 0x4000 | 4)
        and info.st_nlink == 1
        and signature(info) == identity
        and plain(path)
    )


def hash_file(path, identity, sample):
    if not valid(path, identity):
        raise OSError("File changed")
    h = hashlib.sha256()
    with path.open("rb") as handle:
        if signature(os.fstat(handle.fileno())) != identity:
            raise OSError("File replaced")
        if sample:
            h.update(handle.read(65536))
            if identity[2] > 65536:
                handle.seek(-65536, 2)
                h.update(handle.read())
        else:
            for block in iter(lambda: handle.read(CHUNK), b""):
                scanning.poll()
                h.update(block)
    if not valid(path, identity):
        raise OSError("File changed")
    return h.digest()


def find(roots, minimum=CHUNK, limit=20, show_paths=False, exclude=()):
    if not roots or minimum < 1 or limit < 1:
        raise ValueError("Choose folders and positive limits")
    selected = []
    for root in sorted({Path(p).absolute() for p in roots}, key=lambda p: len(p.parts)):
        if (
            root == Path(root.anchor)
            or protected(root)
            or excluded(root, exclude)
            or not plain(root)
            or not root.is_dir()
            or any(
                root.is_relative_to(Path(os.environ[key]))
                for key in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")
                if os.getenv(key)
            )
        ):
            raise ValueError(
                "Select a local data folder, not a drive root, link or system directory"
            )
        if not any(root.is_relative_to(p) for p in selected):
            selected.append(root)
    sizes = defaultdict(list)
    stats = dict(eligible=0, skipped=0, errors=0, hashed=0, hardlinks=0)
    seen = set()
    pending = list(selected)
    while pending:
        scanning.poll()
        folder = pending.pop()
        try:
            if not plain(folder):
                stats["skipped"] += 1
                continue
            for path in folder.iterdir():
                try:
                    if protected(path) or excluded(path, exclude):
                        stats["skipped"] += 1
                        continue
                    info = path.lstat()
                    if info.st_file_attributes & (BLOCK | 0x4000 | 4):
                        stats["skipped"] += 1
                    elif stat.S_ISDIR(info.st_mode):
                        pending.append(path)
                    elif stat.S_ISREG(info.st_mode) and info.st_size >= minimum:
                        key = signature(info)
                        if not info.st_ino or info.st_nlink > 1 or key[:2] in seen:
                            stats["hardlinks"] += 1
                            continue
                        seen.add(key[:2])
                        sizes[info.st_size].append((path, key))
                        stats["eligible"] += 1
                except OSError:
                    stats["errors"] += 1
        except OSError:
            stats["errors"] += 1
    groups = [v for v in sizes.values() if len(v) > 1]
    for sample in (True, False):
        next_groups = []
        for group in groups:
            by_hash = defaultdict(list)
            for path, key in group:
                scanning.poll()
                try:
                    digest = hash_file(path, key, sample)
                    by_hash[digest].append((path, key))
                    if not sample:
                        stats["hashed"] += 1
                except OSError:
                    stats["errors"] += 1
            next_groups.extend(v for v in by_hash.values() if len(v) > 1)
        groups = next_groups
    matches = []
    for group in groups:
        paths = []
        for path, key in group:
            try:
                if valid(path, key):
                    paths.append(path)
                else:
                    stats["errors"] += 1
            except OSError:
                stats["errors"] += 1
        if len(paths) < 2:
            continue
        size = group[0][1][2]
        item = dict(
            size=size,
            count=len(paths),
            extra_bytes=(len(paths) - 1) * size,
            drives=sorted({p.drive.upper() for p in paths}),
        )
        if show_paths:
            item["paths"] = sorted(map(str, paths))
        matches.append(item)
    matches.sort(key=lambda m: (-m["extra_bytes"], -m["size"], m["drives"]))
    return dict(
        minimum=minimum,
        roots=len(selected),
        **stats,
        group_count=len(matches),
        extra_bytes=sum(m["extra_bytes"] for m in matches),
        groups=matches[:limit],
    )
