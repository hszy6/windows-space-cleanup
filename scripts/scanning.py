"""Cancellable inventory. Cached metadata is for read-only size estimates only."""

import hashlib
import json
import os
import stat
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import operations

active = None


class Session:
    def __init__(self, progress=False, cancel_file=None, incremental=False, workers=1):
        self.progress = progress
        self.cancel_file = cancel_file
        self.incremental = incremental
        self.workers = workers
        self.stopped = threading.Event()
        self.lock = threading.Lock()
        self.stats = dict(
            entries=0, files=0, bytes=0, reused=0, workers=workers, incremental=incremental
        )
        self.last = 0
        self.start = time.monotonic()
        self.cache = operations.home() / "inventory-v1.json"
        self.old = set()
        self.new = set()

    def tick(self, n=0, files=0, size=0, reused=0, force=False):
        if self.stopped.is_set() or self.cancel_file and os.path.lexists(self.cancel_file):
            raise KeyboardInterrupt
        with self.lock:
            self.stats["entries"] += n
            self.stats["files"] += files
            self.stats["bytes"] += size
            self.stats["reused"] += reused
            now = time.monotonic()
            self.stats["seconds"] = round(now - self.start, 3)
            if self.progress and (force or now - self.last >= 0.5):
                print(json.dumps(dict(event="progress", **self.stats)), file=sys.stderr, flush=True)
                self.last = now

    def load(self):
        if self.incremental:
            obj = operations.read(self.cache, dict(version=1, blocks=[]))
            if (
                not isinstance(obj, dict)
                or obj.get("version") != 1
                or not isinstance(obj.get("blocks"), list)
                or not all(isinstance(k, str) and len(k) == 64 for k in obj["blocks"])
            ):
                raise ValueError("Invalid inventory cache")
            self.old = set(obj["blocks"])

    def commit(self):
        if self.incremental:
            operations.save(self.cache, dict(version=1, blocks=sorted(self.new)))

    def block(self, items):
        # Re-enumerate every directory. Never infer unchanged content from a parent timestamp.
        hits = False
        key = None
        if self.incremental and items:
            h = hashlib.sha256()
            for e, s in items:
                h.update(
                    repr(
                        (
                            e.path,
                            s.st_size,
                            s.st_mtime_ns,
                            getattr(s, "st_birthtime_ns", s.st_ctime_ns),
                            s.st_file_attributes,
                        )
                    ).encode("utf8", "surrogatepass")
                )
            key = h.hexdigest()
            hits = key in self.old
        good = True
        for e, s in items:
            try:
                info = s if hits else os.stat(e.path, follow_symlinks=False)
                if not hits and (
                    info.st_nlink != 1
                    or not stat.S_ISREG(info.st_mode)
                    or info.st_size != s.st_size
                    or info.st_file_attributes != s.st_file_attributes
                ):
                    good = False
                yield e, info
            except OSError:
                good = False
                yield e, None
        if good and key and len(self.new) < 150000:
            self.new.add(key)
        self.tick(
            files=len(items),
            size=sum(s.st_size for _, s in items),
            reused=len(items) if hits else 0,
        )


@contextmanager
def session(**kwargs):
    global active
    previous = active
    current = Session(**kwargs)
    active = current
    try:
        current.tick()
        current.load()
        yield current
        current.tick(force=True)
        current.commit()
    finally:
        current.stopped.set()
        active = previous


def poll():
    if active:
        active.tick()


def entries(stream, exclude, result, block_mask):
    from preferences import excluded

    files = []
    count = 0
    for e in stream:
        count += 1
        if active and count % 512 == 0:
            active.tick(512)
        try:
            if exclude and excluded(Path(e.path), exclude):
                result["excluded"] = result.get("excluded", 0) + 1
                continue
            s = e.stat(follow_symlinks=False)
            if s.st_file_attributes & block_mask or not stat.S_ISREG(s.st_mode):
                yield e, s
            elif active:
                files.append((e, s))
                if len(files) == 512:
                    yield from active.block(files)
                    files = []
            else:
                yield e, os.stat(e.path, follow_symlinks=False)
        except OSError:
            result["errors"] += 1
    if active:
        if files:
            yield from active.block(files)
        active.tick(count % 512)
