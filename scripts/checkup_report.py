"""Private, script-free local details for the compact checkup result."""

from html import escape
from pathlib import Path

import audit
import checkup
import preferences

CSS = """
*{box-sizing:border-box}body{margin:0;background:#f5f6f3;color:#1b2a26;font:15px/1.65 "Segoe UI","Microsoft YaHei",sans-serif}
main{max-width:880px;margin:auto;padding:52px 24px}header{padding:0 6px 20px}h1,h2,h3,p{margin:0}h1{font-size:32px;margin:6px 0}
small,footer,p{color:#536761}small{font-size:14px}b,em{font-weight:600;color:#076457;font-style:normal;font-variant-numeric:tabular-nums}
section,aside{background:white;margin:14px 0;border:1px solid #dfe6e0;border-radius:18px;padding:24px 28px}
aside{background:#e2efe9;border:none;display:flex;gap:30px;flex-wrap:wrap}aside strong{font-size:23px;display:block;font-weight:600}
h2{font-size:20px;margin-bottom:4px}h2 b{font-size:15px;margin-right:14px}h3{margin:19px 0 0;font-size:15px}
article{padding:14px 0;border-bottom:1px solid #e7ece9}article:last-child{padding-bottom:0;border:0}
.line{display:flex;align-items:baseline;justify-content:space-between;gap:12px;overflow-wrap:anywhere}em{white-space:nowrap}
code{display:block;font:13px/1.55 Consolas,monospace;color:#536761;overflow-wrap:anywhere;margin:4px 0}
summary{cursor:pointer;font-weight:600;color:#076457;padding:8px 0}summary:focus-visible{outline:2px solid #076457}
details{margin-top:8px}footer{font-size:13px;margin:22px 6px}article p,details p{font-size:14px}
@media(max-width:560px){main{padding:24px 12px}section,aside{padding:18px}aside{gap:12px 25px}h1{font-size:26px}.line{flex-wrap:wrap;gap:0 10px}}
"""


def size(n):
    if n is None:
        return ""
    for unit, scale in (("GiB", 2**30), ("MiB", 2**20), ("KiB", 1024)):
        if n >= scale:
            return f"{n / scale:,.2f} {unit}"
    return f"{n:,} B"


def folder(path):
    visible = "".join(c if c.isprintable() else f"\\u{ord(c):04x}" for c in str(path))
    return f'<code><bdi dir="ltr">{escape(visible)}</bdi></code>'


def more(title, body):
    return f"<details><summary>{escape(title)}</summary>{body}</details>" if body else ""


def files(rows):
    return "".join(
        f'<div class="line">{folder(f["path"])}<em>{size(f["bytes"])}</em></div>' for f in rows
    )


def card(row, section):
    kind = row["setting"] if section == "settings" else row["kind"]
    title = escape(row["app"] + " · " + kind)
    n = size(row["bytes"])
    label = row["evidence"]
    if row.get("partial") and n:
        label += " · 部分统计"
    if section == "move":
        if row.get("target") and not row["partial"]:
            label += " · 可优先核对 " + row["target"][0] + " 盘"
        else:
            label += " · 暂无可确认容量的目标盘"
    if section == "elsewhere":
        label += " · " + row["target"][0] + " 盘"
    if row.get("status") == "missing":
        label += " · 目录未找到"
    items = more(f"逐项核对 {row.get('count') or 0:,} 个文件", files(row.get("items", [])))
    return (
        f'<article><div class="line"><strong>{title}</strong><em>{n}</em></div>'
        f"<small>{escape(label)}</small>{folder(row['path'])}<p>{escape(row['how'])}</p>{items}</article>"
    )


def cards(rows, key, limit=4):
    rendered = [card(r, key) for r in rows]
    return "".join(rendered[:limit]) + more(
        f"再看 {len(rows) - limit} 项", "".join(rendered[limit:])
    )


def document(data):
    source = escape(data["source"][0])
    highlight = checkup.highlights(data)
    sections = data["sections"]
    preview = [r for r in sections["clean"] if r["action"] == "preview"]
    apps = [r for r in sections["clean"] if r["action"] == "app"]
    move, settings = sections["move"], sections["settings"]
    counts = data["counts"]
    clean = (
        cards(preview, "clean") or "<p>未找到符合可恢复隔离规则的旧文件。无需手动清空临时目录。</p>"
    )
    if highlight["browsers"]:
        occupied = "、".join(
            escape(r["app"]) + " " + size(r["bytes"]) for r in highlight["browsers"]
        )
        clean += f"<h3>可先检查浏览器缓存</h3><p>{occupied}。仅清缓存，保留密码和登录状态。</p>"
    if apps:
        clean += (
            "<h3>在软件或系统设置中核对</h3><p>下面是目录占用。缓存可能重新生成，清理范围由软件决定。不要整目录删除。</p>"
            + cards(apps, "clean")
        )
    if data["downloads"]["count"]:
        clean += more(
            f"下载中有 {data['downloads']['count']} 个大文件，待你逐个选择",
            "<p>仅可预览跨盘暂存，默认全部保留。</p>" + files(data["download_items"]),
        )
    destinations = "　".join(
        escape(d["drive"][0]) + " 盘可用 " + size(d["free"]) for d in data["other"]
    )
    transfers = cards(move, "move")
    if not highlight["relocation"]:
        transfers = (
            "<p>未发现需要优先搬迁的大型软件数据。个人文件夹可以按使用习惯保留。</p>"
            + more("查看个人文件夹", transfers)
        )
    if destinations:
        transfers = f"<p>{destinations}。按单项容量估算，搬迁还需单独确认。</p>" + transfers
    transfers += more(
        "已在其他盘或通过链接转向其他盘", cards(sections["elsewhere"], "elsewhere", 1000)
    )
    settings_text = cards(settings, "settings")
    if not highlight["setting"]:
        settings_text = (
            "<p>在可核对的配置和工程目录中，未发现需要优先修改的项目保存位置。</p>"
            + more("核对其他保存位置", settings_text)
        )
    areas = [
        dict(
            path=r["path"] if r["name"] != "根目录文件" else "盘符根目录下的文件", bytes=r["bytes"]
        )
        for r in data["areas"]
    ]
    kinds = [
        dict(path=f"{r['kind']} · {r['count']:,} 个文件", bytes=r["bytes"]) for r in data["types"]
    ]
    details = (
        more("文件类型分布 · 不含系统及程序保护区域", files(kinds))
        + more("建议保留的目录和软件组件", cards(sections["keep"], "keep", 1000))
        + more("大文件 · 仅供核对，最多 50 个", files(data["large"]))
        + more("应用数据目录 · 100 MiB 起，最多 30 个", files(data["app_dirs"]))
        + more("盘符下的主要目录", files(areas))
    )
    checked = highlight["preview"]
    if data["allowed"]:
        destinations_hint = (
            "允许存放副本的盘为 " + "、".join(escape(d) for d in data["allowed"]) + "。"
        )
    else:
        destinations_hint = "尚未指定可以存放副本的盘。"
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{source} 盘空间体检</title><style>{CSS}</style><body><main>
<header><b>空间助手　/　仅本机查看</b><h1>{source} 盘空间体检</h1>
<p>共检查 {counts["files"]:,} 个文件。未清理文件、搬迁数据或修改软件设置。</p></header>
<aside><div>当前可用<strong>{size(data["current"])}</strong></div>
<div>可预览隔离<strong>{checked:,} 个文件</strong></div><div>首步预计立即腾出<strong>{size(data["immediate"])}</strong></div></aside>
<section><h2><b>01</b>哪些文件可以清理</h2>{clean}
<p>隔离需要再次确认。同盘隔离不释放空间。{destinations_hint}</p></section>
<section><h2><b>02</b>哪些数据适合搬家</h2><p>优先用软件自带的迁移功能，核对新位置可以正常打开后再处理原件。</p>{transfers}</section>
<section><h2><b>03</b>新项目和文件以后存在哪</h2>
<p>“配置字段”来自已读取的设置，需要核对当前使用的配置。工程文件或常见目录只能说明这里有数据。改默认位置不会搬走旧文件。</p>{settings_text}</section>
<section><h2>其余占用</h2><p>系统和程序等受保护位置已统计 {size(counts["system_bytes"])}。不同视图会重叠，各项不能直接相加。</p>{details}</section>
<footer>覆盖 {counts["folders"]:,} 个目录，按文件逻辑大小统计 {size(counts["bytes"])}，与磁盘实际占用有差异。已跳过 {counts["links"]:,} 个链接或占位项、{counts["excluded"]:,} 个排除项和 {counts["hardlinks"]:,} 个重复硬链接。读取失败 {counts["errors"]:,} 次，未能解析的配置项 {data["configuration_skipped"]:,} 个。仅核对已支持的软件，未识别的设置仍需在软件内确认。<br>1 GiB = 1,073,741,824 字节。报告包含个人路径，请勿转发。</footer></main></body></html>"""


def save(path, data):
    dest = preferences.valid_path(str(Path(path).absolute()))
    if (
        dest.suffix.lower() != ".html"
        or preferences.protected(dest)
        or not audit.plain(dest.parent)
    ):
        raise ValueError("Choose a new HTML file in a regular local folder")
    content = document(data)
    with dest.open("x", encoding="utf-8", errors="replace") as out:
        out.write(content)
