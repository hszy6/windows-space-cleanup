# 参与反馈 / Contributing

本项目处于公开预览阶段，授权状态见 [NOTICE](NOTICE.md)。欢迎报告问题、提出改进建议和分享模拟数据试用结果。提交代码前请先通过 Issue 与维护者确认范围及授权安排。不得提交第三方私有代码、真实报告或个人配置。安全问题走[私密渠道](SECURITY.md)。

Please start with an issue to agree on scope and permissions before submitting code. Use synthetic examples only. Read the [rights notice](NOTICE.md) and [security policy](SECURITY.md).

## 本地检查 / Local checks

在独立开发环境执行。Python 运行时不依赖这些开发工具。安装 Node.js 以运行报告交互测试。

```powershell
python -m pip install ruff==0.17.7 coverage==7.10.7
ruff check scripts tests tools examples setup_skill.py --select E4,E7,E9,F,I,B --target-version py310
ruff format --check scripts tests tools examples setup_skill.py --line-length 100 --target-version py310
python -B -m coverage run --source scripts -m unittest discover -s tests -v
python -m coverage report --precision=2 --fail-under=90
python -B tools/package_skill.py --output dist
python -B tools/check_bundle.py dist
```

跨盘测试需在运行前将 WSC_TEST_TARGET 设为另一块本地固定 NTFS 盘上已有的可写目录。测试仅可使用新建的临时夹具。为写入操作覆盖预览、拒绝、部分失败和恢复场景。保持默认只读，避免向报告加入敏感字段。

For cross-volume tests, point WSC_TEST_TARGET at a writable directory on a different fixed NTFS drive. Use fresh test directories, keep default actions read-only and cover rejection, interruption and recovery. Report skipped tests and platform limitations in your PR.

## 发布 / Releases

维护者更新 VERSION、CHANGELOG 和试用矩阵，核实本地测试及 main 的全部检查后，才推送对应 v 版本标签。自动流程重新测试、核对标签、验证 ZIP 并上传校验文件。含 -rc.N 的版本标为预发布。不要复用已有标签。常规推送及 PR 仅生成 CI 构件。

Maintainers update VERSION and the changelog, verify local and main checks, then push the matching v tag. The workflow tests and verifies the exact bundle before publishing. Release candidates are marked as prereleases. Never reuse a published version.
