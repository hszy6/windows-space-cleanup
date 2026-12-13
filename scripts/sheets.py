"""Offline tabular exports from the public dashboard projection."""

import csv
import json
import re
from datetime import datetime
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile


def records(data):
    if "plan" in data:
        plan = data["plan"]
        for letter, health in plan["health"].items():
            yield "容量评分", dict(drive=letter, **health)
        for mode, option in plan["options"].items():
            yield (
                "优化方案",
                dict(
                    name=mode,
                    drive=plan["source"],
                    before=plan["free"],
                    after=option["projected"],
                    target=plan["target"],
                    **{k: v for k, v in option.items() if k != "steps"},
                ),
            )
            for step in option["steps"]:
                yield (
                    "方案步骤",
                    dict(name=step["label"], drive=plan["source"], strategy=mode, **step),
                )
    for key, label in [("disks", "磁盘"), ("rows", "应用目录"), ("cleanup", "清理预览")]:
        for row in data[key]:
            yield label, row
    for key, label in [
        ("tree", "目录树"),
        ("projects", "开发项目"),
        ("ai", "AI 工具"),
        ("comparison", "前后对比"),
    ]:
        for i, row in enumerate(data.get(key, {}).get("rows", [])):
            if key == "tree":
                row = dict(id=i, **row)
            if key == "comparison":
                for item in row.get("changes", []):
                    yield "目录用量变化", dict(drive=row["drive"], **item)
                row = {k: v for k, v in row.items() if k != "changes"}
            yield label, row
    for row in data.get("profile", {}).get("groups", []):
        yield "用户目录", row
    for row in data.get("profile", {}).get("files", []):
        yield "大文件", row
    for row in data.get("duplicates", {}).get("groups", []):
        yield "重复组", row
    for drive, stats in data.get("history", {}).get("volumes", {}).items():
        yield (
            "预警",
            dict(drive=drive, alerts=stats["alerts"], days_to_reserve=stats["days_to_reserve"]),
        )
        for change in stats["changes"]:
            yield "趋势用量变化", dict(drive=drive, **change)
        for item in stats["points"]:
            yield "历史", dict(drive=drive, **item)


def rows(data):
    if data.get("language") != "en":
        yield from raw_rows(data)
        return
    from english import LABELS, localized

    table = raw_rows(localized(data, data.get("private", False)))
    yield [LABELS[x] for x in next(table)]
    for row in table:
        row[1] = ("Sample · " if data.get("demo") else "") + LABELS[row[1].removeprefix("模拟 · ")]
        yield row


def raw_rows(data):
    yield [
        "生成时间",
        "分区",
        "名称",
        "磁盘",
        "字节",
        "文件数",
        "风险",
        "路径",
        "节点",
        "父节点",
        "之前可用字节",
        "之后可用字节",
        "可用变化",
        "用量变化",
        "观测时间",
        "数据类型",
        "建议",
        "其他属性 JSON",
    ]
    for label, r in records(data):
        fields = dict(r)

        def get(*keys, fields=fields):
            for k in keys:
                if k in fields:
                    return fields.pop(k)
            return None

        yield [
            data["created"],
            ("模拟 · " if data.get("demo") else "") + label,
            get("name", "app", "title", "artifact"),
            get("drive"),
            get("size", "bytes", "free"),
            get("files", "count"),
            get("risk"),
            get("path"),
            get("id"),
            get("parent"),
            get("before"),
            get("after"),
            get("gain"),
            get("delta"),
            datetime.fromtimestamp(get("time")).isoformat() if "time" in fields else None,
            get("kind", "tool"),
            get("advice"),
            json.dumps(fields, ensure_ascii=False),
        ]


def text(value):
    s = re.sub(r"[\x00-\x08\x0b-\x1f\ud800-\udfff\ufffe\uffff]", "�", str(value))
    if len(s.encode("utf-16-le")) > 65534:
        raise ValueError("Cell too large for Excel. Use HTML or omit --show-paths.")
    return s


def safe(value):
    if not isinstance(value, str):
        return value
    s = text(value)
    return "'" + s if re.match(r"^[\s\ufeff]*[=+\-@＝＋－＠]", s) else s


def cell(v):
    if v is None:
        return "<c/>"
    if type(v) in (int, float):
        return f"<c><v>{v}</v></c>"
    return '<c t="inlineStr"><is><t xml:space="preserve">' + escape(text(v)) + "</t></is></c>"


def workbook(lines):
    ns = "http://schemas.openxmlformats.org/"
    main = ns + "spreadsheetml/2006/main"
    rel = ns + "officeDocument/2006/relationships"

    def links(kind, target):
        return f'<Relationships xmlns="{ns}package/2006/relationships"><Relationship Id="rId1" Type="{rel}/{kind}" Target="{target}"/></Relationships>'

    content = "".join("<row>" + "".join(map(cell, r)) + "</row>" for r in lines)
    return {
        "[Content_Types].xml": f'<Types xmlns="{ns}package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
        "_rels/.rels": links("officeDocument", "xl/workbook.xml"),
        "xl/_rels/workbook.xml.rels": links("worksheet", "worksheets/sheet1.xml"),
        "xl/workbook.xml": f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets><sheet name="空间分析" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{main}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols><col min="1" max="17" width="22" customWidth="1"/><col min="18" max="18" width="60" customWidth="1"/></cols><sheetData>{content}</sheetData><autoFilter ref="A1:R{len(lines)}"/></worksheet>',
    }


def write(data, path):
    lines = list(rows(data))
    if path.suffix.lower() == ".csv":
        values = [[safe(v) for v in line] for line in lines]
        with path.open("x", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows(values)
    else:
        parts = workbook(lines)
        with ZipFile(path, "x", ZIP_DEFLATED) as z:
            for name, xml in parts.items():
                z.writestr(name, xml)
    return dict(
        status="created",
        file=str(path.absolute()),
        entries=len(lines) - 1,
        includes_private_paths=data["private"],
    )
