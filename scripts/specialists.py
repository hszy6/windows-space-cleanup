"""Read-only risk classification, project discovery and AI space accounting."""

import os
import stat
import time
from pathlib import Path

from audit import BLOCK, measure, plain
from preferences import excluded, protected, valid_path

RISK = {"low": "低风险", "medium": "一般风险", "high": "较高风险", "protected": "保护区域"}
ARTIFACTS = {
    "node_modules": ("Node.js", "package.json"),
    ".next": ("Next.js", "package.json"),
    ".nuxt": ("Nuxt", "package.json"),
    ".venv": ("Python", "pyvenv.cfg"),
    "venv": ("Python", "pyvenv.cfg"),
    "__pycache__": ("Python", "*.py"),
    "target": ("Rust / Maven", "Cargo.toml / pom.xml"),
    ".gradle": ("Gradle", "build.gradle"),
    "build": ("构建输出", "build.gradle / CMakeLists.txt"),
    "dist": ("打包输出", "package.json / pyproject.toml"),
    ".pytest_cache": ("pytest", "CACHEDIR.TAG"),
    ".mypy_cache": ("mypy", "CACHEDIR.TAG"),
    ".ruff_cache": ("Ruff", "CACHEDIR.TAG"),
}
SKIP = {".git", ".svn", ".hg", "system volume information", "$recycle.bin"}
SOURCE = {
    ".py",
    ".js",
    ".jsx",
    ".mjs",
    ".ts",
    ".tsx",
    ".vue",
    ".rs",
    ".go",
    ".java",
    ".cpp",
    ".cs",
    ".kt",
    ".c",
    ".swift",
    ".dart",
}
MANIFESTS = {
    "package.json",
    "pyproject.toml",
    "cargo.toml",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "cmakelists.txt",
    "go.mod",
    "requirements.txt",
    "setup.py",
}


def risk(row):
    if row.get("status") not in ("ok", "partial") or row.get("kind") in (
        "预装模型",
        "运行数据",
        "应用组件",
        "工具链",
        "虚拟设备",
        "混合数据",
    ):
        return "protected"
    if row.get("kind") in ("文件", "聊天数据", "模型", "离线内容", "扩展"):
        return "high"
    if row.get("kind") == "日志":
        return "low"
    return "medium"


def recognized(name, folder, markers):
    if name in (".venv", "venv"):
        return (folder / "pyvenv.cfg").is_file()
    if name in (".mypy_cache", ".pytest_cache", ".ruff_cache"):
        return (folder / "CACHEDIR.TAG").is_file()
    if name == "__pycache__":
        return any(m.endswith(".py") for m in markers)
    if name == "target":
        return bool(markers & {"cargo.toml", "pom.xml"})
    if name == ".gradle":
        return bool(
            markers & {"build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"}
        )
    if name == "build":
        return bool(markers & {"build.gradle", "build.gradle.kts", "cmakelists.txt"})
    if name == "dist":
        return bool(markers & {"package.json", "pyproject.toml", "setup.py"})
    return "package.json" in markers


def projects(roots, exclude, stale_days, show_paths=False, now=None):
    now = time.time() if now is None else now
    selected = []
    for p in sorted(
        {valid_path(str(Path(r).absolute())) for r in roots}, key=lambda p: len(p.parts)
    ):
        if (
            protected(p)
            or p == Path.home()
            or excluded(p, exclude)
            or not plain(p)
            or not p.is_dir()
        ):
            raise ValueError("Choose an existing, unprotected local project folder")
        if not excluded(p, selected):
            selected.append(p)
    pending = [(p, None) for p in selected]
    artifacts = []
    latest = {}
    skipped = errors = 0
    incomplete = set()
    from scanning import poll

    while pending:
        poll()
        current, owner = pending.pop()
        files = {}
        dirs = []
        try:
            if not plain(current):
                skipped += 1
                incomplete.add(owner)
                continue
            for child in current.iterdir():
                if child.name.lower() in SKIP:
                    continue
                if protected(child) or excluded(child, exclude):
                    skipped += 1
                    incomplete.add(owner)
                    incomplete.add(current)
                    continue
                s = child.lstat()
                if s.st_file_attributes & BLOCK:
                    skipped += 1
                    incomplete.add(owner)
                    incomplete.add(current)
                elif stat.S_ISDIR(s.st_mode):
                    dirs.append(child)
                elif stat.S_ISREG(s.st_mode):
                    files[child.name.lower()] = s.st_mtime
        except OSError:
            errors += 1
            incomplete.add(owner)
            incomplete.add(current)
            continue
        if MANIFESTS.intersection(files) or owner is None and any(n.endswith(".py") for n in files):
            owner = current
        if owner:
            stamp = max(
                (t for n, t in files.items() if n in MANIFESTS or Path(n).suffix in SOURCE),
                default=0,
            )
            latest[owner] = max(stamp, latest.get(owner, 0))
        for child in dirs:
            name = child.name.lower()
            if name not in ARTIFACTS:
                pending.append((child, owner))
                continue
            if not recognized(name, child, files.keys()):
                skipped += 1
                continue
            result = measure(child, exclude=exclude)
            if "bytes" not in result:
                errors += 1
                continue
            artifacts.append((owner or current, child, result))
    labels = {}
    rows = []
    for project, folder, entry in sorted(artifacts, key=lambda x: -x[2]["bytes"]):
        stamp = latest.get(project)
        age = max(0, int((now - stamp) / 86400)) if stamp and project not in incomplete else None
        name = folder.name.lower()
        label = labels.setdefault(project, f"项目 {len(labels) + 1:02d}")
        item = dict(
            project=label,
            artifact=name,
            tool=ARTIFACTS[name][0],
            bytes=entry["bytes"],
            files=entry["files"],
            age_days=age,
            stale=age is not None and age >= stale_days,
            partial=entry["status"] != "ok",
            risk="high"
            if name in (".venv", "venv", "dist", "build", "node_modules", "target")
            else "medium",
        )
        if show_paths:
            item.update(path=str(folder), project_path=str(project))
        rows.append(item)
    return dict(
        rows=rows, projects=len(labels), skipped=skipped, errors=errors, stale_days=stale_days
    )


def ai_locations():
    home = Path.home()
    local = Path(os.environ["LOCALAPPDATA"])
    roaming = Path(os.environ["APPDATA"])
    codex = Path(os.getenv("CODEX_HOME", home / ".codex"))
    claude = Path(os.getenv("CLAUDE_CONFIG_DIR", home / ".claude"))
    claw = Path(os.getenv("OPENCLAW_STATE_DIR", home / ".openclaw"))
    hf = Path(os.getenv("HF_HOME", home / ".cache/huggingface"))
    return {
        "Codex": [
            (codex / "sessions", "会话"),
            (codex / "plugins", "插件"),
            (codex / "cache", "缓存"),
            (home / ".cache/codex-runtimes", "运行环境"),
            (home / "Documents/Codex", "工作区"),
        ],
        "Claude Code": [
            (claude / "projects", "会话"),
            (claude / "plugins", "插件"),
            (claude / "debug", "日志"),
        ],
        "Cursor": [
            (roaming / "Cursor/User/workspaceStorage", "工作区"),
            (home / ".cursor/extensions", "扩展"),
            (roaming / "Cursor/Cache", "缓存"),
        ],
        "Antigravity": [
            (roaming / "Antigravity/User/workspaceStorage", "工作区"),
            (roaming / "Antigravity/Cache", "缓存"),
            (home / ".gemini/antigravity/brain", "工作区"),
        ],
        "OpenClaw": [
            (claw / "workspace", "工作区"),
            (claw / "agents", "会话与配置"),
            (claw / "logs", "日志"),
        ],
        "Ollama": [(Path(os.getenv("OLLAMA_MODELS", home / ".ollama/models")), "模型")],
        "Hugging Face": [
            (Path(os.getenv("HF_HUB_CACHE", hf / "hub")), "模型"),
            (hf / "datasets", "数据集"),
        ],
        "LM Studio": [(home / ".lmstudio/models", "模型")],
        "ModelScope": [(Path(os.getenv("MODELSCOPE_CACHE", home / ".cache/modelscope")), "模型")],
        "PyTorch": [(Path(os.getenv("TORCH_HOME", home / ".cache/torch")), "模型")],
        "Gemini CLI": [(home / ".gemini/tmp", "会话"), (home / ".gemini/extensions", "扩展")],
        "Docker Desktop": [(local / "Docker/wsl", "虚拟磁盘")],
    }


def ai(exclude, show_paths=False):
    rows = []
    seen = set()
    missing = 0
    for app, paths in ai_locations().items():
        for path, kind in paths:
            if (
                path in seen
                or path == Path(path.anchor)
                or protected(path)
                or excluded(path, exclude)
            ):
                continue
            seen.add(path)
            entry = measure(path, exclude=exclude)
            if entry["status"] == "missing":
                missing += 1
                continue
            target = Path(entry.get("target", ""))
            item = dict(
                app=app,
                kind=kind,
                drive=path.drive[:2] if len(path.drive) == 2 else "—",
                target=target.drive[:2] if len(target.drive) == 2 else "",
                bytes=entry.get("bytes"),
                files=entry.get("files"),
                status=entry["status"],
                risk="medium"
                if kind in ("缓存", "日志")
                else "protected"
                if kind in ("虚拟磁盘", "运行环境", "会话与配置")
                else "high",
            )
            if show_paths:
                item["path"] = str(path)
            rows.append(item)
    return dict(rows=sorted(rows, key=lambda item: -(item["bytes"] or 0)), missing=missing)
