# Windows C 盘空间助手

一个面向 Windows 10 / 11 的 Codex Skill。先查看哪些目录占用了系统盘，再决定清理临时文件还是迁移长期增长的数据。

## 安装

在 GitHub 选择 **Code → Download ZIP** 并解压。把包含 `SKILL.md` 的文件夹命名为 `windows-space-cleanup`，放入 `%USERPROFILE%\.codex\skills\`。如果已设置 `CODEX_HOME`，改用其下的 `skills` 目录。重新打开 Codex。

脚本需要 Python 3.10 或更高版本，仅使用标准库。可以使用 Codex 自带的 Python。

## 调用示例

```text
$windows-space-cleanup 帮我查看 C 盘空间，先不要改动任何文件。
$windows-space-cleanup 检查 QQ、微信、企业微信和下载目录是否已迁到其他盘。
$windows-space-cleanup 预览超过 30 天的临时文件，告诉我数量和大小。
```

也可以在项目根目录运行只读盘点，输出 JSON。

```powershell
python -B scripts/space.py
```

## 功能与限制

- 统计固定盘可用空间和常见目录的逻辑大小，识别目录联接。检查下载、聊天数据、浏览器缓存、开发工具、Codex、模型和部分 Docker / WSL 路径。自定义位置可能需要单独核实。
- 默认不删除文件。内置清理只针对当前用户标准 C 盘 Temp 顶层、创建和修改都超过 30 天的普通 `.tmp` 文件。确认对应预览后才执行，删除会绕过回收站。预览令牌只用于核对候选文件，不能代替人工确认。
- [迁移流程](references/migration.md) 供 Codex 按具体应用和授权范围执行。未提供一键搬迁所有软件的脚本。操作前请备份重要数据，确认目标盘容量和应用状态。
- 扫描范围有限。云端占位文件、无权限路径和链接目标可能跳过。逻辑大小和实际可释放空间可能不同。

分享扫描结果前，请隐去用户名和私人目录路径。脚本不会自行上传扫描报告。
