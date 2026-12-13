# 以目标可用空间制定计划 / Free-space planning

例如希望 C 盘最终有 60 GiB 可用，并优先考虑 D 盘。先查看三种方案，再决定是否采取操作。命令不会自动清理或迁移。报告使用新文件名。

```powershell
python -B scripts/space.py plan --source-drive C: --destination-drive D: --goal-gib 60
python -B scripts/space.py report --output plan.html --goal-gib 60 --destination-drive D: --strategy balanced
python -B scripts/space.py report --output plan.xlsx --goal-gib 60 --lang en
python -B examples/demo.py example.html --lang en
```

The target is final free space in GiB. The default is the configured free-space warning threshold. Use --lang en for English HTML, CSV or XLSX. The offline HTML language switch preserves the strategy and theme and resets the filters. Quick reports omit the plan. The JSON command returns all three options. No plan authorizes changes.

|策略 / Strategy|范围|Included candidates|
|---|---|---|
|conservative 保守|顶层旧临时文件、符合条件的日志|Eligible logs and top-level temporary files|
|balanced 均衡|另评估子目录临时文件、崩溃转储和个人文件迁移|Also recursive temp, crash dumps and personal files|
|deep 深度|另评估聊天数据和模型的应用内迁移|Also app-managed chat and model relocation|

- 先按风险从低到高，再按大小从大到小选择，达到目标就停止。目录整项计入，可能超出目标。受保护、不可完整读取、嵌套或重叠的项目不重复累计。缓存只供检查，重复组不折算为收益。
- 默认源盘 C，目标盘默认为扣除预警保留空间后余量最多的其他本地固定盘。隔离区沿用配置。隔离预算按大小加每文件 4 KiB 和每批 1 MiB，迁移按两份加每文件 8 KiB 和每项 64 MiB，按盘累加。实际操作仍需复核可用量、权限和应用支持。
- immediate 只计算跨盘隔离后的预计即时收益。gain 还假设已核验并另行确认永久清除同盘隔离项或释放原件。两者不能相加。remaining 是未满足的目标差额。逻辑字节不等于物理释放量，特别是稀疏文件、压缩和硬链接。增量结果需完整复扫。
- 容量基础分为可用空间除以两倍预警线，再乘 100 并限制到 100。突增、预计很快到达预警线、超基线各扣 10 分，最低 0。低于 40 分或已到预警线为紧张，低于 75 分为关注，其余为充足。此分数不检测硬件故障。
- Estimates use logical bytes. Immediate gain covers cross-drive quarantine only. Total gain assumes verification and separate approval to release originals or purge local quarantine. Capacity scores reflect free space and trends only.

## 离线升级与回退 / Offline upgrade and rollback

先校验可信新版 ZIP 的 SHA-256。停止运行中的任务，暂停计划监控。在安装目录之外解压并从新版目录执行。默认使用 CODEX_HOME 或用户目录下的 .codex。遇联接时追加 --home 和实际主目录绝对路径。以下命令按需分别运行。

```powershell
python -B setup_skill.py upgrade
python -B setup_skill.py upgrade --apply
python -B setup_skill.py versions
python -B setup_skill.py rollback --backup BACKUP_NAME
python -B setup_skill.py rollback --backup BACKUP_NAME --apply
```

升级仅接受更高版本，先暂存并逐文件核对，再将现有目录整体备份到主目录内的 skill-backups。自定义文件保留在备份中。备份会占用空间。替换失败时尝试还原，断电后如安装目录缺失可从外部新版包恢复。versions 显示备份名、版本及校验状态，BACKUP_NAME 请替换为完整备份目录名。省略 --backup 默认按清单修改时间选择最新备份。回退保留被替换版本。缺少校验清单的旧备份不参与自动回退。校验可发现意外修改，不能认证来源。设置、历史、隔离文件和数据迁移不随代码回退。重启 Codex 后核验版本，按需恢复监控。

Verify the new ZIP against a trusted checksum, pause scheduled runs and run setup from a separate extracted directory. Preview by omitting --apply. Upgrade keeps the old folder under skill-backups. Use versions to find the full backup name and verify integrity. Rollback defaults to the latest manifest and keeps the replaced installation. Settings, history, quarantined data and prior file operations are unaffected. Restart Codex after switching versions.
