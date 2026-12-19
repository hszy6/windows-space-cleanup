---
name: windows-space-cleanup
description: 在 Windows 10/11 一句话体检 C 盘、定制长期存储规范、发现新软件与重置的默认保存位置。检查可访问文件，说明哪些能清、哪些软件数据能搬、哪些项目和下载默认目录需要改，解释系统影响和恢复方式。支持“帮我清理一下 C 盘”等没有容量数字的请求，也能按明确目标腾出空间，区分额外释放与最终可用容量，保留保护项并复算可恢复方案。适用于 C 盘瘦身、批次恢复、下载大文件跨盘暂存、软件搬家、空间报告、趋势预警、重复文件和开发及 AI 工具占用分析。
---

# Windows 系统盘空间助手

在 Windows 上使用 CPython 3.10+，可选 Codex 自带解释器。以下命令相对本 Skill 根目录。不要因找不到解释器自动安装依赖、改执行策略或使用管理员权限。按用户语言回复，不上传扫描报告、用户名、聊天内容、文件名或令牌。

## 长期存储规范

用户希望以后把项目、缓存、模型等放到指定盘，保护某个软件，或者检查新发现的软件和被重置的位置时，先读 [个性化存储规划](references/storage.md)。用自带的 desktop/storage_plan.py 核对和预览。先说明作用范围、跳过项和恢复方式，经用户确认本批具体变化才执行。不要自行改注册表、任务计划或应用配置。

## 迁移后释放空间

先按 [个性化存储规划](references/storage.md) 的原件流程核对批次、单项、独立备份和实际保存结果。迁移授权不包括移除原件。只有用户核对新位置并另行确认本次释放预览，才可执行。无法验证时停止，不能改用其他清理命令代替。

## 日常清理优先

泛指“帮我清理一下 C 盘”、空间不足、全盘分析、软件搬家和项目保存位置一起看，先读 [一句话体检](references/checkup.md)。直接运行 `python -B scripts/space.py checkup --source-drive C:`，按指南添加本机明细 `--output`。首轮同时回答能清什么、哪些数据能搬、哪些软件要改保存位置。不要先问目标容量、软件清单或让用户挑扫描模式。给出一个最有价值的下一步。

用户只问某项能否清、指定范围、想选下载、接着处理某一项或撤销时，读 [日常清理与解释](references/routine.md)，无需重做全盘检查。用户确认具体预览后才可执行，不能把泛泛同意当成授权。

## 稳定性、诊断与中断恢复

出现异常、检查任务状态或需要性能调优时先读 [诊断与恢复](docs/stability.md)。运行 `python -B scripts/space.py doctor` 只读诊断。operations 查看变更记录，batches 核对隔离区占用、到期和中断，verify BATCH 复核完整性。达到容量或日期阈值只提醒，不自动清理。遇到写锁冲突请等待其他任务结束。

隔离复制中断仅可按条件预览 repair BATCH，清除冗余副本须单独获得授权。部分原件已移除时优先核对 restore。迁移切换前中断可用 resume SOURCE DESTINATION 预览按文件续传，明确授权后再用同一命令追加 --apply TOKEN。原路径消失时核对 recover。校验失败保留现场。

仅需总量时可用 scan --quick。scan 和 report 可添加 --progress、--workers 2 和 --cancel-file 路径。仅在用户同意写入本地索引时用 --incremental，并明确说明是估算。不可将增量结果作为删除或迁移依据。

## 一句话腾空间

用户希望腾出指定容量、保护某些资料、调整上轮方案或恢复暂存时，先读 [按目标腾空间](references/goals.md)。用 goal 生成只读方案，保留用户未改变的条件，复述目标、保护对象、可恢复的预计收益与差额。个人下载文件必须由用户逐项选择。方案、预览、勾选和执行授权分开。收到清晰的本次操作确认后才执行相应步骤并复测。不得通过永久删除或释放原件补齐目标。

## 传统三策略对比和版本管理

用户明确要求比较传统三种策略、生成对应报表或升级时先读 [规划与升级](docs/planning.md)。例如 `python -B scripts/space.py plan --goal-gib 60 --destination-drive D:`，目标为最终可用量。用 report --output plan.html 加相同参数对比三种策略，英文报告加 --lang en。解释容量评分、差额、目标盘预算和立即收益，勿将预计收益与立即收益相加。计划不授权清理或迁移。仅在用户要求升级或回退 Skill 时，从可信的外部新版包预览 setup_skill.py upgrade 或 rollback，并核对备份与版本。

## 先盘点

用户仅要求按已知目录和应用统计占用时，执行 `python -B scripts/space.py`。只读预览不会更改文件。需要查找大文件时执行 `python -B scripts/space.py scan --deep --top 15`。仅在需要定位具体文件时添加 `--show-paths`。脚本输出 JSON，单位为字节，用 MiB、GiB 展示。

1. 报告固定盘可用量，区分可能清理、适合迁移、已迁走和建议保留。review 是提示。missing 只代表候选路径缺失。partial、errors、links、unavailable 均需说明覆盖限制。核对 link_or_offline 的 target。不要把安装位置当作数据位置。
2. 用户目录深度统计与 folders、清理预览之间有重叠。使用 profile.bytes 作该次用户目录总量，勿累加不同视图。also_under、硬链接、稀疏文件和压缩会影响估算。不要承诺逻辑字节都会释放。
3. 账号文件、下载、照片、聊天、模型和虚拟磁盘均是用户数据。核对应用内设置和浏览器策略。系统、驱动、安装包缓存、分页文件、系统 TEMP 和云占位文件默认保留。浏览器缓存优先通过应用内功能清理。

## 可视化报告

用户要看图表、空间报告或多软件分析时，运行 `python -B scripts/space.py report --deep --top 15 --output "新文件.html"`。将文件写入任务输出目录，文件已存在时另取新名。只需常用位置时省略 --deep。交付可打开的 HTML 链接并概括主要占用。报告不提供删除或迁移操作。

默认报告隐藏个人文件名、路径和自定义目录名称。仅在用户明确需要本地完整路径时使用 --show-paths，提醒不要公开。报告仍包含应用名称和容量，不能自动外发。不要把原始 JSON 嵌入页面。evidence 区分常见位置、系统设置、环境变量与应用配置。对同名多配置目录按实际路径核对，对预装模型、配置、混合数据及浏览器索引尤其谨慎。新增适配仅检查目录，不能扩展自动删除范围。

## 目录树、对比与导出

使用前查阅[报告与监控](docs/experience.md)。报告加 --tree 目录生成可逐级展开的矩形树图，--deep 默认提供用户目录树。说明未展开部分和跳过项。导出时根据用户需求使用 .html、.csv 或 .xlsx 后缀。需要前后对比时先运行 `python -B scripts/space.py snapshot --output before.json`，操作完成后运行 `python -B scripts/space.py report --compare before.json --output after.html`。没有此前测量时不能补造数据。说明同期写入和同盘隔离的影响。

## 定期监控

仅在用户要求监控时使用。先查 monitor status，使用 monitor preview --at HH:MM 核对任务定义。明确同意每日记录和本地通知后才执行 monitor install，按需加 --backup-reminder。用 monitor status 复核。按用户要求使用 pause、resume 或 uninstall。monitor run 会立即写历史、生成报告并可能请求通知。不得定时执行清理或迁移。用户只要求分析时不启用监控。

## 趋势、预警与重复文件

仅在用户要求记录时为 scan 或 report 添加 --record，保存当前用户的本地容量快照。普通报告只读已有历史。--days 指定观察窗口（1 至 90 天，默认 30），--warn-free 指定可用空间警戒百分比（1 至 50，默认 10）。按盘说明实际读数、日期跨度、用量变化和预警原因。读数不足、历史损坏或换盘时明确说明，不虚构趋势。没有后台常驻监控。迁移、清理和应用写入都可能改变预测。

用户指定本地目录后，使用 `python -B scripts/space.py report --duplicates "目录一" --duplicates "目录二" --min-mib 1 --top 15 --output "重复核对.html"`。仅检查指定范围。未指明范围时先询问。说明跳过项、重复组数与多余副本逻辑大小。需要定位文件且用户明确要求时才加 --show-paths。重复文件不属于可清理清单，不能按哈希直接删除。更多细节见 [分析规则](docs/insights.md)。

## 专项分析与偏好

按需为 scan 或 report 添加 `--ai` 或可重复的 `--projects 目录`。按四级风险说明建议，强调活跃度推断的局限。依赖、构建产物、模型、会话和虚拟磁盘只做统计。使用 `config show` 核对生效配置。用户要求保存偏好时先读 [配置与隔离恢复](docs/preferences.md)。未授权时不写配置。

## 清理与隔离

先读 [清理组和恢复步骤](docs/preferences.md)。执行 `python -B scripts/space.py clean GROUP` 预览，需逐项核对才用 --details。temp 与 temp-tree 只选一个。另有 dumps、npm-logs 和九个仅可隔离的应用日志组，运行 clean --help 查组名。退出对应应用，说明目录、保留期、数量、大小、跳过项和隔离位置。同盘隔离不会释放空间。

用户明确授权本批隔离后执行 `python -B scripts/space.py clean GROUP --apply TOKEN`。用 batches 查询，restore BATCH 预览恢复。恢复保留副本。purge BATCH 预览永久清除，必须说明原路径缺失或内容不同的数量及唯一副本损失风险。仅在用户明确授权对应操作及批次后追加 --apply 和对应令牌。直接永久删除仅限用户明确要求的原四组，预览与执行均须带 --permanent。令牌只校验预览，过期或清单变化时重新核对。不得通过手写删除命令扩大范围。出现异常或部分完成时报告实际结果并保留副本。

## 迁移

先读 [迁移与恢复](references/migration.md)。按指定源、目标和操作分别预览。迁移不会自动释放原件，不能把迁移请求当作删除原件或备份的授权。出现异常时先盘点现状并保留各副本。只在用户明确要求时执行恢复或回滚。不自动强杀程序、不创建常驻任务、不清理备份。
