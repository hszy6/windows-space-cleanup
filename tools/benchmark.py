"""Benchmark isolated real NTFS fixtures. Never enumerate user folders."""

import argparse
import json
import shutil
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit  # noqa: E402
import migration  # noqa: E402
import operations  # noqa: E402
import scanning  # noqa: E402


def run(parent, counts):
    migration.volume(parent)
    if (
        not audit.plain(parent)
        or not parent.is_dir()
        or not counts
        or min(counts) < 1
        or max(counts) > 1000000
    ):
        raise ValueError("Choose an existing local NTFS folder and 1–1,000,000 files")
    if shutil.disk_usage(parent).free < max(counts) * 8192 + 512 * 1024**2:
        raise ValueError("Insufficient benchmark space")
    with tempfile.TemporaryDirectory(dir=parent, prefix="wsc-benchmark-") as tmp:
        root = Path(tmp) / "data"
        root.mkdir()
        done = 0
        with patch.object(operations, "home", return_value=Path(tmp)):
            for count in sorted(set(counts)):
                for i in range(done, count):
                    folder = root / str(i // 500)
                    if i % 500 == 0:
                        folder.mkdir()
                    (folder / f"{i:07d}.dat").write_bytes(b"x")
                done = count
                for mode in ("full", "index", "repeat"):
                    tracemalloc.start()
                    start = time.perf_counter()
                    try:
                        with scanning.session(incremental=mode != "full") as session:
                            result = audit.measure(root)
                        elapsed = time.perf_counter() - start
                        peak = tracemalloc.get_traced_memory()[1]
                    finally:
                        tracemalloc.stop()
                    if (
                        result.get("files") != count
                        or result.get("bytes") != count
                        or result["skipped"]
                    ):
                        raise ValueError("Incorrect benchmark counters")
                    print(
                        json.dumps(
                            dict(
                                files=count,
                                mode=mode,
                                seconds=round(elapsed, 3),
                                files_per_second=round(count / elapsed),
                                python_peak_bytes=peak,
                                reused=session.stats["reused"],
                            )
                        ),
                        flush=True,
                    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", required=True, type=Path)
    parser.add_argument("--counts", nargs="+", type=int, default=[10000])
    args = parser.parse_args()
    run(args.parent, args.counts)
