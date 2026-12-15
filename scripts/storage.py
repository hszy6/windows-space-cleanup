"""Local settings and directory evidence. Never treat a preset path as a verified preference."""

import configparser
import json
import os
import re
from pathlib import Path
from xml.etree import ElementTree

import adapters
import audit
import preferences
import specialists

# A setting describes future writes. It does not authorize moving existing files.
PROJECT_ROOTS = (
    ("local", "JianyingPro/User Data/Projects/com.lveditor.draft", "剪映", "草稿保存位置"),
    ("local", "CapCut/User Data/Projects/com.lveditor.draft", "CapCut", "草稿保存位置"),
    ("home", "source/repos", "Visual Studio", "新建项目和克隆仓库的位置"),
    ("home", "IdeaProjects", "IntelliJ IDEA", "新项目位置"),
    ("home", "PycharmProjects", "PyCharm", "新项目位置"),
    ("home", "AndroidStudioProjects", "Android Studio", "新项目位置"),
    ("home", "WebstormProjects", "WebStorm", "新项目位置"),
    ("home", "Unity Projects", "Unity", "新建工程的位置"),
    ("docs", "Unreal Projects", "Unreal Engine", "新建工程的位置"),
    ("home", "Documents/Visual Studio 2022/Projects", "Visual Studio", "新建项目位置"),
    ("home", "StudioProjects", "Android Studio", "新项目位置"),
)
STORAGE = {
    "聊天数据": ("聊天文件", "先备份聊天记录，核对软件里的文件存储位置，使用内置迁移。"),
    "模型": ("模型库", "先在模型管理器核对依赖和位置，改库目录后验证模型能加载。"),
    "虚拟设备": ("虚拟设备", "使用设备管理器迁移或重新创建，保留快照。"),
    "虚拟磁盘": ("虚拟磁盘", "用软件内置的导出和迁移功能，保留独立备份。"),
    "离线内容": ("离线下载", "先确认能否重新下载，使用应用内的离线存储设置。"),
    "数据集": ("数据集", "先确认项目引用，再调整数据集路径。"),
}
SPECIAL = {
    "Docker": ("磁盘映像位置", "先备份容器和卷，再用 Docker Desktop 的磁盘管理功能。"),
    "WSL": ("发行版存储位置", "先导出并验证备份，使用 WSL 支持的迁移方式。"),
    "Codex-work": ("工作区", "在新位置打开工作区，并更新工作目录偏好，保留旧项目。"),
    "Codex": ("CODEX_HOME", "先备份会话和设置，退出应用后再按支持方式迁移。"),
    "Downloads": ("下载位置", "通过 Windows 下载文件夹的位置设置调整，并核对浏览器。"),
    "Desktop": ("桌面位置", "先核对同步和备份设置，再通过系统文件夹位置迁移。"),
    "Pictures": ("图片位置", "先核对云同步，使用系统文件夹位置设置。"),
    "Videos": ("视频位置", "先核对视频剪辑、播放器和同步软件的引用。"),
    "Music": ("音乐位置", "先核对媒体库引用，使用系统文件夹位置设置。"),
    "OpenClaw-workspace": ("工作区", "在工具中核对工作区和已有项目引用。"),
}
CACHE_KINDS = {
    "缓存",
    "代码缓存",
    "GPU 缓存",
    "编译缓存",
    "网页缓存",
    "构建缓存",
    "着色器缓存",
    "依赖与缓存",
}
TOOL_PATHS = {
    "Ollama": "OLLAMA_MODELS",
    "HF": "HF_HOME",
    "Torch": "TORCH_HOME",
    "ModelScope": "MODELSCOPE_CACHE",
    "pip": "PIP_CACHE_DIR",
    "uv": "UV_CACHE_DIR",
    "npm": "npm 缓存位置",
    "npm_config_cache": "npm_config_cache",
    "NuGet": "NUGET_PACKAGES",
    "Gradle": "GRADLE_USER_HOME",
    "Playwright": "PLAYWRIGHT_BROWSERS_PATH",
    "Cargo": "CARGO_HOME",
    "Yarn": "Yarn 缓存位置",
    "Go-cache": "GOCACHE",
    "Go-mod": "GOMODCACHE",
    "HF_HUB_CACHE": "HF_HUB_CACHE",
    "pnpm": "pnpm 存储目录",
    "NPM_CONFIG_STORE_DIR": "pnpm 存储目录",
    "Android": "ANDROID_AVD_HOME",
    "Conda": "Conda 包缓存位置",
    "CONDA_PKGS_DIRS": "CONDA_PKGS_DIRS",
    "Maven": "本地仓库位置",
}
# File markers only indicate existing work, never an application's current default.
DESIGN = {
    ".prproj": "Premiere Pro",
    ".aep": "After Effects",
    ".blend": "Blender",
    ".uproject": "Unreal Engine",
    ".drp": "DaVinci Resolve",
    ".flp": "FL Studio",
    ".skp": "SketchUp",
    ".psd": "Photoshop",
    ".sln": "Visual Studio",
    ".csproj": "Visual Studio / .NET",
    ".code-workspace": "VS Code 工作区",
    ".vueproj": "Vue 工程",
    ".iml": "JetBrains IDE",
    ".unity": "Unity",
    ".fig": "Figma 导出",
}
MARKERS = {
    "package.json": "Node.js",
    "pyproject.toml": "Python",
    "go.mod": "Go",
    "pom.xml": "Maven",
    "cargo.toml": "Rust",
    "cmakelists.txt": "CMake",
    "build.gradle": "Gradle",
    "settings.gradle.kts": "Gradle",
    "build.gradle.kts": "Gradle",
    "project.godot": "Godot",
    "requirements.txt": "Python",
    "setup.py": "Python",
    ".git": "Git 仓库",
}


def key_for(label):
    return next(
        (
            k
            for k in sorted(adapters.BASE, key=len, reverse=True)
            if label == k or label.startswith(k + "-")
        ),
        None,
    )


def row(app, kind, evidence, action, setting="", how=""):
    return dict(app=app, kind=kind, evidence=evidence, action=action, setting=setting, how=how)


def describe(label):
    key = key_for(label)
    a = adapters.describe([label])
    app, kind, evidence = a["app"], a["kind"], a["evidence"]
    if label == "Docker-desktop" or label.endswith("-components"):
        return row(app, kind, evidence, "keep", how="保留软件组件和配置。")
    if key == "DirectX":
        return row(
            app,
            "着色器缓存",
            evidence,
            "app",
            how="仅在 Windows 存储设置的临时文件中核对 DirectX 着色器缓存。游戏首次加载可能变慢。",
        )
    if key in SPECIAL or kind in STORAGE:
        setting, how = SPECIAL[key] if key in SPECIAL else STORAGE[kind]
        return row(app, kind, evidence, "move", TOOL_PATHS.get(key, setting), how)
    if key in ("Chrome", "Edge", "Brave", "Vivaldi"):
        return row(
            app,
            kind,
            evidence,
            "app",
            how="在浏览器按 Ctrl + Shift + Delete，仅勾选缓存的图片和文件，保留 Cookie、密码和历史记录。下次打开网页可能稍慢。",
        )
    if kind in CACHE_KINDS:
        return row(app, kind, evidence, "app", TOOL_PATHS.get(key, ""), a["advice"])
    return row(app, kind, evidence, "keep", how=a["advice"])


def configs(local, roaming, home, excluded, errors):
    """Read specific fields from small, plain, local preference files. No network paths."""

    def read(path, limit=512 * 1024):
        if (
            preferences.excluded(path, excluded)
            or preferences.protected(path)
            or not audit.plain(path)
        ):
            return None
        info = path.stat()
        if info.st_size > limit or info.st_nlink != 1:
            errors.append("limit")
            return None
        with path.open("rb") as stream:
            b = stream.read(limit + 1)
        if len(b) > limit:
            errors.append("limit")
            return None
        return b.decode("utf-8-sig")

    def children(path, pattern):
        if not preferences.excluded(path, excluded) and not preferences.protected(path):
            for child in adapters.children(path, pattern):
                if not preferences.excluded(child, excluded) and not preferences.protected(child):
                    yield child

    def sources():
        for app, base in (
            ("Chrome", "Google/Chrome"),
            ("Edge", "Microsoft/Edge"),
            ("Brave", "BraveSoftware/Brave-Browser"),
            ("Vivaldi", "Vivaldi"),
        ):
            for profile in children(local / base / "User Data", r"Default|Profile [0-9]+"):
                yield app, profile / "Preferences", "下载位置", "browser"
        for app, base in (("VS Code", "Code"), ("Cursor", "Cursor"), ("Windsurf", "Windsurf")):
            yield app, roaming / base / "User/settings.json", "files.dialog.defaultPath", "editor"
        for profile in children(roaming / "obs-studio/basic/profiles", r".+"):
            yield "OBS Studio", profile / "basic.ini", "录像保存位置", "obs"
        for ide in children(
            roaming / "JetBrains",
            r"(?:PyCharm|IntelliJIdea|IdeaIC|WebStorm|CLion|GoLand|Rider|RubyMine|PhpStorm)[a-z]*[0-9].*",
        ):
            for xml in ("recentProjects.xml", "other.xml", "ide.general.xml"):
                yield "JetBrains IDE", ide / "options" / xml, "defaultProjectDirectory", "ide"

    def paths(kind, text):
        if kind == "browser":
            yield json.loads(text).get("download", {}).get("default_directory")
        elif kind == "editor":
            yield json.loads(text).get("files.dialog.defaultPath")
        elif kind == "obs":
            cfg = configparser.ConfigParser(interpolation=None, strict=False)
            cfg.read_string(text)
            for section, name in (
                ("SimpleOutput", "FilePath"),
                ("AdvOut", "RecFilePath"),
                ("AdvOut", "FFFilePath"),
            ):
                yield cfg.get(section, name, fallback=None)
        elif kind == "ide":
            if "<!" in text:
                raise ValueError("Unsupported XML")
            for opt in ElementTree.fromstring(text).iter("option"):
                if opt.get("name") == "defaultProjectDirectory":
                    yield opt.get("value")

    for app, path, setting, kind in sources():
        try:
            text = read(path, 4 * 1024**2 if kind == "browser" else 512 * 1024)
            if not text:
                continue
            for value in paths(kind, text):
                if not isinstance(value, str) or not value:
                    continue
                value = value.replace("$USER_HOME$", str(home)).replace("${userHome}", str(home))
                if not re.match(r"^[A-Za-z]:[\\/]", value):
                    errors.append("invalid")
                    continue
                p = preferences.valid_path(value)
                if preferences.protected(p) or preferences.excluded(p, excluded):
                    continue
                how = "在对应配置中核对并改到其他盘，已有文件不会自动搬走。"
                if kind == "editor":
                    how = "这是文件对话框的起始位置。新建项目时仍需选择项目目录。"
                yield (
                    p,
                    row(
                        app,
                        "下载位置" if kind == "browser" else "保存位置",
                        "配置字段",
                        "setting",
                        setting,
                        how,
                    ),
                )
        except FileNotFoundError:
            continue
        except (
            ValueError,
            RecursionError,
            ElementTree.ParseError,
            configparser.Error,
            OSError,
            AttributeError,
        ):
            errors.append("unreadable")


def catalogue(excluded, projects):
    import space

    home = Path.home()
    local = Path(os.environ["LOCALAPPDATA"])
    roaming = Path(os.environ["APPDATA"])
    roots = dict(
        local=local, home=home, docs=space.setting(space.SHELL, "Personal", home / "Documents")
    )
    errors = []
    entries = {}

    def add(path, item):
        if (
            not audit.fixed(path)
            or path == Path(path.anchor)
            or preferences.excluded(path, excluded)
        ):
            return
        if path == home or any(s.casefold() in preferences.SECRET_NAMES for s in path.parts):
            return
        if item not in entries.setdefault(path, []):
            entries[path].append(item)

    for path, item in configs(local, roaming, home, excluded, errors):
        add(path, item)
    paths = space.locations(excluded)
    for label, path in sorted(
        paths.items(),
        key=lambda pair: (not ("-config" in pair[0] or pair[0].endswith("-registry")), pair[0]),
    ):
        if label == "LocalTemp" and path == paths.get("UserTemp"):
            continue
        item = describe(label)
        if any(
            existing["app"] == item["app"] and existing["kind"] == item["kind"]
            for existing in entries.get(path, ())
        ):
            continue
        add(path, item)
    for app, paths in specialists.ai_locations().items():
        for path, kind in paths:
            if path in entries:
                continue
            if app == "OpenClaw" and kind == "工作区":
                setting, how = SPECIAL["OpenClaw-workspace"]
                add(path, row(app, kind, "常见位置", "move", setting, how))
            elif kind in STORAGE:
                setting, how = STORAGE[kind]
                add(path, row(app, kind, "常见位置", "move", setting, how))
            else:
                add(
                    path,
                    row(
                        app,
                        kind,
                        "常见位置",
                        "keep",
                        how="保留会话、配置与运行环境，先核对软件用途。",
                    ),
                )
    for base, rel, app, key in PROJECT_ROOTS:
        add(
            roots[base] / rel,
            row(
                app,
                "工程目录",
                "常见位置",
                "project",
                key,
                "在软件中新建项目时核对目录。旧工程需保留素材引用和备份。",
            ),
        )
    for value in projects:
        add(
            Path(value),
            row(
                "已指定项目",
                "工程目录",
                "用户配置",
                "project",
                "新项目位置",
                "后续新建项目可选其他盘，现有源码和依赖需完整保留。",
            ),
        )
    return entries, len(errors)
