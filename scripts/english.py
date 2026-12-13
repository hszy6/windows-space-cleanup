"""Fixed interface labels for offline reports. Never translate user paths."""

import json
import re

LABELS = {
    "空间助手": "Space Cleanup",
    "离线快照 · 只读": "Offline snapshot · Read only",
    "切换语言": "Switch language",
    "深色模式": "Dark mode",
    "打印 / 保存 PDF": "Print / Save PDF",
    "此离线报告需要启用浏览器本地 JavaScript 才能显示图表。": "Enable JavaScript to view this offline report.",
    "磁盘空间报告": "Disk space report",
    "空间优化计划": "Space optimization plan",
    "优化策略": "Strategy",
    "保守模式": "Conservative",
    "均衡模式": "Balanced",
    "深度优化模式": "Deep review",
    "空间矩形树图": "Storage treemap",
    "根目录": "Root",
    "返回上级": "Up one level",
    "可用空间趋势": "Free space over time",
    "历史磁盘": "Drive history",
    "目录占用排行": "Largest folders",
    "排行磁盘": "Ranking drive",
    "仅展示已统计的非空目录，最多 8 项。排除重复的子目录。条形长度以本组最大值为基准。": "Up to eight nonempty folders, excluding nested entries. Bars scale to the largest folder shown.",
    "清理预览": "Cleanup preview",
    "未执行删除": "Nothing deleted",
    "临时文件的递归结果已包含顶层。默认先隔离，同盘隔离不会释放空间。请核对保留期和候选清单。": "Recursive temp figures include the top level. Same-drive quarantine keeps using space. Review file ages and candidates first.",
    "应用与目录明细": "Apps and folders",
    "搜索应用或数据类型": "Search apps or data types",
    "磁盘": "Drive",
    "类别": "Category",
    "建议风险": "Risk level",
    "全部风险": "All risks",
    "低风险": "Low risk",
    "一般风险": "Moderate risk",
    "较高风险": "High risk",
    "保护区域": "Protected",
    "排序": "Sort",
    "占用从高到低": "Largest first",
    "应用名称": "App name",
    "重置": "Reset",
    "应用 / 目录": "App / folder",
    "位置": "Location",
    "识别依据": "Source",
    "逻辑大小": "Logical size",
    "建议与说明": "Guidance",
    "没有匹配的目录，请更换筛选条件。": "No matches. Try different filters.",
    "目录大小不等同于可释放空间。硬链接、压缩、稀疏文件和扫描期间的写入可能影响统计。": "Logical size may differ from reclaimable space due to hard links, compression, sparse files or concurrent writes.",
    "未统计": "Unknown",
    "没有可展示的非空目录。": "No nonempty folders to display.",
    "扫描时间": "Scanned",
    "含用户目录深度分析": "User profile included",
    "含指定目录分析": "Selected folder included",
    "常用位置分析": "Common locations",
    "包含私人路径 · 仅供本机查看": "Private paths included · Local use only",
    "已隐藏路径和个人文件名": "Paths and personal filenames hidden",
    "已用": "Used",
    "可用空间": "Free space",
    "总计": "Total",
    "未读取到固定磁盘信息。": "No fixed drives available.",
    "可用空间已到警戒线，请先核对大文件和备份。": "Free space is below the reserve. Review large files and backups.",
    "短期用量突增，检查最近的下载、安装或导入。": "Recent usage spike. Check downloads, installations and imports.",
    "本期增长明显超过历史基线，请核对增长目录。": "Growth exceeds the historical baseline. Review changed folders.",
    "按近期走势，可能在 30 天内触及警戒线。": "Usage may reach the reserve within 30 days.",
    "可用空间折线图": "Free space chart",
    "目前只有本次读数。分不同日期使用": "Only one reading. Use",
    "记录快照后，这里会出现趋势线。": "on different days to show a trend.",
    "区间用量变化": "Usage change",
    "近期用量变化 / 天": "Daily growth",
    "预计触及警戒线": "Time to reserve",
    "已触及": "Reached",
    "暂不估算": "Insufficient data",
    "天": "days",
    "较今日已存快照": "Since the last reading today",
    "查看": "View",
    "次读数": "readings",
    "观察期内的目录用量变化": "Folder changes during the period",
    "暂无可比的目录变化。": "No comparable changes.",
    "仅比较完整且未重复统计的候选目录。目录变化不代表整盘变化的全部原因。": "Only complete, non-overlapping entries are compared. Other data also affects disk usage.",
    "可用空间警戒线": "Free space reserve",
    "近期速率至少需要 4 个读数、跨越 72 小时。预测仅作参考。": "Rates require at least four readings over 72 hours. Estimates only.",
    "检查容量": "Check capacity",
    "本次未触发预警": "No alerts",
    "历史不可用，仅展示当前读数": "History unavailable. Current reading only",
    "已保存今日快照": "Snapshot saved today",
    "本次未保存快照": "Snapshot not saved",
    "最近": "Last",
    "天 · 按实际采样时间绘制": "days · Actual sample times",
    "未获取磁盘读数": "No disk measurements",
    "第": "Group",
    "组 ·": " ·",
    "份": "copies",
    "多余副本": "Extra copies",
    "所在盘": "Drives",
    "路径已隐藏。需要定位文件时，可在本机用": "Paths hidden. Run again locally with",
    "重新扫描。": "to locate files.",
    "重复文件核对": "Duplicate files",
    "仅检测 · 未删除": "Detection only · Nothing deleted",
    "相同内容": "Identical content",
    "组": "groups",
    "多余副本逻辑大小": "Extra logical size",
    "完整哈希": "Fully hashed",
    "个文件": "files",
    "检查": "Checked",
    "个指定目录中不小于": "folders for files of at least",
    "的文件。跳过": ". Skipped",
    "个硬链接或重复标识、": "hard links or duplicate IDs,",
    "个特殊项，读取异常": "special items. Read errors",
    "项。": "items.",
    "本次范围内未发现符合条件的重复组。": "No matching groups in scope.",
    "按多余副本逻辑大小排列，显示": "Sorted by redundant size. Showing",
    "组。仅比对主数据流。相同内容可能属于备份或不同项目，不能据此直接删除。": "groups. Only primary streams are compared. Identical files may be backups or shared across projects. Review before acting.",
    "全部磁盘": "All drives",
    "开发项目与构建产物": "Developer projects and build outputs",
    "个项目 ·": "projects ·",
    "个目录": "folders",
    "按源码修改时间提示复核，阈值": "Review source age after",
    "天。跳过": "days. Skipped",
    "项，读取异常": "items. Read errors",
    "源码活跃度未知": "Source activity unknown",
    "最近源码修改距今": "Last source edit, days ago",
    "建议复核": "Review suggested",
    "部分统计": "Partial",
    "未发现符合项目标记的构建目录。": "No matching build folders.",
    "修改时间不能证明项目已废弃。请先核对依赖、私有包、构建脚本和未提交文件，不会自动删除。": "Age alone cannot establish abandonment. Review dependencies, private packages, builds and local edits. Nothing is deleted.",
    "工具与运行环境": "tools and runtimes",
    "项": "items",
    "仅分析目录占用。会话、插件和模型可能由多个项目共用。": "Folder sizes only. Sessions, plugins and models may be shared.",
    "未遍历链接或无法访问": "Link skipped or inaccessible",
    "未在常见位置发现数据。": "No data at common locations.",
    "另有": "Also missing",
    "个候选位置未找到。此处与应用明细可能重叠。": "candidate locations. Figures may overlap app details.",
    "暂无统计": "No figures",
    "可预览组的候选大小 · 已排除重复项": "Candidate size · Overlap removed",
    "项 ·": "items ·",
    "应用运行中": "App running",
    "无法核实进程": "Process check unavailable",
    "路径不适用": "Not applicable",
    "部分跳过": "Some skipped",
    "用户目录深度分析": "User profile breakdown",
    "跳过链接或离线项": "Skipped links or offline items",
    "个，按配置排除": ", exclusions",
    "项，读取失败": ", read errors",
    "项，已去重": ", deduplicated",
    "个硬链接。此视图与应用明细有重叠。": "hard links. Totals overlap app details.",
    "大文件排行 ·": "Largest files ·",
    "完整路径": "Full paths",
    "仅显示所属分组": "Groups only",
    "用户目录不可用，已跳过深度分析。": "Profile unavailable. Deep scan skipped.",
    "全部类别": "All categories",
    "排除目录": "Excluded",
    "已排除整盘": "Drive root excluded",
    "链接或离线": "Link or offline",
    "无法访问": "Inaccessible",
    "类型不符": "Wrong type",
    "非本地路径": "Nonlocal path",
    "跳过": "Skipped",
    "含于上级": "Included in parent",
    "个候选位置未找到。常见位置仅供核对，不代表已确认安装。箭头指向链接目标；上级目录可能包含子项，勿直接相加。": "locations. Common locations do not prove installation. Arrows indicate link targets. Do not sum nested entries.",
    "浅色模式": "Light mode",
    "紧张": "Critical",
    "关注": "Watch",
    "充足": "Good",
    "容量评分": "Capacity score",
    "参考警戒线": "Reserve",
    "只评估空间压力与增长趋势，不检测硬件。": "Based on free space and growth only. This is not a hardware diagnostic.",
    "核对后隔离": "Review and quarantine",
    "核对保存位置并迁移": "Review and relocate",
    "通过应用迁移": "Move through the app",
    "在应用内核对缓存": "Review app cache",
    "先核对候选。跨盘隔离可立即腾出空间，同盘需另行确认永久清除。": "Check candidates first. Cross-drive quarantine can free space immediately. Same-drive copies require separate permanent removal.",
    "独立备份并验证目标，使用系统支持的位置设置，确认无误后再释放原件。": "Back up and verify the destination. Use supported location settings. Release originals only after verification.",
    "先独立备份，核对应用存储设置和共享依赖。不要直接移动软件目录。": "Make a backup and check app settings and shared dependencies. Do not move app directories directly.",
    "缓存可能需要重新下载，未计入预计收益。": "Caches may need downloading again. Excluded from estimated gains.",
    "已纳入": "Included",
    "人工复核": "Manual review",
    "无可用目标盘": "No destination",
    "目标空间不足": "Insufficient space",
    "目标已满足": "Goal already met",
    "仅逻辑大小": "Logical only",
    "当前可用": "Free now",
    "目标可用": "Free space goal",
    "预计增加": "Potential gain",
    "预计操作后": "Projected free",
    "预留": "Reserve",
    "仍差": "Still needed",
    "预计可达到目标": "Goal within reach",
    "当前已达到目标": "Goal already reached",
    "只读模拟": "Read-only estimate",
    "蓝色为当前可用量，绿色为潜在收益，竖线为目标。跨盘隔离预计即时释放": "Blue shows current space, green potential gains and the line the target. Immediate gain from cross-drive quarantine",
    "各盘需预留": "Required on each drive",
    "增量估算，请完整复扫。": "Estimated from cache. Run a fresh scan. ",
    "预计收益以完成核验并另行确认释放原件为前提。逻辑大小与实际释放量可能不同。没有自动执行操作。": "Estimates assume verification and separate approval to release originals. Actual gains may vary. No actions have run.",
    "本策略下暂无可用候选。": "No candidates for this strategy.",
    "隔离区不可用，请运行 doctor": "Quarantine unavailable. Run doctor",
    "隔离区已统计": "Quarantine usage",
    "提醒线": "Alert at",
    "已达提醒线": "Threshold reached",
    "到期复核": "Review due",
    "批 · 中断": "batches · Interrupted",
    "批 · 未知": "batches · Unknown",
    "批": "batches",
    "遍历": "Scanned",
    "个工作线程": "workers",
    "增量估算，复用": "Incremental estimates, reused",
    "项。精确核对请重新完整扫描。": "items. Run a fresh scan for confirmation.",
    "隔离与扫描状态": "Quarantine and scanning",
    "清理前后对比": "Before and after",
    "用量": "Usage",
    "磁盘缺失、容量或标识变化，无法比较": "Drive missing or changed. Cannot compare.",
    "可用空间变化包含同期其他程序的写入。目录只对比两次均完整统计的匹配项。": "Free space reflects concurrent writes. Only complete matching folders are compared.",
    "本层文件": "Files here",
    "其他未展开目录": "Other folders",
    "更多 · 见列表": "More in list",
    "没有非空文件": "No nonempty files",
    "面积代表逻辑大小。选择色块或列表可进入子目录。共": "Area represents logical size. Choose a tile or list entry to drill down. Total",
    "个文件，跳过": "files, skipped",
    "自定义目录名已隐藏。": "Custom names hidden.",
}
LABELS.update(
    {
        "虚拟磁盘": "Virtual disk",
        "会话": "Sessions",
        "插件": "Plugins",
        "运行环境": "Runtime",
        "工作区": "Workspace",
        "会话与配置": "Sessions and settings",
        "数据集": "Datasets",
        "构建输出": "Build output",
        "打包输出": "Package output",
        "示例报告 · 全部为模拟数据": "Sample report · Synthetic data only",
        "生成时间": "Generated",
        "AI 工具": "AI tools",
        "Android 模拟器": "Android emulator",
        "Codex 工作区": "Codex workspace",
        "Codex 运行环境": "Codex runtime",
        "Go 构建": "Go build",
        "Go 模块": "Go modules",
        "Steam 网页数据": "Steam web data",
        "Teams 经典版": "Teams classic",
        "下载": "Downloads",
        "个人数据": "Personal data",
        "临时文件": "Temporary files",
        "企业微信": "WeCom",
        "依赖与缓存": "Dependencies and cache",
        "剪映": "Jianying",
        "办公通讯": "Productivity and communication",
        "图片": "Pictures",
        "崩溃转储": "Crash dumps",
        "工具链": "Toolchains",
        "应用组件": "App components",
        "开发工具": "Developer tools",
        "影音": "Media",
        "微信": "WeChat",
        "微信（旧版）": "WeChat (legacy)",
        "扩展": "Extensions",
        "文件": "Files",
        "日志": "Logs",
        "本地临时文件": "Local temp",
        "构建缓存": "Build cache",
        "桌面": "Desktop",
        "模型": "Models",
        "浏览器": "Browsers",
        "混合数据": "Mixed data",
        "游戏": "Games",
        "用户临时文件": "User temp",
        "着色器缓存": "Shader cache",
        "离线内容": "Offline content",
        "系统": "System",
        "缓存": "Cache",
        "网易云音乐": "NetEase Music",
        "网页缓存": "Web cache",
        "聊天数据": "Chat data",
        "腾讯会议": "Tencent Meeting",
        "荣耀本地 AI": "Honor local AI",
        "虚拟化": "Virtualization",
        "虚拟设备": "Virtual devices",
        "视频": "Videos",
        "运行数据": "Runtime data",
        "钉钉": "DingTalk",
        "音乐": "Music",
        "预装模型": "Preinstalled models",
        "飞书": "Feishu",
        "应用数据": "App data",
        "文档": "Documents",
        "根目录文件": "Root files",
        "其他目录": "Other folder",
        "扫描目录": "Scan root",
        "常见位置": "Known location",
        "应用配置": "App configuration",
        "系统设置": "System settings",
        "环境变量": "Environment variable",
        "候选位置": "Possible location",
        "待核对": "Unverified",
        "其他": "Other",
        "代码缓存": "Code cache",
        "GPU 缓存": "GPU cache",
        "编译缓存": "Compiler cache",
        "临时文件 · 顶层": "Temp · top level",
        "临时文件 · 含子目录": "Temp · recursive",
        "容量评分": "Capacity score",
        "优化方案": "Optimization plan",
        "方案步骤": "Plan step",
        "磁盘": "Disk",
        "应用目录": "App folders",
        "清理预览": "Cleanup preview",
        "目录树": "Folder tree",
        "开发项目": "Projects",
        "前后对比": "Comparison",
        "目录用量变化": "Folder changes",
        "用户目录": "User profile",
        "大文件": "Large files",
        "重复组": "Duplicate groups",
        "预警": "Alerts",
        "趋势用量变化": "Usage trends",
        "历史": "History",
        "分区": "Section",
        "名称": "Name",
        "字节": "Bytes",
        "文件数": "File count",
        "风险": "Risk",
        "路径": "Path",
        "节点": "Node",
        "父节点": "Parent",
        "之前可用字节": "Free bytes before",
        "之后可用字节": "Free bytes after",
        "可用变化": "Free delta",
        "用量变化": "Usage delta",
        "观测时间": "Observed at",
        "数据类型": "Type",
        "建议": "Advice",
        "其他属性 JSON": "Metadata JSON",
        "已识别路径入口，未遍历目标。请核对实际位置。": "Link detected. Verify its destination. The target was not scanned.",
        "未能读取，请在应用内确认实际位置。": "Unreadable. Check the location in the app.",
        "优先使用软件内置的缓存管理功能。": "Use the app’s built-in cache controls.",
        "核对用途后再决定。": "Verify the contents first.",
    }
)


def translations():
    from adapters import APP_HINTS, HINTS

    hints = {
        "聊天数据": "Review chat storage in the app and back it up separately before moving.",
        "文件": "Review personal files and change their save location if needed.",
        "日志": "Finish troubleshooting first. Use in-app cleanup.",
        "模型": "Check active models and change the location in the model manager.",
        "工具链": "Remove unused versions via the toolchain manager.",
        "扩展": "Uninstall unused extensions in the editor.",
        "混合数据": "May contain settings and offline data. Keep the folder intact.",
        "应用组件": "Keep these files. Use in-app storage controls.",
        "运行数据": "Use the app’s supported migration process.",
        "预装模型": "Keep in place to avoid disrupting system features.",
        "临时文件": "Only consider files in the cleanup preview.",
        "虚拟设备": "Review images and snapshots in Device Manager.",
        "离线内容": "Review offline downloads in the app.",
        "着色器缓存": "Rebuildable. Leave management to the driver or OS.",
        "依赖与缓存": "Check offline build requirements before using the package manager.",
    }
    apps = {
        "WeMeet": "Check the app cache. Keep recordings and meeting files.",
        "WeGameWeb": "May include sessions. Manage in WeGame.",
        "Epic": "Use the launcher cache controls. Keep game libraries.",
        "Firefox": "Use Firefox privacy settings. Keep bookmarks and login data.",
        "Chrome": "Select cached images and files only. Keep login data.",
        "Edge": "Use Edge cache settings. Keep cookies and passwords.",
        "Docker": "Manage images and disk location in Docker Desktop.",
        "WSL": "Use supported WSL export and migration tools. Never move virtual disks directly.",
        "Android": "Check images and snapshots in Android Studio Device Manager.",
        "JetBrains": "Use IDE cache controls to preserve local history.",
        "Maven": "Check that private dependencies can be retrieved again.",
        "Unity": "Review the cache in Unity Package Manager.",
        "HF": "Check dependencies on shared models first.",
        "Ollama": "Check installed models in Ollama. Keep model chunks intact.",
        "CapCut": "Review the editor cache. Keep projects and drafts.",
        "Jianying": "Review the editor cache. Keep projects and drafts.",
    }
    return {
        **LABELS,
        **{HINTS[k]: v for k, v in hints.items()},
        **{APP_HINTS[k]: v for k, v in apps.items()},
    }


def localized(value, private=False):
    labels = translations()

    def convert(v, key=""):
        if isinstance(v, list):
            return [convert(x) for x in v]
        if isinstance(v, dict):
            return {k: convert(x, k) for k, x in v.items()}
        if isinstance(v, str) and (
            key
            in (
                "app",
                "kind",
                "category",
                "tool",
                "project",
                "evidence",
                "advice",
                "title",
                "label",
                "artifact",
            )
            or (key == "name" and not private)
        ):
            if v in labels:
                return labels[v]
            if v.endswith(" 日志"):
                return v[:-3] + " logs"
            return re.sub(
                r"^(目录|其他目录|项目) (?=\d+$)",
                lambda m: {"目录": "Folder ", "其他目录": "Other folder ", "项目": "Project "}[
                    m[1]
                ],
                v,
            )
        return v

    return convert(value)


def compile_dashboard(template, data):
    def translate(s):
        def replace(m):
            key = m[0].rstrip()
            return LABELS[key] + m[0][len(key) :]

        return re.sub(r"[一-鿿][一-鿿、。，；（） 0-9A-Za-z·/]*", replace, s)

    def js(value):
        return (
            json.dumps(value, ensure_ascii=True, separators=(",", ":"))
            .replace("<", r"\u003c")
            .replace(">", r"\u003e")
            .replace("&", r"\u0026")
        )

    markup = template.split('<div id="surface">', 1)[1].split("</main>", 1)[0] + "</main>"
    head, ui = template.split("/*BEGIN_UI*/", 1)

    def literal(m):
        raw = m[0]
        if raw == '"zh-CN"':
            return '(english?"en-US":"zh-CN")'
        if not re.search("[一-鿿]", raw):
            return raw
        return "(english?" + js(translate(raw[1:-1])) + ":" + raw + ")"

    ui = re.sub(r"""'[^'\n]*'|"[^"\n]*" """.rstrip(), literal, ui)
    # Only store translated fields. Never duplicate a potentially large snapshot.
    changes = []

    def diff(a, b, path):
        if isinstance(a, list):
            for i, x in enumerate(a):
                diff(x, b[i], path + [i])
        elif isinstance(a, dict):
            for k, x in a.items():
                diff(x, b[k], path + [k])
        elif a != b:
            changes.append([path, b])

    diff(data, localized(data, data["private"]), [])
    code = (
        "const englishMarkup="
        + js(translate(markup))
        + ";const changes="
        + js(changes)
        + ";\n"
        + """
function localizeData(data){
 for(const [keys,value] of changes){
  let node=data;
  for(const key of keys.slice(0,-1))node=node[key];
  node[keys[keys.length-1]]=value;
 }
}
"""
    )
    return head.replace("/*LOCALIZE*/", code) + ui
