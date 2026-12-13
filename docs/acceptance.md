# Windows 桌面发布验收

从同一份候选源码根目录执行，保存测试输出。仅在安装包 SHA-256 相同时合并两台设备的验收记录。使用普通用户、CPython 3.10 或更高版本、Node.js 和两个本地 NTFS 卷。示例假设临时目录为 C 盘，D 盘有一个已存在的普通目录 D:\Acceptance。无需安装 Skill、修改个人文件或注册计划任务。

## 桌面检查

在 Windows 10 上使用第一条命令，在 Windows 11 上使用第二条。脚本检查系统客户端类型和版本号，拒绝版本不符和服务器环境。计划任务只生成预览，检查单一执行动作、交互用户、最低权限和每日触发。全套测试使用临时目录，包含跨盘隔离、恢复和迁移，跳过测试视为本轮未通过。末行 JSON 记录系统版本、测试数和候选包摘要，不记录个人目录。

```powershell
python -B tools/desktop_acceptance.py --client 10 --target D:\Acceptance
python -B tools/desktop_acceptance.py --client 11 --target D:\Acceptance
```

## 长期稳定性

```powershell
python -B tools/soak.py --parent D:\Acceptance --cycles 10000 --days 400
python -B tools/soak.py --parent D:\Acceptance --cycles 2880 --seconds 86400 --days 5
```

第一条用模拟日期检查跨年、闰日、同日重跑、历史保留和提醒分支，通知出口替换为测试对象。随后持续变更一个文件，每轮执行一次全量和两次增量扫描，逐次核对文件数、字节数和完整性。第二条每隔约 30 秒运行一轮，要求累计至少 24 小时系统清醒时间。两条命令均不改变系统日期、电源设置或计划任务。

预热 50 轮后比较 Python 跟踪的存活分配与进程句柄数，分别允许增长 8 MiB 和 8 个句柄，以容纳运行时缓存和测量抖动。该阈值用于发现明显异常，不能排除较慢增长、系统缓存或本机库分配。每轮须保持计数正确，测试期间须出现缓存复用。只有末行 event 为 passed 才可记录通过。中断后从头重跑。模拟日期、持续运行、真实日历触发与桌面通知分别记录。

## 安全与离线检查

- 校验打包清单、摘要和隔离安装，复核临时文件预览、变更确认、链接与排除目录、恢复冲突、损坏备份和不可覆盖的已有报告。
- 中英文 HTML、CSV 和 XLSX 使用唯一测试标记检查默认脱敏。按工作流配置 playwright-core 后运行 tests/browser.cjs 检查离线交互和网络请求。
- 对 scripts、tools、examples 和 setup_skill.py 执行 Ruff 的 S 规则，逐项复核子进程调用。用本机安全软件扫描候选包，记录病毒库日期和结果。测试日志仅保存在本地。
- 确认同一候选包已通过两个真实桌面版本、稳定性与安全检查后再同步。服务器 CI 仅提供补充证据。遇到不通过或环境不可用时，记录原因和未验证范围，不把未完成项写成通过。
