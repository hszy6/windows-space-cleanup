# 稳定性、恢复和扫描性能

以下命令从包含 SKILL.md 的目录运行。先核对环境和状态。恢复、清除残留和继续迁移均需单独预览及确认。

## 环境诊断

```powershell
python -B scripts/space.py doctor
python -B scripts/space.py operations --limit 20
python -B scripts/space.py batches
python -B scripts/space.py verify BATCH
```

- doctor 只读检查 Windows 与 Python 版本、配置、容量历史、操作历史、隔离区所在卷、扫描索引、任务计划程序和资源文件。review 表示至少有一项需要复核。写权限由系统访问标志估算，未实际创建测试文件。缺少计划任务时显示 not_installed，监控不会自行开启。
- operations 默认按时间倒序显示最近 50 条数据变更尝试，最多 500 条。记录动作、时间、结果、错误类别、批次和可用计数，不保存命令行、路径、令牌和文件名。纯预览不记入。started 可能代表运行中或异常中断，下次获取写锁并启动数据变更时，遗留记录转为 interrupted。stopped 或 partial 不能证明数据未经改动，先核对实际状态。
- 同一 Windows 账户下使用同一 LocalAppData 的新版 CLI 通过 changes.lock 协调清理、迁移、恢复、增量索引更新、监控运行及带 --record 的扫描。冲突时拒绝第二项写操作。进程结束后系统释放锁，锁文件可保留。外部软件和旧版本不会遵守此锁。勿在操作过程中改配置或启动对应应用。
- 运行状态默认位于 %LOCALAPPDATA%\WindowsSpaceCleanup。operations-v1.json 保存变更记录，inventory-v1.json 保存可选索引。状态及索引使用临时文件再替换。不要在操作进行时编辑这些文件。

## 隔离区

用 batches 核对批次编号、实际仍存在的载荷逻辑字节数、天数与状态。预警阈值由 JSON 中的 quarantine_warn_mib（默认 5120 MiB）和 quarantine_review_days（默认 30 天）控制。到期只提示复核，不自动销毁数据。普通扫描、HTML 报告与已开启的监控会提示异常。未知批次、清单、NTFS 附加流和文件系统开销不计入载荷字节数。

| 状态 | 处理方式 |
| --- | --- |
| available | 使用 verify 检查副本完整性及原位置状态，再决定是否预览 restore 或 purge |
| interrupted | 复制未提交。用 repair 预览可安全清除的冗余副本 |
| partial | 已进入移除原件阶段，部分文件可能仅剩隔离副本。先 verify，必要时 restore |
| inspect_manually | 路径、清单或校验异常。保留现场，不强制清除 |
| empty | 未找到剩余载荷，保留清单供核对 |

verify BATCH 读取文件并校验主流和附加流的 SHA-256，分别显示有效、缺失、损坏副本，以及原件匹配、缺失、不同或不可核实的计数。缺失可能来自先前清除。恢复时检查可用空间，跳过同名目标，保留隔离副本。

```powershell
python -B scripts/space.py repair BATCH
# 仅在确认放弃已核实的冗余副本后执行
python -B scripts/space.py repair BATCH --apply TOKEN
```

repair 仅适用于新版本在复制阶段中断的隔离批次，绕过回收站。需要原件和副本均匹配清单，执行时再次验证。不会删除原件。旧批次无有效清单、复制严重损坏或原件发生变化时需人工核对。绝不根据目录名称批量删除。

## 中断的迁移

```powershell
python -B scripts/space.py resume "C:\Users\Example\Documents\Data" "D:\Archive\Data"
```

仅适用于新版 move 在检查点写入后、联接切换前中断。使用当初相同的路径和配置，关闭写入程序。核实 verified_existing_bytes、required_free 和 retained_partial_files。获得继续迁移授权后，为原命令追加 --apply TOKEN。继续迁移会完成原始 move 的双份复制、校验与路径切换，不会自动 release。

按文件续传。完整文件通过校验后复用，未完成的文件从头复制。断电留下的 unfinished-*.part 在目标旁的 .wsc-state 目录中保留供人工核对。源数据、目录身份或两份副本异常时停止。原路径已消失时按[迁移恢复说明](../references/migration.md)核对 recover 条件。仍在使用联接时先评估 rollback。不得用 resume 强行覆盖冲突。

## 按需选择扫描方式

```powershell
python -B scripts/space.py scan --quick
python -B scripts/space.py scan --deep --workers 2 --progress
python -B scripts/space.py report --tree D:\Projects --incremental --output first.html
python -B scripts/space.py report --tree D:\Projects --incremental --output second.html
python -B scripts/space.py scan --deep --progress --cancel-file D:\stop-scan.flag
```

- quick 只查看磁盘容量和已有容量趋势，跳过软件目录、隔离区与清理候选。不能同时记录快照或请求详细分析。
- workers 默认为 1，可设 1 至 4。仅并发扫描不同常用位置，单个目录树仍串行遍历。机械盘、重叠目录或繁忙系统未必会加速。
- progress 将阶段性 JSON 写到标准错误，标准输出仍是最终结果。计数来自目录统计，重叠位置会重复计入工作量，无法据此推算总文件数。用 Ctrl+C 或在另一个窗口创建指定的取消标记停止扫描。标记存在时会拒绝重新开始，工具不会代删标记。等待中的系统调用可能延迟取消。取消退出码 130。已生成的报告或已提交的历史记录要单独核对。
- incremental 首次建立本地索引，之后仍枚举目录。按最多 512 个文件分组，比较路径、大小、时间和属性的组合摘要，仅对先前确认无多硬链接的匹配组复用元数据，减少独立文件查询。索引只保留上次成功扫描最多 15 万个分组的摘要。目录改名或枚举顺序变化会影响命中率。不会保存文件内容。
- 增量模式属于估算。并发写入、硬链接关系或保留时间戳的替换可能影响结果。需要精确核对时省略该选项。不可与 --record 同用。重复文件哈希、清理、隔离验证、恢复和迁移始终重新检查，不使用扫描索引。索引损坏时先关闭运行中的任务，备份并移走该索引后重建。

## 可重复性能测试

```powershell
python -B tools/benchmark.py --parent D:\Bench --counts 10000 100000 500000 1000000
```

选择已有且空间充足的本地 NTFS 目录。只在其下新建的临时目录内生成每个 1 字节的测试文件，每目录 500 个。默认仅测试 1 万个。大规模测试会显著增加磁盘读写，请预留时间等待创建和回收。计时只涵盖单线程目录统计、索引读写与计数校验前的操作。python_peak_bytes 为 tracemalloc 观测到的 Python 分配峰值，不含所有进程和系统缓存。每档依次测试全量、更新索引、立即复扫。上一档的索引会保留供下一档复用。

## 开发机实测（2026-12-14）

Windows 11 x64、CPython 3.12.16、单个 NTFS 测试树、单线程，每档只测一次。以下为本机观测，不能推断其他磁盘、真实业务目录或并发环境的速度。

| 文件数 | 全量秒数 | 索引更新秒数 | 增量复扫秒数 | 复扫复用项 | 复扫 Python 峰值 MiB |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 0.267 | 0.306 | 0.224 | 10,000 | 0.51 |
| 100,000 | 3.310 | 3.609 | 2.225 | 100,000 | 0.57 |
| 500,000 | 20.689 | 22.306 | 13.073 | 500,000 | 0.82 |
| 1,000,000 | 40.342 | 34.922 | 25.459 | 1,000,000 | 1.24 |

各档均核对文件数与逻辑字节数。100 万档全量与增量复扫的时间差约为 36.9%。这是相同文件集连续读取的差值，操作系统缓存也会影响结果。未包含生成和删除夹具、重复文件内容哈希、HTML 渲染或迁移校验。
