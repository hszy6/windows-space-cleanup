"""Shared, offline storage preferences. Neither discovery nor planning writes a baseline."""

import re
from collections import Counter
from pathlib import Path

import migration as mg
from migration import require

APPS = {
    "downloads": "Windows 下载",
    "pictures": "图片",
    "music": "音乐",
    "videos": "视频",
    "chrome": "Chrome",
    "edge": "Edge",
    "wechat": "微信",
    "wecom": "企业微信",
    "qq": "QQ",
    "codex": "Codex",
    "pip": "pip",
    "npm": "npm",
    "uv": "uv",
    "go": "Go",
    "gradle": "Gradle",
    "nuget": "NuGet",
    "ollama": "Ollama",
    "hf": "Hugging Face",
    "jetbrains": "JetBrains",
    "vscode": "VS Code",
    "cursor": "Cursor",
    "obs": "OBS",
    "capcut": "CapCut",
    "jianying": "剪映",
    "premiere": "Premiere Pro",
    "projects": "已有开发项目",
    "wsl": "WSL",
    "docker": "Docker",
    "visualstudio": "Visual Studio",
}
CATEGORIES = {
    "projects": "开发项目",
    "workspace": "日常工作",
    "cache": "开发缓存",
    "models": "AI 模型",
    "downloads": "下载",
    "apps": "软件数据",
    "creative": "创作",
    "virtual": "虚拟环境",
    "pictures": "图片",
    "music": "音乐",
    "videos": "视频",
    "backup": "备份",
    "temp": "临时文件",
}
PRESETS = {
    "all": [],
    "developer": ["cache", "models", "projects", "workspace"],
    "creator": ["creative", "downloads", "pictures", "videos", "music"],
}
NAMES = {"legacy": "wechat", "ide": "jetbrains", "codex": "codex", "project": "projects"}
SPECIFIC = {
    "clone-code": "vscode",
    "clone-cursor": "cursor",
    "draft-jianyingpro": "jianying",
    "draft-capcut": "capcut",
}


def family(key, field):
    if field == "PremiereProject":
        return "premiere"
    prefix = key.split("-", 1)[0]
    return SPECIFIC.get(key, NAMES.get(prefix, prefix))


def app_id(b):
    if b.field == "ExistingProject":
        name = b.app.split(" · ")[0]
        return {"Visual Studio": "visualstudio", "Projects": "projects"}.get(name, "jetbrains")
    return family(b.key, b.field)


def checked(profile):
    require(
        type(profile) is dict and set(profile) == {"protect", "mute", "groups"},
        "Invalid preferences",
    )
    result = {}
    for key, values in profile.items():
        choices = CATEGORIES if key == "groups" else APPS
        require(
            type(values) is list
            and len(values) <= len(choices)
            and all(type(x) is str and x in choices for x in values)
            and len(values) == len(set(values)),
            "Unknown or duplicate preference",
        )
        result[key] = sorted(values)
    return result


def current(db):
    return checked(
        next(
            (
                b["profile"]
                for b in reversed(db["stack"])
                if "profile" in b and b["status"] == "applied"
            ),
            dict(groups=[], protect=[], mute=[]),
        )
    )


def revision(db):
    return mg.signature(
        [db["rules"], current(db), db["stack"][-1]["batch"] if db["stack"] else None]
    )


def excluded(profile, app, group):
    if app not in APPS or app in profile["protect"]:
        return "protect"
    if app in profile["mute"]:
        return "mute"
    if profile["groups"] and group not in profile["groups"]:
        return "scope"
    return ""


def snapshot(bindings):
    # Only opaque IDs are retained for unselected apps. No paths, file lists or config values.
    return sorted(mg.signature(b.key)[:32] for b in bindings)


def decorate(result, db, profile, expected):
    """Compare with the most recent confirmed batch, never infer an installation time."""
    baseline = next(
        (b["seen"] for b in reversed(db["stack"]) if "seen" in b and b["status"] == "applied"), None
    )
    known = set(baseline or ())
    matched = set(db["stack"][-1].get("matched", ())) if db["stack"] else set()
    counts = Counter()
    present = set()
    for row in result["rows"]:
        key = row["key"]
        present.add(key)
        app = row.get("family") or APP_NAMES.get(row["app"].casefold())
        skip = excluded(profile, app, "apps" if row["group"] == "chat" else row["group"])
        row.update(family=app, skip=skip, event="")
        if skip:
            row["drift"] = False
            continue
        if row.get("drift") or (mg.signature(key)[:32] in matched and row["status"] != "matched"):
            row["event"] = "reset" if row["status"] in ("ready", "busy", "conflict") else "review"
        elif key not in expected and baseline is not None and mg.signature(key)[:32] not in known:
            if row["status"] in ("ready", "busy", "conflict"):
                row["event"] = "new"
        if row["event"]:
            counts[row["event"]] += 1
    for key, item in expected.items():
        if key not in present and not excluded(
            profile, item.get("family", family(key, item["field"])), item["group"]
        ):
            counts["missing"] += 1
    result.update(baseline=baseline is not None, events=dict(counts))
    notes = []
    for n in result["notes"]:
        kind = n["kind"]
        app = {"account": "codex", "chat": APP_NAMES.get(n["app"].casefold())}.get(kind, kind)
        group = {
            "account": "workspace",
            "chat": "apps",
            "visualstudio": "projects",
            "premiere": "creative",
        }.get(kind, "virtual")
        if not excluded(profile, app, group):
            notes.append(n)
    result["notes"] = notes
    if result.get("startup") and "changed" in result["startup"]:
        result["startup"]["changed"] = sum(counts[k] for k in ("review", "reset", "missing"))


def summary(old, new, en=False):
    if old == new:
        return ""
    parts = []
    for field, zh, english in (
        ("groups", "适用范围", "Scope"),
        ("protect", "禁止更改", "Protected"),
        ("mute", "不再提醒", "Muted"),
    ):
        if old[field] == new[field]:
            continue
        lookup = CATEGORIES if field == "groups" else APPS
        items = ", ".join((k if en else lookup[k]) for k in new[field])
        if not items:
            items = ("All" if en else "全部") if field == "groups" else ("None" if en else "无")
        parts.append((english if en else zh) + "  " + items)
    return "\n" + "\n".join(parts)


def merge(
    profile,
    dirs,
    defaults,
    *,
    locations=None,
    groups=None,
    protect=(),
    mute=(),
    unprotect=(),
    unmute=(),
):
    result = checked(profile)
    updated = dict(dirs)
    for k, raw in (locations or {}).items():
        require(k in defaults and isinstance(raw, str), "Unknown location")
        updated[k] = (
            str(Path(raw.upper() + "\\") / defaults[k]) if re.fullmatch("[A-Za-z]:", raw) else raw
        )
    for key, add, remove in (("protect", protect, unprotect), ("mute", mute, unmute)):
        require(
            not set(add) & set(remove) and all(x in APPS for x in [*add, *remove]),
            "Conflicting or unknown app",
        )
        result[key] = sorted((set(result[key]) | set(add)) - set(remove))
    if groups is not None:
        result["groups"] = list(groups)
    return checked(result), updated


# This is a small local sentence grammar. Codex supplies structured fields to merge()
# for open-ended requests. Never guess which clauses were safe to omit.
ALIASES = {
    "项目": "projects",
    "项目文件": "projects",
    "工作区": "workspace",
    "缓存": "cache",
    "工具缓存": "cache",
    "模型": "models",
    "下载文件": "downloads",
    "下载目录": "downloads",
    "创作工程": "creative",
    "照片": "pictures",
    **{v.replace(" ", ""): k for k, v in CATEGORIES.items()},
}
APP_NAMES = {v.replace(" ", "").casefold(): k for k, v in APPS.items()}
APP_NAMES.update({k: k for k in APPS})
APP_NAMES.update(
    {
        "微信电脑版": "wechat",
        "企微": "wecom",
        "照片": "pictures",
        "下载": "downloads",
        "剪映专业版": "jianying",
    }
)
ROLES = {
    "程序员": "developer",
    "开发者": "developer",
    "创作者": "creator",
    "视频创作者": "creator",
    "通用": "all",
    "全部软件": "all",
}
INVALID = "这句话还不能完整识别，请分句填写或用下方选项 / Unrecognized or conflicting preferences"


def sentence(text, profile, dirs, defaults, *, focus=None):
    require(type(text) is str and 0 < len(text) <= 480, INVALID)
    locations = {}
    groups = None
    protect, mute = [], []
    for part in re.split(r"[,，。；;\n]", text.strip().rstrip("。")):
        part = re.sub(r"[ \t]", "", part).replace("ai模型", "AI模型")
        role = part.removeprefix("我是")
        if role in ROLES:
            require(groups is None, INVALID)
            groups = PRESETS[ROLES[role]]
            continue
        guard = re.fullmatch(r"(?:保护|不动|不要动|不改|不要改|不再提醒|忽略)(.+)", part)
        suffix = re.fullmatch(r"(.+?)(?:不要动|不动|不要改|不改|不再提醒)", part)
        if guard or suffix:
            names = (guard or suffix)[1]
            target = mute if "不再提醒" in part or part.startswith("忽略") else protect
            for name in re.split(r"和|、", names):
                require(name.casefold() in APP_NAMES, INVALID)
                target.append(APP_NAMES[name.casefold()])
            continue
        if part.startswith(("只处理", "只调整", "只管")):
            require(groups is None, INVALID)
            groups = []
            for name in re.split(r"和|、", re.sub(r"^只(?:处理|调整|管)", "", part)):
                require(name in ALIASES, INVALID)
                groups.append(ALIASES[name])
            continue
        match = re.fullmatch(
            r"(.+?)(?:全部|都)?(?:放到|放在|存到|存入|放|用|改到|改为|到)([a-zA-Z])盘", part
        )
        require(match, INVALID)
        for name in re.split(r"和|、", match[1]):
            require(name in ALIASES and ALIASES[name] not in locations, INVALID)
            locations[ALIASES[name]] = match[2].upper() + ":"
    effective = profile["groups"] if groups is None else groups
    require(not effective or set(locations).issubset(effective), INVALID)
    if focus is not None:
        focus.extend(locations)
    return merge(
        profile, dirs, defaults, locations=locations, groups=groups, protect=protect, mute=mute
    )
