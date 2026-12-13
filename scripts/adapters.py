"""Read-only application discovery. Never expose on-disk profile names as labels."""

import os
import re
from pathlib import Path

from audit import plain

# Stable label -> (display name, category, data class)
BASE = {}


def register(category, kind, names):
    for key, title in names.items():
        BASE[key] = title, category, kind


register(
    "个人数据",
    "文件",
    {"Desktop": "桌面", "Videos": "视频", "Music": "音乐", "Pictures": "图片", "Downloads": "下载"},
)
register(
    "系统",
    "临时文件",
    {
        "LocalTemp": "本地临时文件",
        "UserTemp": "用户临时文件",
        "CrashDumps": "崩溃转储",
        "DirectX": "DirectX",
    },
)
register(
    "办公通讯",
    "聊天数据",
    {"Weixin": "微信", "WeChat": "微信（旧版）", "WeCom": "企业微信", "QQ": "QQ"},
)
register("虚拟化", "运行数据", {"WSL": "WSL", "Docker": "Docker Desktop"})
register(
    "AI 工具",
    "模型",
    {
        "Torch": "PyTorch",
        "Ollama": "Ollama",
        "ModelScope": "ModelScope",
        "HF": "Hugging Face",
        "HF_HUB_CACHE": "Hugging Face Hub",
        "LM-Studio": "LM Studio",
    },
)
register(
    "AI 工具",
    "运行数据",
    {"Codex": "Codex", "Codex-work": "Codex 工作区", "Codex-runtime": "Codex 运行环境"},
)
register("游戏", "混合数据", {"WeGame": "WeGame", "Steam": "Steam 网页数据"})
register(
    "浏览器",
    "缓存",
    {
        "Chrome": "Chrome",
        "Edge": "Edge",
        "Brave": "Brave",
        "Vivaldi": "Vivaldi",
        "Firefox": "Firefox",
    },
)
register(
    "开发工具",
    "依赖与缓存",
    {
        "VSCode": "VS Code",
        "Gradle": "Gradle",
        "Conda": "Conda",
        "CONDA_PKGS_DIRS": "Conda",
        "NuGet": "NuGet",
        "Playwright": "Playwright",
        "Go-cache": "Go 构建",
        "Go-mod": "Go 模块",
        "Yarn": "Yarn",
        "pnpm": "pnpm",
        "NPM_CONFIG_STORE_DIR": "pnpm",
        "npm": "npm",
        "npm_config_cache": "npm",
        "pip": "pip",
        "uv": "uv",
    },
)
register(
    "办公通讯",
    "应用组件",
    {"QQ-components": "QQ", "Weixin-components": "微信", "WeCom-components": "企业微信"},
)

# Fixed subdirectories only. Never walk a whole profile to search for a product.
ELECTRON = {
    "Cursor": ("Cursor", "Cursor", "开发工具"),
    "WindSurf": ("Windsurf", "Windsurf", "开发工具"),
    "Antigravity": ("Antigravity", "Antigravity", "开发工具"),
    "VSCode": ("Code", "VS Code", "开发工具"),
    "Slack": ("Slack", "Slack", "办公通讯"),
    "Discord": ("discord", "Discord", "办公通讯"),
    "Teams": ("Microsoft/Teams", "Teams 经典版", "办公通讯"),
    "Obsidian": ("obsidian", "Obsidian", "办公通讯"),
    "Notion": ("Notion", "Notion", "办公通讯"),
    "Postman": ("Postman", "Postman", "开发工具"),
}
FIXED = {
    "WeMeet": (
        "roaming",
        "Tencent/WeMeet/Global/Data/WebkitCacheData",
        "腾讯会议",
        "办公通讯",
        "网页缓存",
    ),
    "WeMeet-log": ("roaming", "Tencent/WeMeet/Global/Logs", "腾讯会议", "办公通讯", "日志"),
    "DingTalk": ("roaming", "DingTalk/Cache", "钉钉", "办公通讯", "缓存"),
    "Feishu": ("local", "LarkShell/Cache", "飞书", "办公通讯", "缓存"),
    "TeamsNew": (
        "local",
        "Packages/MSTeams_8wekyb3d8bbwe/LocalCache/Microsoft/MSTeams",
        "Teams",
        "办公通讯",
        "混合数据",
    ),
    "Zoom": ("roaming", "Zoom/logs", "Zoom", "办公通讯", "日志"),
    "WPS": ("local", "Kingsoft/WPS Office/Cache", "WPS Office", "办公通讯", "缓存"),
    "Spotify": ("local", "Spotify/Storage", "Spotify", "影音", "离线内容"),
    "CapCut": ("local", "CapCut/User Data/Cache", "CapCut", "影音", "缓存"),
    "Jianying": ("local", "JianyingPro/User Data/Cache", "剪映", "影音", "缓存"),
    "Netease": ("local", "Netease/CloudMusic/Cache", "网易云音乐", "影音", "缓存"),
    "OBS": ("roaming", "obs-studio/logs", "OBS Studio", "影音", "日志"),
    "Blender": ("local", "Blender Foundation/Blender", "Blender", "影音", "混合数据"),
    "NvidiaDX": ("local", "NVIDIA/DXCache", "NVIDIA DirectX", "游戏", "着色器缓存"),
    "NvidiaGL": ("local", "NVIDIA/GLCache", "NVIDIA OpenGL", "游戏", "着色器缓存"),
    "Intel": ("low", "Intel/ShaderCache", "Intel", "游戏", "着色器缓存"),
    "AMDDX": ("local", "AMD/DxCache", "AMD DirectX", "游戏", "着色器缓存"),
    "Unreal": (
        "local",
        "UnrealEngine/Common/DerivedDataCache",
        "Unreal Engine",
        "游戏",
        "构建缓存",
    ),
    "Unity": ("local", "Unity/cache", "Unity", "游戏", "构建缓存"),
    "Maven": ("home", ".m2/repository", "Maven", "开发工具", "依赖与缓存"),
    "Bun": ("home", ".bun/install/cache", "Bun", "开发工具", "依赖与缓存"),
    "Deno": ("local", "deno", "Deno", "开发工具", "混合数据"),
    "Cargo": ("home", ".cargo/registry", "Rust Cargo", "开发工具", "依赖与缓存"),
    "Rustup": ("home", ".rustup/toolchains", "Rustup", "开发工具", "工具链"),
    "Composer": ("local", "Composer/files", "Composer", "开发工具", "依赖与缓存"),
    "Poetry": ("local", "pypoetry/Cache", "Poetry", "开发工具", "混合数据"),
    "Android": ("home", ".android/avd", "Android 模拟器", "虚拟化", "虚拟设备"),
    "AndroidSDK": ("local", "Android/Sdk", "Android SDK", "开发工具", "工具链"),
    "VSCodeExt": ("home", ".vscode/extensions", "VS Code", "开发工具", "扩展"),
    "CursorExt": ("home", ".cursor/extensions", "Cursor", "开发工具", "扩展"),
    "EasyOCR": ("home", ".EasyOCR/model", "EasyOCR", "AI 工具", "模型"),
    "PaddleOCR": ("home", ".paddleocr", "PaddleOCR", "AI 工具", "模型"),
    "Whisper": ("home", ".cache/whisper", "Whisper", "AI 工具", "模型"),
    "HonorAI": ("program", "Honor/HNInferServer/Models", "荣耀本地 AI", "AI 工具", "预装模型"),
}
ENV = {
    "Cargo": ("CARGO_HOME", "registry"),
    "Rustup": ("RUSTUP_HOME", "toolchains"),
    "Android": ("ANDROID_AVD_HOME", ""),
    "AndroidSDK": ("ANDROID_HOME", ""),
    "Bun": ("BUN_INSTALL_CACHE_DIR", ""),
    "Deno": ("DENO_DIR", ""),
    "Composer": ("COMPOSER_CACHE_DIR", "files"),
    "Poetry": ("POETRY_CACHE_DIR", ""),
}
for key, (_, title, category) in ELECTRON.items():
    BASE[key] = title, category, "缓存"
for key, (_, _, title, category, kind) in FIXED.items():
    BASE[key] = title, category, kind
register("游戏", "网页缓存", {"WeGameWeb": "WeGame", "Epic": "Epic Games"})
register("开发工具", "缓存", {"JetBrains": "JetBrains"})
register("开发工具", "日志", {"JetBrainsLog": "JetBrains"})

ENV_HINTS = {
    "pip": "PIP_CACHE_DIR",
    "uv": "UV_CACHE_DIR",
    "Torch": "TORCH_HOME",
    "HF": "HF_HOME",
    "Ollama": "OLLAMA_MODELS",
    "Codex": "CODEX_HOME",
    "UserTemp": "TEMP",
    "Gradle": "GRADLE_USER_HOME",
    "Go-cache": "GOCACHE",
    "Go-mod": "GOMODCACHE",
    "Yarn": "YARN_CACHE_FOLDER",
    "NuGet": "NUGET_PACKAGES",
    "Playwright": "PLAYWRIGHT_BROWSERS_PATH",
    "ModelScope": "MODELSCOPE_CACHE",
}
ENV_HINTS.update({k: v[0] for k, v in ENV.items()})
HINTS = {
    "聊天数据": "在应用的存储设置中核对聊天文件，迁移前独立备份。",
    "文件": "检查个人文件，按需更改保存位置。",
    "日志": "先确认排障已结束，优先使用应用内清理。",
    "模型": "核对仍在使用的模型，优先更改模型管理器的目录。",
    "工具链": "通过工具链管理器卸载旧版本，避免手动搬动。",
    "扩展": "在编辑器中卸载不用的扩展。",
    "混合数据": "可能含设置或离线数据，勿整目录清空。",
    "应用组件": "建议保留，使用应用内存储管理。",
    "运行数据": "请使用应用支持的迁移方式。",
    "预装模型": "建议保留，手动移动可能影响系统功能。",
    "临时文件": "仅核对清理预览中的文件。",
    "虚拟设备": "在设备管理器中检查镜像和快照。",
    "离线内容": "先确认离线下载需求，再从应用内管理。",
    "着色器缓存": "可重新生成，建议由驱动或系统管理。",
    "依赖与缓存": "先核对离线构建需求，再用包管理器管理。",
}


def children(root, pattern):
    try:
        if plain(root):
            for child in sorted(root.iterdir()):
                try:
                    if re.fullmatch(pattern, child.name, re.I) and plain(child) and child.is_dir():
                        yield child
                except OSError:
                    continue
    except OSError:
        return


def discover(home, local, roaming, exclude=()):
    from preferences import excluded

    def allowed(root, pattern):
        if not excluded(root, exclude):
            yield from children(root, pattern)

    paths = {}
    roots = {
        "home": home,
        "local": local,
        "roaming": roaming,
        "low": home / "AppData/LocalLow",
        "program": Path(os.getenv("ProgramFiles", "C:/Program Files")),
    }
    for label, (base, relative, *_) in FIXED.items():
        path = roots[base] / relative
        if label in ENV:
            var, end = ENV[label]
            if os.getenv(var):
                path = Path(os.environ[var]) / end
        paths[label] = path
    for label, (base, *_) in ELECTRON.items():
        for leaf in ("Cache", "Code Cache", "GPUCache", "CachedData"):
            paths[f"{label}-{leaf}"] = roaming / base / leaf
    for browser, base in (
        ("Brave", "BraveSoftware/Brave-Browser/User Data"),
        ("Vivaldi", "Vivaldi/User Data"),
    ):
        for i, profile in enumerate(allowed(local / base, r"Default|Profile [0-9]+")):
            for leaf in ("Cache", "Code Cache", "GPUCache"):
                paths[f"{browser}-{i}-{leaf}"] = profile / leaf
    for i, profile in enumerate(allowed(local / "Mozilla/Firefox/Profiles", r".+")):
        paths[f"Firefox-{i}"] = profile / "cache2"
    for i, product in enumerate(allowed(local / "JetBrains", r"[A-Za-z]+[0-9].*")):
        paths[f"JetBrains-{i}"] = product / "caches"
        paths[f"JetBrainsLog-{i}"] = product / "log"
    for i, folder in enumerate(allowed(roaming / "Tencent/WeGame", r"qbcore[0-9]+")):
        paths[f"WeGameWeb-{i}"] = folder / "cache"
    for i, folder in enumerate(allowed(local / "EpicGamesLauncher/Saved", r"webcache(?:_[0-9]+)?")):
        paths[f"Epic-{i}"] = folder
    return paths


def describe(labels):
    # All returned strings come from the catalogue, never profile names.
    for label in sorted(
        labels, key=lambda k: ("-config" not in k, not k.endswith("-registry"), -len(k))
    ):
        key = next(
            (
                k
                for k in sorted(BASE, key=len, reverse=True)
                if label == k or label.startswith(k + "-")
            ),
            None,
        )
        if not key:
            continue
        title, category, kind = BASE[key]
        evidence = "常见位置"
        if label.endswith("-registry"):
            evidence = "系统设置"
        elif "-config" in label or key == "WSL" and label != "WSL-standard":
            evidence = "应用配置"
        elif key in (
            "CONDA_PKGS_DIRS",
            "HF_HUB_CACHE",
            "npm_config_cache",
            "NPM_CONFIG_STORE_DIR",
        ) or (key in ENV_HINTS and os.getenv(ENV_HINTS[key])):
            evidence = "环境变量"
        if key in (
            "Chrome",
            "Edge",
            "Vivaldi",
            "Brave",
            "Firefox",
            "Cursor",
            "VSCode",
            "Antigravity",
            "WindSurf",
            "Slack",
            "Discord",
            "Postman",
            "Obsidian",
            "Notion",
            "Teams",
        ):
            for suffix, subtype in (
                ("Code Cache", "代码缓存"),
                ("GPUCache", "GPU 缓存"),
                ("CachedData", "编译缓存"),
            ):
                if label.endswith(suffix):
                    kind = subtype
                    break
        return dict(
            app=title,
            category=category,
            kind=kind,
            evidence=evidence,
            advice=APP_HINTS.get(key, HINTS.get(kind, "优先使用软件内置的缓存管理功能。")),
        )
    return dict(
        app="其他目录",
        category="其他",
        kind="待核对",
        evidence="候选位置",
        advice="核对用途后再决定。",
    )


# Advice applies only to the named subtree, never to the whole application.
APP_HINTS = {
    "WeMeet": "在腾讯会议内核对缓存，保留录制文件和会议资料。",
    "WeGameWeb": "网页数据可能含登录状态，请在 WeGame 内管理。",
    "Epic": "退出 Epic 后通过启动器管理缓存，保留游戏库。",
    "Firefox": "通过 Firefox 的隐私设置管理缓存，保留书签及登录数据。",
    "Chrome": "在 Chrome 中选择缓存的图片和文件，保留登录信息。",
    "Edge": "在 Edge 中管理缓存，保留 Cookie 和密码。",
    "Docker": "使用 Docker Desktop 管理镜像与磁盘位置。",
    "WSL": "请用 WSL 支持的导出与迁移流程，勿直接移动磁盘文件。",
    "Android": "在 Android Studio 设备管理器中检查镜像和快照。",
    "JetBrains": "优先在 IDE 内管理缓存，避免影响本地历史。",
    "Maven": "移除前确认私有依赖可以重新获取。",
    "Unity": "优先在 Unity 的包管理器中核对缓存位置。",
    "HF": "模型可能被项目共享，请先核实依赖。",
    "Ollama": "通过 Ollama 核实已安装模型，勿直接删除模型分块。",
    "CapCut": "先在剪辑软件中检查缓存，保留工程和草稿。",
    "Jianying": "先在剪映中检查缓存，保留工程和草稿。",
}
