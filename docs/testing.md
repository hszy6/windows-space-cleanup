# 兼容性与试用 / Compatibility and user trials

## 验证范围 / Evidence

| 环境 | 验证内容 | 证据 |
| --- | --- | --- |
| Windows 11 家庭中文版 x64，版本 10.0.26200 | 本地临时夹具、跨盘迁移和恢复、离线导出及安装包 | 本地开发验证 |
| GitHub Windows Server 2022，Python 3.10、3.11 | 跨盘、单元测试和报告交互 | [按提交检查实际结果](https://github.com/hszy6/windows-space-cleanup/actions/workflows/windows.yml) |
| GitHub Windows Server 2025，Python 3.12、3.13、3.14 | 同上，3.12 另检查静态质量和覆盖率 | [按提交检查实际结果](https://github.com/hszy6/windows-space-cleanup/actions/workflows/windows.yml) |
| Windows 10、ARM64、受管设备和其他语言的桌面系统 | 待真实设备验证 | 欢迎参与试用 |

服务端测试不代表所有桌面版本。报告交互使用模拟 DOM。监控使用模拟通知和临时历史数据。计划任务的长期运行、真实桌面通知和辅助功能仍需人工确认。预览发布时不预设外部试用人数或满意度。

Hosted Windows tests do not certify desktop versions. Windows 10, ARM64, managed devices, desktop notifications and accessibility need additional user trials. A passing CI run is not a user endorsement.

## 五分钟试用 / Five-minute trial

下载带版本号的 ZIP 并核对校验值。解压后在包含 SKILL.md 的目录运行下列命令，使用新的输出文件名。无需管理员权限，也不必安装 Skill。演示不扫描个人文件，不启用监控。

Verify the ZIP checksum and extract it. From the folder containing SKILL.md, generate synthetic reports. No administrator account or installation is needed.

```powershell
python -B examples/demo.py trial.html
python -B examples/demo.py trial.csv
python -B examples/demo.py trial.xlsx
```

1. 打开 HTML，找到最大的目录，点击进入并返回根目录。Find the largest folder, enter it and return to the root.
2. 切换深色模式，缩窄窗口并用键盘操作筛选器。Toggle dark mode, resize the window and try keyboard navigation.
3. 核对模拟对比结果，C 盘可用空间增加 5 GiB，D 盘减少 5 GiB。Check the simulated changes of +5 GiB and −5 GiB.
4. 打开两份表格，检查中文、负数、行数和筛选器。Check text, signed values and row counts in both files, plus filtering in Excel.
5. 通过[试用反馈](https://github.com/hszy6/windows-space-cleanup/issues/new?template=trial.yml)记录完成情况、耗时、设备类型、障碍和期望行为。不填写用户名、设备序列号或真实路径。Report outcomes, time spent and obstacles without identifiers or real data.

维护者按版本汇总独立参与者、操作系统、失败步骤和已解决问题。只统计实际收到的反馈。发现数据风险时停止试用并按[安全说明](../SECURITY.md)私下反馈。
