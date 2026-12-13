# 目录树、前后对比、导出与定期监控

在 Skill 根目录执行下列命令。报告和快照都需要新的文件名，输出目录须已存在。

## 从大目录逐层定位

```powershell
python -B scripts/space.py report --tree "D:\Projects" --output tree.html
python -B scripts/space.py report --deep --output profile.html
```

第一条指定本地目录，也可将目录换成固定磁盘根目录，如 `C:\`。整盘扫描会花费更长时间，遇到访问限制时只统计可读部分。第二条扫描当前用户目录，同时显示矩形树图和大文件排行。两项同时指定时，树图使用指定根目录，深度分析使用用户目录。

- 面积代表文件逻辑字节。点击色块或列表中的目录进入下一级，使用「返回上级」或「根目录」导航。窄屏可用列表查看小块。右上角可切换深浅色，初始跟随系统。
- 仅统计非空目录。扫描跳过联接、离线文件、排除项和无法访问的内容，硬链接只计算一次。根目录下直接存放的文件归入「本层文件」。
- 最多显示 2000 个树节点，优先保留较大分支，其余汇总为「其他未展开目录」。每层最多绘制 40 个色块，更多已保留的目录请在列表中选择。可用较小的目录重新扫描。
- 默认保留部分系统常见目录名称，用编号代替自定义名称。需要查看实际名称时添加 `--show-paths`，报告仅供本机使用。

## 比较清理前后

```powershell
python -B scripts/space.py snapshot --output before.json
# 在两次观测之间完成已确认的清理或迁移，等待相关应用写入结束
python -B scripts/space.py report --compare before.json --output after.html
```

快照独立于每日历史，适合同一天内对比。快照仅含时间、磁盘容量、散列标识与部分目录的字节数，请留在本机。两条命令都不执行清理。按相同盘符、卷标识和总容量匹配，列出可用空间变化以及完整匹配的应用目录中变化最大的 10 项。目录用量负值表示占用变少，磁盘可用量正值表示空闲空间增加。同期系统写入、下载、隔离副本等都会影响结果。

## 导出数据

```powershell
python -B scripts/space.py report --tree D:\Projects --ai --output review.xlsx
python -B scripts/space.py report --compare before.json --output changes.csv
```

按后缀选择 HTML、CSV 或 XLSX。每次运行会重新扫描。表格按分区筛选，容量以字节为单位。目录树用「节点」和「父节点」关联，父节点为 -1 表示根节点。额外字段保存在「其他属性 JSON」。CSV 使用带 BOM 的 UTF-8，对可能被识别为公式的文本添加单引号。XLSX 采用文本和数值单元格，不含宏或公式。需要图表或 PDF 时打开 HTML 并选择打印。

## 可选的定期监控

默认关闭。先查看预览和状态。预览包含账户标识和本地路径，请勿公开。以下管理操作按需单独运行。

```powershell
python -B scripts/space.py monitor preview --at 09:00 --backup-reminder
python -B scripts/space.py monitor status
# 同意每天运行后才安装
python -B scripts/space.py monitor install --at 09:00 --backup-reminder
```

- 使用 Windows 任务计划程序和当前登录用户的普通权限，每天按本地时间执行一次。默认 09:00，未登录时无法运行，错过时间后由系统尝试补跑。无需保存密码。任务固定指向当前解释器和脚本，移动项目或修改时间前先卸载任务，再按新位置和时间安装。自定义配置使用 `--config 路径` 放在 monitor 前。
- 每次采集常用位置和容量，写入每日历史，生成脱敏报告，不执行隔离、删除、迁移、重复文件检测或整盘扫描。首次运行没有历史趋势。历史规则见[预警说明](insights.md)。
- 在 `%LOCALAPPDATA%\WindowsSpaceCleanup\monitor` 更新 latest.html。每周和每月首次运行分别生成近 7 天和近 30 天的报告，文件名包含年周或年月。归档保留供复核，定期自行整理。该目录专供监控使用。
- 空间不足或增长异常时请求 Windows 托盘通知。可选的 `--backup-reminder` 每月生成报告时提醒人工核验迁移备份。系统通知设置可能影响显示。请查看本地报告和任务状态中的 last_result。策略阻止任务注册时不会尝试提升权限。

```powershell
# 立即运行一次，会写入历史和报告，不注册任务
python -B scripts/space.py monitor run
# 暂停、恢复、关闭并移除任务
python -B scripts/space.py monitor pause
python -B scripts/space.py monitor resume
python -B scripts/space.py monitor uninstall
```

暂停或移除只影响后续调度，不终止已启动的扫描，保留历史、配置与已生成的报告。卸载 Skill 前请先移除任务。
