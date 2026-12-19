# Windows C 盘空间助手

[English](README.en.md) · [预览版下载](https://github.com/hszy6/windows-space-cleanup/releases) · [试用与兼容性](docs/testing.md) · [版本记录](CHANGELOG.md) · [贡献指南](CONTRIBUTING.md) · [安全反馈](SECURITY.md)

**公开预览，暂未采用开源许可证。** 详见[授权说明](NOTICE.md)。

[![Windows 测试](https://github.com/hszy6/windows-space-cleanup/actions/workflows/windows.yml/badge.svg)](https://github.com/hszy6/windows-space-cleanup/actions/workflows/windows.yml)
[下载 ZIP](https://github.com/hszy6/windows-space-cleanup/archive/refs/heads/main.zip) · [目录树、导出与监控](docs/experience.md) · [配置与隔离恢复](docs/preferences.md) · [趋势与预警规则](docs/insights.md) · [迁移与恢复](references/migration.md) · [反馈问题](https://github.com/hszy6/windows-space-cleanup/issues)

## 桌面预览版 10 · 按规范优化

安装新版默认更新桌面的“空间助手”入口，旧程序保留。完成迁移后先重开软件并试存，再到“上次优化”选择“核对并释放原件”。每次限定一个已核实的目录。程序会核实独立备份、逐一检查原件与新位置，并在完成后显示源盘可用空间变化。恢复原件和撤销保存位置可以分开进行。[适用条件和中断处理](desktop/README.md#释放原件与恢复)

首页区分当前路径、建议位置和计划迁移的目标。未创建的目录会单独标出。已完成的迁移需同时核对批次记录、当前保存位置和目标目录。

在首页打开 **存储偏好**，输入“项目和缓存放 D 盘，微信不动”，或点选开发、创作等范围。核对后可以批量调整，也可以只记住规范。以后打开程序会提示新发现的保存位置和改回系统盘的设置。点 **按规范优化**，一次确认即可处理勾选的项目。设置里的每日检查默认关闭，只在本机提醒。

在 Codex 中也可以说“项目和开发缓存放 D 盘，模型放 E 盘，微信不要动。先给我看方案。”新版 Skill 与桌面共用本机存储规范。命令行只读检查用 `python -I -B desktop/storage_plan.py check`。参见[个性化存储规划](references/storage.md)。

打开程序即可查看本机适合调整的保存位置，点 **一键优化** 后统一确认。支持 Windows 常用目录、Chrome 与 Edge 下载、开发缓存和模型目录。图片、视频、音乐、微信、QQ、企业微信的接收文件夹及 Codex 工作区均需自行选择。旧工具可在设置中临时显示。

支持 VS Code、Cursor 的仓库克隆目录及 OBS 录像位置。展开 **已有项目与大型数据** 可以选择符合条件的已有工程、剪映或 CapCut 草稿和已停止的 WSL 2 发行版。普通文件夹保留原件，暂不释放空间。WSL 先备份再调用自身命令移动磁盘。Docker 只做离线备份和位置复查，仍需在 Docker Desktop 内完成迁移。支持范围、验证限制和撤销说明见[桌面版说明](desktop/README.md)。

## 在另一台 Windows 电脑上使用

将本版 Skill ZIP 和同名 .sha256 文件放在另一台 Windows 电脑的同一目录，交给 Codex。首次安装后只需说“帮我清理一下 C 盘”。旧版 0.4.x 不含完整体检。

> 请核对我提供的 windows-space-cleanup-v0.7.0-rc.1.zip 与同名 .sha256，确认一致后解压到新的临时目录。用 Python 3.10 或更高版本运行包内 setup_skill.py，使用当前 Codex 实际主目录，先预览再安装。已有旧版用带备份的 upgrade，同版本直接使用，新版本不降级。读取安装好的 SKILL.md 和 references/checkup.md，直接帮我清理一下 C 盘，一次说明能清什么、哪些软件数据可以搬、哪些软件的项目或保存目录需要改。移动、删除或改设置都要另行确认。

## 帮我清理一下 C 盘

在 Codex 中直接说“帮我清理一下 C 盘”。[一次体检](references/checkup.md)会检查目标盘上可访问的文件元数据，归纳文件清理、软件数据迁移和新项目保存位置。只读指定的本地设置，例如浏览器下载、OBS 录像、JetBrains 新项目和编辑器文件对话框。凭工程标记无法判断默认值。系统和其他用户的保护区域、未跟随的链接、读取失败等情况会标明。报告含有私人路径，只在本机查看。

```powershell
python -B scripts/space.py checkup --source-drive C: --output review.html
python -B scripts/space.py goal --routine --source-drive C:
python -B scripts/space.py goal --routine --only downloads --destination-drive D: --pick-downloads
```

两条命令都不会移动文件。第二条需有下载候选及支持 Tk 的本机 Python。没有 Tk 时请用 Desktop Preview 10。只在用户明确允许的盘上存放副本，清理与撤销分别预览并确认。没有启用额外的云端服务。

## 按目标腾空间

可以对 Codex 说“给 C 盘额外腾出 20 GB，可以用 D 盘，不动微信”，也可以接着说“只处理临时文件”。[目标指南](references/goals.md)说明追问、保护范围、复算、单步确认及按批次恢复。Desktop Preview 10 使用同一套离线计算，桌面程序单独提供。勾选下载时在原列表中即时估算，点预览才复核文件。

```powershell
python -B scripts/space.py goal --extra 20GB --destination-drive D: --protect wechat
python -B scripts/space.py goal --final 60GiB --destination-drive D: --only temp
```

只读估算会显示起点、目标、预计收益和差额。下载文件须逐项选择。源盘与暂存盘须为不同的本地 NTFS 卷，暂存副本可能是唯一副本，请妥善保留。默认不传输文件内容，不自动清空暂存文件。

**主分支新增** [目标空间规划、三种策略和升级回退指南](docs/planning.md)。运行 `python -B scripts/space.py report --output plan.html --goal-gib 60`，对比 C 盘达到 60 GiB 可用空间的方案。可切换中英文，查看容量评分、预计收益和未达标差额。策略仅用于预览。已发布的首个预览包不含这些功能。

**找出空间用在哪里，追踪增长，核对重复文件。** 适用于 Windows 10 / 11 的 Codex Skill，也可通过命令行使用。扫描默认只读，离线 HTML 报告支持目录树下钻、深浅色切换、前后对比和打印。可导出 CSV 和 Excel。脚本只依赖 CPython 3.10+ 标准库。

![磁盘趋势、增长目录和重复文件报告示意图，全部为模拟数据](docs/preview.svg)

| 想解决的问题 | 可以这样做 |
| --- | --- |
| C 盘为什么一直变小？ | 分日记录容量，查看用量增速、目录变化和预计触及警戒线的时间 |
| 两个资料夹里是否有相同文件？ | 指定目录对比内容，先按文件大小和首尾采样筛选，再完整计算 SHA256 |
| 哪些文件可以处理？ | 按四级风险筛选，预览后隔离，可按批次恢复。重复文件只列出，不自动删除 |
| 想把数据迁走又担心丢失？ | 先做双份复制和校验，应用验收后再决定是否释放旧副本 |

### 稳定性与性能（main 开发版）

```powershell
python -B scripts/space.py doctor
python -B scripts/space.py scan --quick
python -B scripts/space.py scan --deep --progress --workers 2
python -B scripts/space.py operations --limit 20
python -B scripts/space.py batches
```

用 doctor 核对配置、权限、历史、隔离区和监控。扫描支持 Ctrl+C、取消标记和可选的 --incremental 增量估算。隔离复制中断时先用 verify 检查，再按条件预览 repair。迁移复制中断可用 resume 预览续传。详见[操作日志、中断恢复与性能测试](docs/stability.md)。上述功能未包含在之前的 v0.1.0-rc.1 中。

### 目录树与清理前后对比

```powershell
python -B scripts/space.py report --tree D:\Projects --output tree.html
python -B scripts/space.py snapshot --output before.json
# 在完成你已确认的操作后再测量
python -B scripts/space.py report --compare before.json --output after.html
python -B scripts/space.py report --ai --output summary.xlsx
```

点击矩形树图中的目录逐级查看。前后对比会区分磁盘空闲量变化和应用目录用量变化。导出 CSV 时将输出文件后缀改为 .csv。

**定期监控默认关闭。** 用 `python -B scripts/space.py monitor preview` 查看任务定义。自愿启用后可每日记录、查看周报和月报、接收容量预警。详见[安装、暂停与卸载](docs/experience.md)。

### 先看示例

在项目根目录执行下列命令，用浏览器打开生成的文件。示例使用八天模拟数据，不扫描你的磁盘或写入历史。

```powershell
python -B examples/demo.py demo.html
```

## 安装与调用

主分支的 Skill 更新包可从通过的 [Windows tests](https://github.com/hszy6/windows-space-cleanup/actions/workflows/windows.yml) 获取 verified-package，或在仓库根目录运行 `python -B tools/package_skill.py --output dist` 构建。[Releases](https://github.com/hszy6/windows-space-cleanup/releases) 仅列出已发布版本。用 `Get-FileHash .\windows-space-cleanup-v0.7.0-rc.1.zip -Algorithm SHA256` 核对摘要后解压。在包含 SKILL.md 的目录中执行下列命令。

```powershell
python -B setup_skill.py install
# 确认预览位置后安装
python -B setup_skill.py install --apply
```

默认使用 CODEX_HOME 或用户目录下的 .codex。目录为联接时，用 --home 指定实际本地路径。安装不会覆盖已有版本。升级可从校验过的新包运行 `python -B setup_skill.py upgrade --apply`，可用 `versions` 查看备份并按指南回退。卸载前，若已开启监控，请先运行 `python -B scripts/space.py monitor uninstall`。再从外部解压目录运行 `python -B setup_skill.py uninstall` 预览，追加 --apply 后将旧版移至同一 Codex 主目录下的 skill-backups，保留配置、历史和隔离数据。

也可手动安装。从 GitHub 的 **Code → Download ZIP** 下载并解压。把包含 `SKILL.md` 的文件夹改名为 `windows-space-cleanup`，放到 `%USERPROFILE%\.codex\skills\`。如果设置了 `CODEX_HOME`，请放到其 `skills` 子目录。重新打开 Codex 后可使用以下提示。

```text
$windows-space-cleanup 记录今天的磁盘快照，生成最近 30 天的空间趋势与预警报告。
$windows-space-cleanup 核对 D:\资料 和 D:\归档 里至少 10 MiB 的重复文件，只统计不删除。
$windows-space-cleanup 生成一份可筛选的离线 HTML 磁盘空间报告，隐藏私人路径。
$windows-space-cleanup 深度检查 C 盘，告诉我哪些文件占用最大，先不改动。
$windows-space-cleanup 预览旧临时文件和崩溃转储，分组列出数量与大小。
$windows-space-cleanup 帮我核对 QQ 目录，评估迁移到 D 盘的空间要求。
$windows-space-cleanup 我想恢复迁移前的目录位置，请保留迁移后新增的文件。
```

也可在项目根目录直接使用命令行。将 python 换成实际的 CPython 路径即可。结果是 JSON，容量单位为字节，失败时返回非零退出码。不要公开包含个人路径的原始报告。

## 1. 分析占用

```powershell
python -B scripts/space.py
python -B scripts/space.py scan --deep --top 15
```

默认检查各固定盘可用空间、下载和桌面、部分聊天软件和浏览器目录、开发工具、模型、Docker、WSL 以及 Codex。读取系统设置和部分应用配置，仅核对候选位置。自定义安装、额外用户配置及非默认路径可能需要在应用内确认。

深度模式额外统计**当前用户目录**、一级目录占用及大文件排行。默认只显示大文件所属分组，添加 `--show-paths` 才显示完整文件名。不会遍历整块系统盘、其他用户或联接目标。

- `profile.bytes` 是本次深度遍历的逻辑大小，单次遍历按文件标识去重硬链接。多个视图可能重叠，不要直接相加。
- `partial` 表示有跳过项。查看 `links`、`errors` 和 `target`。程序跳过重解析点、离线数据及无法访问的路径。
- `missing` 表示该位置不存在。软件可能把数据存到了其他地方。压缩、稀疏文件、不同目录之间的硬链接和其他进程写入均会影响实际可用空间。

### 离线可视化报告

```powershell
python -B scripts/space.py report --deep --top 15 --output "空间报告.html"
```

用启用 JavaScript 的浏览器打开生成的单个 HTML 文件，无需服务器或联网。输出目录须已存在，文件重名时会拒绝写入。省略 `--deep` 可跳过用户目录深度扫描。

- 查看各固定盘已用比例、可用空间和目录排行。在明细中搜索软件，按盘符、类别筛选，按大小或名称排序。打印按钮可调用浏览器打印或另存 PDF。
- 排行排除已纳入上级的子目录，明细仍保留这些项目。清理预览避免重复计算 Temp 顶层与递归结果。无法访问的目录显示为未统计。
- 默认隐藏完整路径、私人文件名和自定义目录名。附加 `--show-paths` 会把路径写入文件，适合仅在本机定位。两种模式均不导出清理令牌，报告没有执行操作的按钮。应用名称、盘符和容量仍然可见，分享前请复核。

### 查看增长趋势与重复文件

```powershell
# 按需在不同日期记录。每天保留最近一次，普通扫描不会写入历史
python -B scripts/space.py scan --record

# 读取历史并加入当前观测，按可用空间 15% 的警戒线生成报告
python -B scripts/space.py report --days 30 --warn-free 15 --output trend.html

# 使用实际存在的本地目录替换示例。两个目录会一起比较
python -B scripts/space.py report --duplicates "D:\资料" --duplicates "D:\归档" --min-mib 10 --top 20 --output duplicates.html
```

`scan` 和 `report` 可组合使用以上选项。仅加 `--record` 时保存历史，最多保留 90 个本地自然日。另可显式开启每日监控。首次记录无法显示过去趋势。重复文件检测默认隐藏文件名；需要定位具体副本时才加 `--show-paths`。请勿公开含私人路径的报告。原始 scan JSON 仍含本地目录，分享时请使用不带 --show-paths 的 HTML 并复核内容。

[了解预警阈值、预测限制、历史位置和重复检测规则](docs/insights.md)

### 软件适配范围

| 类型 | 本版增加的常见位置示例 |
| --- | --- |
| 浏览器 | Firefox 多配置缓存、Brave 和 Vivaldi 的网页与代码缓存 |
| 办公与通讯 | 腾讯会议、钉钉、飞书、Teams、Slack、Discord、Zoom、WPS、Notion、Obsidian |
| 开发 | Cursor、Windsurf、Antigravity、JetBrains 多版本、Postman、Maven、Cargo、Rustup、Bun、Deno、Composer、Poetry、Android SDK 和模拟器 |
| 游戏与图形 | Epic Games、WeGame 网页数据、Unity、Unreal Engine、NVIDIA、AMD、Intel 着色器缓存 |
| 影音及 AI | 剪映、CapCut、OBS、Spotify、Blender、网易云音乐、Whisper、PaddleOCR、EasyOCR、荣耀预装模型 |

适配侧重只读发现、分类和处置建议。扫描结果新增 `app`、`category`、`kind`、`evidence` 和 `advice` 字段。部分规则读取系统设置、应用配置或环境变量，其余为候选路径。不同软件版本和自定义存储设置可能影响识别。发现某个目录不能证明软件仍安装，也不意味着整个目录可以删除。只有下面列出的清理组可以单独处理。

### 开发项目和 AI 工具

```powershell
python -B scripts/space.py report --projects D:\Projects --ai --output review.html
python -B scripts/space.py config show
```

按项目标记识别依赖和构建目录，按源码或清单修改时间提示复核。AI 专项覆盖 12 种工具和运行环境，区分模型、插件、会话、缓存与虚拟磁盘。两个专区均只读。通过 [用户配置](docs/preferences.md) 指定项目目录、排除项、隔离位置和预警阈值。

## 2. 预览和清理

| 命令中的组名 | 扫描范围 |
| --- | --- |
| temp | 标准用户 Temp 顶层的 .tmp |
| temp-tree | 同一 Temp 中含子目录的 .tmp，已包含 temp |
| dumps | 用户 CrashDumps 顶层的 .dmp |
| npm-logs | 默认 npm-cache/_logs 顶层的 .log，Node 运行时停用 |
| wechat-logs、wecom-logs、qq-logs、meeting-logs | 微信、企业微信、QQ、腾讯会议标准日志目录中的 .log |
| vscode-logs、cursor-logs、antigravity-logs、zoom-logs、obs-logs | 对应应用标准日志目录中的 .log |

```powershell
python -B scripts/space.py clean temp --details
```

只考虑 C 盘标准位置、创建和修改均超过 30 天的非空普通文件。排除隐藏、系统、只读、加密、多硬链接、联接和离线文件。文件年龄只是筛选条件，不能证明内容无用。先确认没有仍需保留的日志、调试转储和恢复文件。

**现在默认隔离。同盘隔离不会释放空间。** 核对后用 `python -B scripts/space.py clean temp --apply TOKEN` 隔离，令牌 15 分钟有效。先复制和校验，再移走原件。使用 `batches` 查看批次，`restore BATCH` 预览恢复。恢复不覆盖已有文件，隔离副本仍会保留。

`purge BATCH` 单独预览永久清除，可能销毁唯一副本。原四组可显式使用 `--permanent`，新增九组日志仅可隔离。永久删除绕过回收站。各操作使用独立预览令牌，旧令牌失效。详见 [操作与恢复步骤](docs/preferences.md)。

## 3. 校验迁移、释放原件与回滚

[完整迁移操作与故障处理](references/migration.md) · 仅适用于当前用户目录内、已关闭应用的普通数据文件夹。需要本地固定 NTFS 卷和已存在的目标父目录。请先用测试数据演练，重要数据应另有独立备份。

```powershell
python -B scripts/space.py move "$HOME\Documents\ExampleData" "D:\Archive\ExampleData"
```

此命令只预览。选定操作、核实源和目标、确认影响后，在同一条命令末尾追加 `--apply TOKEN`。每个动词独立预览和授权。不要一次运行全部动作。

| 操作 | 作用 |
| --- | --- |
| move | 复制两份、逐文件 SHA256 校验、保留旧目录、创建联接、测试写入 |
| release | 应用验收后，删除与已校验备份相符的旧原件。目标盘备份保留 |
| rollback | 将活动数据移回原路径，保留迁移后新增内容和目标盘副本 |
| recover | 仅在切换中断且原路径消失、三份数据一致时恢复原名 |

迁移阶段需在目标盘预留约两份数据。完成 move 时旧数据仍在原盘，release 以后才会释放这部分空间。备份与活动副本在同一目标盘，无法抵御该盘损坏。没有自动删除备份的命令。

不支持直接搬迁操作系统、运行中的 Codex、同步根目录、虚拟磁盘、特殊权限目录或程序安装目录。脚本不会修改已知文件夹的注册表设置。没有任何脚本能保证覆盖所有断电、并发写入和硬件故障；不一致时请保留所有副本，先核实目录状态。

## 运行测试

测试在新建的临时目录中创建模拟数据。清理用例将根目录替换为测试夹具，不操作真实缓存。报告的交互逻辑测试使用 Node.js 和模拟 DOM，无 Node.js 时会跳过该项。运行 Skill 和查看报告都不依赖 Node.js。跨卷用例需要手动指定另一块固定 NTFS 盘上可写的已有目录。

```powershell
python -B -m unittest discover -s tests -v
# 可选，在当前 PowerShell 会话内启用跨盘测试
$env:WSC_TEST_TARGET = 'D:\Projects'
python -B -m unittest discover -s tests -v
```
