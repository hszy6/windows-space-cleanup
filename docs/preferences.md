# 配置、专项分析与隔离恢复

在 Skill 根目录运行以下命令。默认配置文件是 `%LOCALAPPDATA%\WindowsSpaceCleanup\settings.json`。没有配置文件时使用内置值。查看配置不会创建文件，初始化不会覆盖已有文件。

```powershell
python -B scripts/space.py config show
python -B scripts/space.py config init
python -B scripts/space.py --config D:\settings.json config show
```

自选配置时把 `--config` 放在子命令前，每次操作使用同一文件。使用 UTF-8 JSON，允许省略字段。以下示例需要 D 盘和对应项目目录，按实际情况修改。

```json
{
  "projects": ["D:\\Projects"],
  "exclude": ["D:\\Projects\\Private"],
  "quarantine_dir": "D:\\SpaceCleanup-Quarantine",
  "retention_days": 45,
  "stale_days": 90,
  "warn_free": 10,
  "days": 30,
  "min_mib": 1,
  "top": 15
}
```

| 字段 | 内置值 | 含义 |
| --- | --- | --- |
| projects | [] | 默认扫描的本地项目目录。命令行的多个 --projects 会替换这份列表 |
| exclude | [] | 排除本地路径及下级内容。迁移路径与排除项重叠时停止 |
| quarantine_dir | %LOCALAPPDATA%\WindowsSpaceCleanup-Quarantine | 使用专用的本地 NTFS 目录，父目录须已存在。切换配置不会搬迁历史批次 |
| quarantine_warn_mib | 5120 | 隔离区提醒线，范围 1 至 1048576 MiB |
| quarantine_review_days | 30 | 提醒复核隔离副本，范围 1 至 3650 天 |
| retention_days | 30 | 创建和修改均超过多少天才能入选，范围 30 至 3650。不会自动清空隔离区 |
| stale_days | 90 | 建议复核项目的天数，范围 1 至 3650 |
| warn_free | 10 | 剩余空间警戒百分比，范围 1 至 50 |
| days | 30 | 趋势窗口天数，范围 1 至 90 |
| min_mib | 1 | 重复文件最低 MiB，范围 1 至 1048576 |
| top | 15 | 排行数量，范围 1 至 100 |

命令行同名选项优先。重复键、未知键、无效类型和越界设置会导致停止。配置不能授权删除或添加清理路径。排除路径按本地路径匹配，请列出每个独立入口。配置与批次清单含私人路径，请勿公开。

## 专项分析

```powershell
python -B scripts/space.py report --projects D:\Projects --ai --stale-days 90 --output review.html
```

- 开发项目根据 package.json、pyvenv.cfg、Cargo.toml 等标记识别依赖、虚拟环境、缓存和构建产物。按识别到的源码或清单的最近修改时间提示复核。时间未知、范围不完整或目录名不明确时请人工确认。默认只显示项目编号，需定位时加 `--show-paths`。
- AI 专项按常用路径和环境变量查找 Codex、Claude Code、Cursor、Antigravity、OpenClaw、Ollama、Hugging Face、LM Studio、ModelScope、PyTorch、Gemini CLI 和 Docker Desktop 的数据。仅统计文件元数据，跳过链接、离线数据及排除项。虚拟磁盘可能包含其他用途的数据。不要将专项统计和应用明细相加。
- 四级标签用于判断处置风险。低风险包括匹配规则的过期日志，一般风险包括需核实的缓存，较高风险包括模型、聊天和项目依赖，保护区域包括虚拟磁盘、运行环境和无法核实的位置。只有清理白名单中的文件可按组隔离。

## 从预览到恢复

初次尝试只运行第一行。BATCH 用实际批次编号替换，每次执行都要使用刚从对应操作取得的独立令牌。令牌 15 分钟有效，仅用于校验预览。

```powershell
python -B scripts/space.py clean vscode-logs --details
# 核对清单，确认隔离后执行
python -B scripts/space.py clean vscode-logs --apply QUARANTINE_TOKEN
python -B scripts/space.py batches
python -B scripts/space.py restore BATCH
# 核对冲突，确认恢复后执行
python -B scripts/space.py restore BATCH --apply RESTORE_TOKEN
```

隔离前退出对应应用。先复制文件，校验主数据流和 NTFS 附加流的 SHA256，写入带校验值的批次清单，再逐项核实并移除原件。**同盘隔离不会释放该盘空间**，复制期间还需要额外空间。空间紧张时可先配置其他固定盘上的专用隔离目录。恢复会保留隔离副本，不覆盖同名文件。出现 partial、inspect_manually、conflicts 或 missing 时保留现有副本并检查，切勿自动清除。批次清单用于检测意外损坏，不能防御拥有同等权限的恶意修改。

## 永久清除

`python -B scripts/space.py purge BATCH` 只预览。先检查 original_absent（原路径缺失）和 original_different_or_unverified（原文件不同或无法验证）。这些文件可能只剩隔离副本。确认可永久放弃后才执行 `python -B scripts/space.py purge BATCH --apply PURGE_TOKEN`。清除绕过回收站，仅删除通过验证的批次数据文件，保留清单。请勿手工编辑批次。

原有 temp、temp-tree、dumps 和 npm-logs 组仍可用 `clean GROUP --permanent` 单独预览直接永久删除，再用同组 `--permanent --apply TOKEN` 执行。旧选项 `--delete-approved-temp` 仅接受 temp 的新永久删除预览令牌。新增日志组禁止直接永久删除。
