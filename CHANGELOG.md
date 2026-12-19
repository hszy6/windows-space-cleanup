# 版本记录 / Changelog

## Desktop Preview 9 · 存储偏好与长期检查 · Skill v0.6.0-rc.1

- 上次确认后新发现的存储位置、改回系统盘的设置和无法复核的项目分别提示。支持按软件保护和关闭提醒。
- 新增离线偏好、按指定盘规划和批次撤销。Codex 使用同一个规划与验证引擎，支持按自然语言逐轮修改。
- 独立的每日存储位置检查默认关闭，只在本机提示变化。命令行与桌面共用当前用户的规范。
- 扩展存储配置、恢复和界面测试。正式发布前仍需完成真实客户端、Windows 10 和长期稳定性验收。

## Desktop Preview 8 · 项目、创作与虚拟磁盘

- 沿用首页一次确认流程，新增 VS Code、Cursor 的克隆目录和 OBS 的录像位置。已有项目、草稿库和虚拟磁盘默认不勾选。
- 支持部分已有工程、Premiere 工程目录、剪映和 CapCut 草稿库的备份、联接、验证和撤销。
- 支持符合条件的已停止 WSL 2 发行版经备份验证后迁移和撤销。Docker 提供离线备份、手动迁移指引和位置复查。
- 新增 30 项专项测试及离线界面回归。实际软件版本、Windows 10 和长期稳定性仍需单独验收。详见[桌面版说明](desktop/README.md)。

## Desktop Preview 7 · 一键优化

- 默认首页直接检查保存位置，一次确认批量执行。旧工具移入设置，按需临时显示。
- 增加 Windows 图片、音乐、视频，支持部分微信、QQ、企业微信接收文件夹和 Codex 工作区。个人目录需主动勾选。
- 接收文件夹和工作区使用带备份的 NTFS 联接。保留原件，验证切换结果，按批撤销时核对新增文件。
- 真实客户端、Windows 10 实机和长期稳定性仍待验收。

## Desktop Preview 6 · 存储规范

- 新增目录规范、按项目编辑、导入导出、启动复查和批次回滚。桌面版独立构建，Skill 版本保持不变。
- 支持 Windows 下载、部分 Chrome 与 Edge 配置、开发缓存、模型目录和已识别的 JetBrains 新项目位置。原件保留，下载文件需要主动选择。详见 [适用范围](desktop/README.md)。

## v0.5.0-rc.1 · 本地预览 / Local preview

- 新增只读 checkup 和本机明细。一次检查文件、应用数据迁移机会与新项目保存位置。区分已读取的设置、现有工程和已转向其他盘的位置。
- Desktop Preview 5 首页使用同一份分析。展开明细和勾选下载不重复全盘扫描。涉及数据的操作仍要单独预览并确认。

## v0.4.0-rc.3 · 预览版 / Prerelease

- Desktop Preview 4.1 修复下载勾选时跳回扫描的问题。连续选择、取消和键盘操作保留列表位置和焦点。预览仍会复核文件和目标盘。
- Skill 支持日常清理、可恢复目标和逐项挑选下载。首次安装的提示词见 README。桌面安装包与 Skill 分开提供。
- Windows 10 实机及长期稳定性验收仍待完成。

## Desktop Preview 4 · 本地预览 / Local preview

- 首页直接切换磁盘并开始检查。容量目标、备份盘和保护项集中在清理选项中。
- 检查结果独立显示，先看影响和预计收益，按需展开来源、系统影响和恢复条件。执行前仍需核对清单和确认。

## v0.4.0-rc.2 · 本地预览 / Local preview

- 日常清理支持不指定容量的请求，按检查结果解释依据、影响和恢复条件。用户拿不准时保留相应类别。
- 增加 Skill 可按需调用的本地下载选择窗口。选择不授权移动文件。
- Desktop Preview 3 默认展示日常入口，支持逐项解释、复算、实测结果和从结果直接预览恢复。

## v0.4.0-rc.1 · 本地预览 / Local preview

- 增加可恢复目标规划、保护条件和逐项预览，分别处理额外释放与最终可用容量。
- 支持用户逐项选择大文件、跨盘暂存下载并按批恢复，保留独立的暂存副本。
- 桌面预览版 2 与 Codex Skill 共享容量预算和执行校验。桌面安装包单独构建。

## v0.3.0 · 开发中 / Unreleased

- 增加只读目标空间规划、三种策略、容量评分和跨盘空间预算。
- 增加中英文离线报告、策略对比和双语表格导出，加入浏览器交互回归测试。
- 新版安装包支持离线升级、备份校验与按版本回退。

## v0.2.0 · 开发中 / Unreleased

- 增加 doctor、operations、verify、repair 和按文件继续迁移的 resume。
- 增加隔离区容量和到期提醒、写入互斥与中断批次识别。
- 扫描支持快速概览、进度、取消、受控并行和可选的增量索引。
- 增加真实 NTFS 文件规模基准测试，将 Python 脚本行覆盖率门槛提高至 90%。

See the [stability guide](docs/stability.md). No change to licensing.

## v0.1.0-rc.1

首个公开预览版。尚未采用开源许可证，详见 [NOTICE](NOTICE.md)。

- 空间分析涵盖常用软件、开发项目、AI 工具、目录矩形树图、历史趋势和重复文件。
- 通过可核验的隔离批次恢复文件，提供 NTFS 普通目录迁移、单独释放原件及回滚。
- 离线 HTML 支持深色模式和前后快照对比，另可导出 CSV 和 XLSX。
- 可选的每日监控生成本地报告并请求桌面通知。默认关闭。
- 增加英文指南、试用反馈、安全报告流程、安装和备份式卸载、Windows 测试矩阵及带 SHA-256 的发布包。

First public preview with local disk analysis, reversible quarantine, NTFS migration, offline exports, optional monitoring and a verified installer. The UI is primarily Chinese. [Test scope and remaining gaps](docs/testing.md).
