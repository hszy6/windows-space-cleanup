"""Evidence for user-facing cards. No paths, authorization or file operations here."""

import cleanup
import trends


def explain(row, lang="zh"):
    def t(zh, en):
        return en if lang == "en" else zh

    key = row["key"]
    if key == "downloads":
        return dict(
            meaning=t(
                "你选中的下载文件。只根据路径和扩展名归类，无法判断内容是否有用。",
                "Downloads you selected. Names and extensions cannot tell us whether they matter.",
            ),
            evidence=t(
                "只计入勾选后通过本地检查的文件，未检查压缩包内容。",
                "Only checked, eligible files count. Archive contents were not inspected.",
            ),
            impact=t(
                "原路径会失效，快捷方式可能打不开。暂存文件可能成为唯一副本。",
                "Links to the original location may break. The staged copy may be your only copy.",
            ),
            recovery=t(
                "保留暂存区和本机索引。恢复需要原目录和足够空间，会跳过同名文件。",
                "Keep the staging folder and local index. Restore needs the original folder and space. Conflicts are skipped.",
            ),
            question=t(
                "核对过每个文件，允许把它们放到另一个盘吗？",
                "Have you checked each file and agreed to move it?",
            ),
            skip="downloads",
        )
    days = row["days"]
    if key in ("temp", "temp-tree"):
        skip = "temp"
        meaning = t(
            "这是用户临时目录里的 .tmp 文件。软件在解压、安装或导出时可能会创建它们，无法确定具体来源。",
            "These .tmp files are in your user temp folder. Installers or exports may create them. Their precise origin is unknown.",
        )
        impact = t(
            "暂停的任务可能需要重来。放回文件也不保证能续传。",
            "A paused task may need to restart. Restoring files does not guarantee it can resume.",
        )
        question = t(
            "还有暂停的下载、解压、安装或导出要继续吗？",
            "Any downloads, extractions, installs or exports still to resume?",
        )
    elif key == "dumps":
        skip = "dumps"
        meaning = t(
            "这些 .dmp 文件位于用户崩溃转储目录，可能包含程序出错时的内存数据。",
            "These .dmp files in your crash dump folder may contain memory captured during a crash.",
        )
        impact = t(
            "移走后排查崩溃可能缺少线索。副本也可能含隐私，请勿外传。",
            "Moving them may hinder debugging. Keep the copies private.",
        )
        question = t("还需要请人排查程序闪退吗？", "Do you still need help investigating crashes?")
    else:
        skip = "logs"
        app = "npm" if key == "npm-logs" else cleanup.LOGS[key][2]
        meaning = t(
            f"这些 .log 文件位于 {app} 的日志目录，通常记录运行情况。未读取文件内容。",
            f"These .log files are in the log folder for {app}. They usually record activity. Contents were not read.",
        )
        impact = t(
            "移走后，客服或技术人员可能找不到以前的错误记录。",
            "Support may need these records to investigate previous errors.",
        )
        question = t(
            "还在排查软件故障，或需要把日志交给客服吗？",
            "Are you troubleshooting an issue or saving logs for support?",
        )
    return dict(
        meaning=meaning,
        evidence=t(
            f"这些文件已超过 {days} 天没有更新。检查时没有发现其他程序正在使用。",
            f"These files have not changed in over {days} days. No other program appeared to be using them during the check.",
        ),
        impact=impact,
        question=question,
        skip=skip,
        recovery=t(
            "复制到另一个盘并核对成功后才会移走原件。请保留副本。恢复时原盘要有足够空间，遇到同名文件会跳过。",
            "Restore the batch from quarantine. Keep the copies and leave space on the original drive. Conflicts are skipped.",
        ),
    )


def describe(report, lang="zh"):
    report["guidance"] = {step["key"]: explain(step, lang) for step in report["steps"]}
    report["pending_bytes"] = sum(item["bytes"] for item in report["files"] if not item["checked"])
    report["selected"] = [item["id"] for item in report["files"] if item["checked"]]
    return report


def growth(source, total, free, cfg):
    """Only compare observations of this volume. Never attribute a change to an app."""
    data = dict(drives={source + "\\": dict(total=total, free=free)}, folders=[])
    history = trends.history(data, days=cfg["days"], free_percent=cfg["warn_free"])
    if history.get("error"):
        return None
    series = history["volumes"].get(source)
    if (
        not series
        or not series["rate"]
        or series["rate"] <= 0
        or not series["delta"]
        or series["delta"] <= 0
    ):
        return None
    points = series["points"]
    return dict(samples=len(points), since=points[0]["time"], used_increase=series["delta"])
