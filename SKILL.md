---
name: windows-space-cleanup
description: 在 Windows 10/11 盘点 C 盘与用户空间，按预览清理旧临时文件、崩溃转储或 npm 日志，校验并迁移普通数据目录，释放原件或回滚。适用于 C 盘瘦身、查找大文件、聊天文件迁移与复核。
---

# Windows 系统盘空间助手

在 Windows 上使用 CPython 3.10+，可选 Codex 自带解释器。以下命令相对本 Skill 根目录。不要因找不到解释器自动安装依赖、改执行策略或使用管理员权限。按用户语言回复，不上传扫描报告、用户名、聊天内容、文件名或令牌。

## 先盘点

执行 `python -B scripts/space.py`。仅询问或泛泛要求优化时停在只读预览。需要查找大文件时执行 `python -B scripts/space.py scan --deep --top 15`。仅在需要定位具体文件时添加 `--show-paths`。脚本输出 JSON，单位为字节，用 MiB、GiB 展示。

1. 报告固定盘可用量，区分可能清理、适合迁移、已迁走和建议保留。review 是提示。missing 只代表候选路径缺失。partial、errors、links、unavailable 均需说明覆盖限制。核对 link_or_offline 的 target。不要把安装位置当作数据位置。
2. 用户目录深度统计与 folders、清理预览之间有重叠。使用 profile.bytes 作该次用户目录总量，勿累加不同视图。also_under、硬链接、稀疏文件和压缩会影响估算。不要承诺逻辑字节都会释放。
3. 账号文件、下载、照片、聊天、模型和虚拟磁盘均是用户数据。核对应用内设置和浏览器策略。系统、驱动、安装包缓存、分页文件、系统 TEMP 和云占位文件默认保留。浏览器缓存优先通过应用内功能清理。

## 清理

按选定组执行 `python -B scripts/space.py clean GROUP`。temp 为当前用户标准 Temp 顶层的 .tmp，temp-tree 递归包含同一顶层，二者只选一个。dumps 为 CrashDumps 顶层 .dmp。npm-logs 为标准 npm-cache/_logs 顶层 .log。均要求创建和修改超过 30 天。需要逐项核对才用 --details。

给出组、路径、递归范围、数量、大小、读取失败数及绕过回收站的后果。只在用户明确授权永久删除这一批后，将同组预览令牌原样传给 `python -B scripts/space.py clean GROUP --apply TOKEN`。令牌只校验预览，不是授权。禁用、无候选、用户不同意或快照改变时不得删除。过期后重新预览，有变化则重新取得授权。不得通过手写删除命令扩大范围。报告实际删除、跳过、错误和前后可用空间。

## 迁移

先读 [迁移与恢复](references/migration.md)。按指定源、目标和操作分别预览。迁移不会自动释放原件，不能把迁移请求当作删除原件或备份的授权。出现异常时先盘点现状并保留各副本。只在用户明确要求时执行恢复或回滚。不自动强杀程序、不创建常驻任务、不清理备份。
