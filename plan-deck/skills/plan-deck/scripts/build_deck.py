# /// script
# requires-python = ">=3.11"
# dependencies = ["python-pptx==1.0.2"]
# ///
"""計画の JSON から、計画書のスライド（.pptx）を作る。

使い方:
    uv run --system-certs build_deck.py plan.json out.pptx [--only 4,7]

JSON の形は references/plan-json.md を参照。見た目（配色・書体・余白）の正本はこのファイル。
文字があふれそうな箇所は、標準エラーに「警告:」で出す。
"""
import argparse
import copy
import json
import math
import sys
import unicodedata
from datetime import UTC, date, datetime, timedelta

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

# ---- 見た目の決まり（Sumi Shu の配色） ------------------------------------
INK, INK2, INK3 = "222222", "4A4F57", "656B75"
RULE, PAPER, SUNK, BAR = "D5D9DF", "FFFFFF", "F1F3F6", "A9AFB8"
MAIN, MAIN_SOFT = "1F3A5F", "E8EDF4"
SUB, SUB_INK, SUB_SOFT = "C53D13", "B23510", "FBEDE8"
SERIF, SANS = "BIZ UDPMincho", "BIZ UDPGothic"  # Google スライドに変換しても置き換わらない書体から選ぶ

PAGE_W, PAGE_H, MARGIN = 13.333, 7.5, 0.6
BODY_W = PAGE_W - MARGIN * 2
BODY_TOP, BODY_TOP_NO_LEAD, BODY_BOTTOM = 2.25, 1.8, 6.85
LINE = 1.3  # 1 行の高さ（文字の大きさに対する比）

warnings: list[str] = []


def warn(where: str, message: str) -> None:
    warnings.append(f"警告: {where}: {message}")


# ---- 文字の量の見積もり ------------------------------------------------------
def em(text: str) -> float:
    """全角 1 文字を 1 とした文字幅。係数は BIZ UDPGothic の実測値。"""
    return sum(char_width(c) for c in text)


def char_width(c: str) -> float:
    if c in "、。":
        return 0.6
    if c in "（）「」〔〕":
        return 0.5
    if c == " ":
        return 0.33
    if unicodedata.east_asian_width(c) in "WFA":
        return 1.0
    return 0.77 if c.isdigit() or c.isupper() else 0.6


def line_count(text: str, width_in: float, size: float) -> int:
    per_line = max(width_in * 72 / size, 1)
    return sum(max(1, math.ceil(em(p) / per_line - 0.02)) for p in str(text).split("\n"))


def text_height(text: str, width_in: float, size: float) -> float:
    return line_count(text, width_in, size) * size * LINE / 72


# ---- 部品 --------------------------------------------------------------------
def rgb(value: str) -> RGBColor:
    return RGBColor.from_string(value)


def style_run(run, size, color=INK, bold=False, font=SANS):
    run.font.size, run.font.bold, run.font.name = Pt(size), bold, font
    run.font.color.rgb = rgb(color)
    props = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        for old in props.findall(qn(tag)):
            props.remove(old)
        etree.SubElement(props, qn(tag)).set("typeface", font)


def write(frame, text, size, color=INK, bold=False, font=SANS, align=PP_ALIGN.LEFT, gap=0):
    """text の改行ごとに段落を作る。`**語**` は太字にする。"""
    for i, line in enumerate(str(text).split("\n")):
        para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        para.alignment = align
        para.line_spacing = LINE
        if gap and i:
            para.space_before = Pt(gap)
        for j, part in enumerate(line.split("**")):
            if part:
                run = para.add_run()
                run.text = part
                style_run(run, size, color, bold or j % 2 == 1, font)


def box(slide, x, y, w, h, text="", size=14, *, shape=MSO_SHAPE.RECTANGLE, fill=None, line=None,
        color=INK, bold=False, font=SANS, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, inset=0.0,
        weight=1.0, dash=False, gap=0, where=""):
    if fill is None and line is None and shape == MSO_SHAPE.RECTANGLE:
        item = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    else:
        item = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
        item.shadow.inherit = False
        if fill:
            item.fill.solid()
            item.fill.fore_color.rgb = rgb(fill)
        else:
            item.fill.background()
        if line:
            item.line.color.rgb = rgb(line)
            item.line.width = Pt(weight)
            if dash:
                item.line.dash_style = 4
        else:
            item.line.fill.background()
    frame = item.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = anchor
    frame.margin_left = frame.margin_right = Inches(inset)
    frame.margin_top = frame.margin_bottom = Inches(min(inset, 0.06))
    if text:
        write(frame, text, size, color, bold, font, align, gap)
        needed = text_height(str(text).replace("**", ""), w - inset * 2, size) + gap * str(text).count("\n") / 72
        if needed > h + 0.05:
            warn(where or "box", f"文字があふれる見込み（必要 {needed:.2f}in / 枠 {h:.2f}in）: {str(text)[:24]}")
    return item


def segment(slide, x1, y1, x2, y2, color=INK3, weight=1.25, arrow=False, dash=False):
    item = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    finish_line(item, color, weight, arrow, dash)
    return item


def finish_line(item, color, weight, arrow, dash):
    item._element.find(qn("p:style")).find(qn("a:effectRef")).set("idx", "0")  # テーマの影を付けない
    item.line.color.rgb = rgb(color)
    item.line.width = Pt(weight)
    if dash:
        item.line.dash_style = 4
    if arrow:
        ln = item.line._get_or_add_ln()
        etree.SubElement(ln, qn("a:tailEnd")).set("type", "triangle")


def cell_border(cell, side, color, weight):
    props = cell._tc.get_or_add_tcPr()
    line = etree.SubElement(props, qn(f"a:{side}"))
    if color is None:
        line.set("w", "0")
        etree.SubElement(line, qn("a:noFill"))
        return
    line.set("w", str(int(weight * 12700)))
    fill = etree.SubElement(line, qn("a:solidFill"))
    etree.SubElement(fill, qn("a:srgbClr")).set("val", color)


def table(slide, x, y, w, columns, rows, widths=None, size=14, hl_col=None, hl_row=None,
          bold_first=True, where="", limit=BODY_BOTTOM):
    """見出しの下に濃い線、行の間に薄い線だけを引く表。下端の y を返す。"""
    widths = widths or [1] * len(columns)
    total = sum(widths)
    widths = [w * v / total for v in widths]
    pad_x, pad_y = 0.09, 0.075
    head_size = size - 1
    heights = [max(text_height(c, widths[i] - pad_x * 2, head_size) for i, c in enumerate(columns)) + pad_y * 2]
    for row in rows:
        if len(row) != len(columns):
            raise SystemExit(f"{where}: 列の数が合わない行がある: {row}")
        heights.append(max(text_height(str(c).replace("**", ""), widths[i] - pad_x * 2, size)
                           for i, c in enumerate(row)) + pad_y * 2)
    bottom = y + sum(heights)
    if bottom > limit + 0.02:
        warn(where, f"表が下にはみ出す見込み（下端 {bottom:.2f}in / 限度 {limit:.2f}in）。行を減らすか、シートに移す")
    frame = slide.shapes.add_table(len(rows) + 1, len(columns), Inches(x), Inches(y), Inches(w), Inches(sum(heights)))
    grid = frame.table
    props = grid._tbl.tblPr
    for name in ("firstRow", "bandRow"):
        props.set(name, "0")
    style = props.find(qn("a:tableStyleId"))
    if style is not None:
        style.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"
    for i, value in enumerate(widths):
        grid.columns[i].width = Inches(value)
    for r, values in enumerate([columns, *rows]):
        grid.rows[r].height = Inches(heights[r])
        for c, value in enumerate(values):
            cell = grid.cell(r, c)
            cell.margin_left = cell.margin_right = Inches(pad_x)
            cell.margin_top = cell.margin_bottom = Inches(pad_y)
            cell.vertical_anchor = MSO_ANCHOR.BOTTOM if r == 0 else MSO_ANCHOR.TOP
            value = str(value)
            marked = r and value.startswith("!")  # 先頭の「!」は問題のあるセル（朱）
            value = value[1:] if marked else value
            chosen = (hl_col is not None and c == hl_col) or (hl_row is not None and r - 1 == hl_row)
            if r == 0:
                write(cell.text_frame, value, head_size, MAIN if chosen else INK3, True)
            else:
                write(cell.text_frame, value, size, SUB_INK if marked else INK, bold_first and c == 0)
            if chosen:
                cell.fill.solid()
                cell.fill.fore_color.rgb = rgb(MAIN_SOFT)
            else:
                cell.fill.background()
            fill = cell._tc.tcPr.find(qn("a:solidFill"))
            fill = fill if fill is not None else cell._tc.tcPr.find(qn("a:noFill"))
            for side in ("lnL", "lnR"):
                cell_border(cell, side, None, 0)
            cell_border(cell, "lnT", INK if r == 1 else (RULE if r else None), 1.5 if r == 1 else 0.75)
            cell_border(cell, "lnB", INK if r == 0 else RULE, 1.5 if r == 0 else 0.75)
            if fill is not None:  # 罫線は塗りより前に置く決まり
                cell._tc.tcPr.remove(fill)
                cell._tc.tcPr.append(fill)
    return bottom


def label(slide, x, y, w, text, color=INK3, size=13):
    box(slide, x, y, w, 0.3, text, size, color=color, bold=True)


# ---- 紙面の骨組み ------------------------------------------------------------
class Deck:
    def __init__(self, plan):
        self.meta, self.book = plan["meta"], plan.get("book", {})
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(PAGE_W), Inches(PAGE_H)
        self._theme()
        self.layout = self._title_only()

    def _theme(self):
        """新しく足した文字も同じ書体・色になるよう、テーマを書き換える。"""
        master = self.prs.slide_master
        part = next(r.target_part for r in master.part.rels.values() if r.reltype.endswith("/theme"))
        root = etree.fromstring(part.blob)
        ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        for tag, font in (("majorFont", SERIF), ("minorFont", SANS)):
            node = root.find(f".//a:{tag}", ns)
            for child in ("latin", "ea"):
                node.find(f"a:{child}", ns).set("typeface", font)
        colors = {"dk1": INK, "lt1": PAPER, "dk2": INK2, "lt2": SUNK, "accent1": MAIN, "accent2": SUB,
                  "accent3": INK3, "accent4": MAIN_SOFT, "accent5": SUB_SOFT, "accent6": RULE, "hlink": MAIN,
                  "folHlink": INK2}
        scheme = root.find(".//a:clrScheme", ns)
        for name, value in colors.items():
            node = scheme.find(f"a:{name}", ns)
            for child in list(node):
                node.remove(child)
            etree.SubElement(node, qn("a:srgbClr")).set("val", value)
        part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    def _title_only(self):
        """使うレイアウトを「タイトルのみ」だけにして、タイトルの位置を決める。"""
        keep = self.prs.slide_layouts.get_by_name("Title Only")
        for layout in list(self.prs.slide_layouts):
            if layout is not keep:
                self.prs.slide_layouts.remove(layout)
        for owner in (self.prs.slide_master, keep):
            for shape in list(owner.placeholders):
                if shape.placeholder_format.type == 1:  # TITLE
                    shape.left, shape.top = Inches(MARGIN), Inches(0.38)
                    shape.width, shape.height = Inches(BODY_W), Inches(1.0)
                elif owner is keep or shape.placeholder_format.type != 2:
                    shape._element.getparent().remove(shape._element)
                else:
                    shape.left, shape.top = Inches(MARGIN), Inches(BODY_TOP)
                    shape.width, shape.height = Inches(BODY_W), Inches(BODY_BOTTOM - BODY_TOP)
        return keep

    def add(self, spec, number):
        slide = self.prs.slides.add_slide(self.layout)
        where = f"{number} 枚目（{spec['kind']}）"
        cover = spec["kind"] == "cover"
        title, size = spec.get("title") or self.meta["title"], 40 if cover else 28
        shape = slide.shapes.title
        if cover:
            shape.left, shape.top, shape.width, shape.height = (Inches(v) for v in (MARGIN, 2.1, BODY_W, 1.6))
        frame = shape.text_frame
        frame.word_wrap = True
        frame.vertical_anchor = MSO_ANCHOR.BOTTOM
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        write(frame, title, size, INK, True, SERIF)
        if line_count(title, BODY_W, size) > 2:
            warn(where, f"見出しが 3 行になる見込み: {title[:24]}")
        elif 0 < em(title) * size / 72 - BODY_W < 3 * size / 72:
            warn(where, f"見出しの 2 行目が、2 文字ほどになる見込み。1 行に縮める: {title[:24]}")
        if spec.get("section"):
            box(slide, MARGIN, 0.17, BODY_W, 0.24, spec["section"], 12, color=INK3)
        if spec.get("lead"):
            box(slide, MARGIN, 1.52, BODY_W, 0.6, spec["lead"], 15, color=INK2, where=where)
        body_top = BODY_TOP if spec.get("lead") else BODY_TOP_NO_LEAD
        if spec["kind"] == "chart":  # グラフの数字は、台帳と同じ book から取る
            spec = {**spec, "data": self.book.get(CHART[spec["chart"]][0])}
        RENDER[spec["kind"]](slide, spec, self.meta, body_top, where)
        if not cover:
            self._footer(slide, spec, number)
        if spec.get("notes"):
            slide.notes_slide.notes_text_frame.text = spec["notes"]

    def _footer(self, slide, spec, number):
        left = f"{self.meta['short']}　版 {self.meta['version']}（{self.meta['status']}）"
        if spec.get("sheet"):
            item = box(slide, MARGIN + 5.2, 7.0, 6.0, 0.28, f"{spec.get('sheet_label', '全件')}はシートの「{spec['sheet']}」", 11,
                       color=MAIN, align=PP_ALIGN.RIGHT)
            if self.meta.get("sheet_url"):
                item.text_frame.paragraphs[0].runs[0].hyperlink.address = self.meta["sheet_url"]
        box(slide, MARGIN, 7.0, 5.2, 0.28, left, 11, color=INK3)
        page = box(slide, PAGE_W - MARGIN - 0.8, 7.0, 0.8, 0.28, str(number), 11, color=INK3, align=PP_ALIGN.RIGHT)
        run = page.text_frame.paragraphs[0].runs[0]._r
        field = etree.Element(qn("a:fld"), id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}", type="slidenum")
        for child in run:
            field.append(copy.deepcopy(child))
        run.getparent().replace(run, field)


# ---- 本編の紙面 --------------------------------------------------------------
def cover(slide, spec, meta, body_top, where):
    box(slide, MARGIN, 3.95, BODY_W, 0.5, meta["subtitle"], 18, color=INK2)
    fields = [("状態", meta["status"]), ("版", meta["version"]), ("更新日", meta["updated"]),
              ("作成", meta["author"]), ("承認", meta["approver"])]
    width = BODY_W / len(fields)
    for i, (name, value) in enumerate(fields):
        label(slide, MARGIN + width * i, 5.5, width, name)
        box(slide, MARGIN + width * i, 5.82, width - 0.2, 0.6, value, 16, bold=i == 0,
            color=MAIN if i == 0 else INK, where=where)
    if meta.get("note"):
        box(slide, MARGIN, 6.85, BODY_W, 0.3, meta["note"], 12, color=INK3)


def summary(slide, spec, meta, body_top, where):
    left_w, gap = 5.7, 0.45
    y = body_top
    for item in spec["points"]:
        label(slide, MARGIN, y, left_w, item["label"])
        height = text_height(item["text"], left_w, 15)
        box(slide, MARGIN, y + 0.3, left_w, height + 0.05, item["text"], 15, where=where)
        y += height + 0.62
    if y - 0.2 > BODY_BOTTOM:
        warn(where, "左の要約が下にはみ出す見込み")
    x, w = MARGIN + left_w + gap, BODY_W - left_w - gap
    texts = [f"{d['what']}\n**{d['who']}、{d['by']} まで**" for d in spec["decisions"]]
    heights = [text_height(t.replace("**", ""), w - 0.5, 15) + 0.14 for t in texts]
    top = body_top
    box(slide, x, top, w, 0.62 + sum(heights), fill=MAIN_SOFT)
    label(slide, x + 0.25, top + 0.14, w - 0.5, "決めてほしいこと", MAIN)
    inner = top + 0.5
    for text, height in zip(texts, heights):
        box(slide, x + 0.25, inner, w - 0.5, height, text, 15, where=where)
        inner += height
    if spec.get("asks"):
        ask_top = top + 0.62 + sum(heights) + 0.3
        label(slide, x, ask_top, w, "各チームへの依頼（期限の早い順）")
        table(slide, x, ask_top + 0.32, w, ["期限", "チーム", "依頼"],
              [[a["by"], a["team"], a["what"]] for a in spec["asks"]], [0.95, 1.4, 3.5], 14, where=where)


def columns(slide, spec, meta, body_top, where):
    items, gap = spec["columns"], 0.5
    width = (BODY_W - gap * (len(items) - 1)) / len(items)
    for i, item in enumerate(items):
        x = MARGIN + (width + gap) * i
        label(slide, x, body_top + 0.15, width, item["label"])
        y = body_top + 0.5
        if item.get("figure"):
            size = 32
            box(slide, x, y, width, text_height(item["figure"], width, size) + 0.1, item["figure"], size,
                color=MAIN if item.get("hl") else INK, bold=True, font=SERIF, where=where)
            y += text_height(item["figure"], width, size) + 0.3
        box(slide, x, y, width, BODY_BOTTOM - y, item["text"], 16, gap=8, where=where)


def grid_table(slide, spec, meta, body_top, where):
    note = spec.get("note")
    note_h = text_height(note, BODY_W, 14) if note else 0
    bottom = table(slide, MARGIN, body_top, BODY_W, spec["columns"], spec["rows"], spec.get("widths"),
                   spec.get("size", 14), spec.get("hl_col"), spec.get("hl_row"), where=where,
                   limit=BODY_BOTTOM - (note_h + 0.25 if note else 0))
    if note:
        box(slide, MARGIN, min(bottom + 0.25, BODY_BOTTOM - note_h), BODY_W, note_h + 0.05, note, 14,
            color=INK2, where=where)


def scope(slide, spec, meta, body_top, where):
    gap, left_w = 0.6, 5.2
    right_w = BODY_W - left_w - gap
    label(slide, MARGIN, body_top, left_w, "やること", MAIN, 14)
    table(slide, MARGIN, body_top + 0.35, left_w, ["対象", "できるようになること"], spec["in"], [1, 1.7], 14,
          where=where)
    x = MARGIN + left_w + gap
    label(slide, x, body_top, right_w, "やらないこと", INK2, 14)
    table(slide, x, body_top + 0.35, right_w, ["対象外", "理由と、次に考える時期"], spec["out"], [1, 1.9], 14,
          where=where)


def before_after(slide, spec, meta, body_top, where):
    lane_x, area_w = MARGIN + 1.25, BODY_W - 1.25
    cols = sum(s.get("span", 1) for s in spec["before"])
    unit, gap, height = area_w / cols, 0.22, 1.32

    def lane(y, name, steps, strong):
        box(slide, MARGIN, y, 1.1, height, name, 18, bold=True, font=SERIF, anchor=MSO_ANCHOR.MIDDLE,
            color=MAIN if strong else INK, where=where)
        at, previous = 0, None
        for step in steps:
            span = step.get("span", 1)
            x, w = lane_x + unit * at, unit * span - gap
            fill, line = PAPER, INK3
            if step.get("problem"):
                fill, line = SUB_SOFT, SUB
            elif strong:
                fill, line = MAIN_SOFT, MAIN
            item = box(slide, x, y, w, height, f"**{step['who']}**\n{step['what']}", 13, fill=fill, line=line,
                       inset=0.1, anchor=MSO_ANCHOR.MIDDLE, where=where)
            if previous is not None:
                connect(slide, previous, item, 3, 1)
            previous, at = item, at + span
        if at != cols:
            warn(where, f"「{name}」の span の合計 {at} が、もう一方の {cols} と違う")

    lane(body_top + 0.05, "今", spec["before"], False)
    lane(body_top + 0.05 + height + 0.42, "これから", spec["after"], True)
    y = body_top + 0.05 + height * 2 + 0.42 + 0.35
    if spec.get("effects"):
        width = area_w / len(spec["effects"])
        for i, item in enumerate(spec["effects"]):
            box(slide, lane_x + width * i, y, width - 0.3, BODY_BOTTOM - y, f"**{item['label']}**\n{item['text']}", 14,
                gap=2, where=where)


def context(slide, spec, meta, body_top, where):
    top, bottom = body_top + 0.35, BODY_BOTTOM - 0.55
    side_w, sys_w = 3.3, 3.4
    sys_x = (PAGE_W - sys_w) / 2
    box(slide, sys_x, top + 0.35, sys_w, bottom - top - 0.7,
                 f"**{spec['system']['name']}**\n{spec['system']['text']}", 15, fill=MAIN_SOFT, line=MAIN, weight=1.75,
                 inset=0.2, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER, gap=6, where=where)
    for items, x, left in ((spec["people"], MARGIN, True), (spec["systems"], PAGE_W - MARGIN - side_w, False)):
        slot = (bottom - top) / max(len(items), 1)
        label(slide, x, top - 0.25, side_w, "使う人" if left else "つながるシステム")
        for i, item in enumerate(items):
            h = min(1.25, slot - 0.3)
            y = top + slot * i + (slot - h) / 2
            box(slide, x, y, side_w, h, f"**{item['name']}**\n{item['text']}", 14, fill=PAPER, line=INK3, inset=0.15,
                anchor=MSO_ANCHOR.MIDDLE, shape=MSO_SHAPE.ROUNDED_RECTANGLE if left else MSO_SHAPE.RECTANGLE,
                gap=2, where=where)
            mid = y + h / 2
            a, b = (x + side_w, sys_x) if left else (sys_x + sys_w, x)
            segment(slide, a, mid, b, mid, arrow=True)
            box(slide, a + 0.05, mid - 0.34, b - a - 0.1, 0.3, item["arrow"], 12, color=INK2, align=PP_ALIGN.CENTER,
                where=where)
    if spec.get("note"):
        box(slide, MARGIN, BODY_BOTTOM - 0.35, BODY_W, 0.35, spec["note"], 14, color=INK2, where=where)


def timeline(slide, spec, meta, body_top, where):
    start, end = (date.fromisoformat(spec[k]) for k in ("start", "end"))
    name_w, team_w = 2.75, 1.65
    x0, width = MARGIN + name_w + team_w, BODY_W - name_w - team_w
    days = (end - start).days + 1

    def at(day):
        return x0 + width * (date.fromisoformat(day) - start).days / days

    top, rows = body_top + 0.55, spec["rows"]
    row_h = min(0.5, (BODY_BOTTOM - 0.95 - top) / len(rows))
    bottom = top + row_h * len(rows)
    label(slide, MARGIN, top - 0.33, name_w, "作業")
    label(slide, MARGIN + name_w, top - 0.33, team_w, "担当")
    week = start + timedelta(days=(7 - start.weekday()) % 7)
    count = 0
    while week <= end:
        x = at(week.isoformat())
        segment(slide, x, top - 0.02, x, bottom, RULE, 0.75)
        if count % 2 == 0:
            box(slide, x + 0.03, top - 0.33, 0.8, 0.28, f"{week.month}/{week.day}", 12, color=INK3)
        week, count = week + timedelta(days=7), count + 1
    marks = [at(m["date"]) for m in spec.get("milestones", [])]
    for i, row in enumerate(rows):
        y = top + row_h * i
        segment(slide, MARGIN, y, PAGE_W - MARGIN, y, INK if i == 0 else RULE, 1.5 if i == 0 else 0.75)
        box(slide, MARGIN, y, name_w - 0.1, row_h, row["name"], 14, bold=True, anchor=MSO_ANCHOR.MIDDLE, where=where)
        box(slide, MARGIN + name_w, y, team_w - 0.1, row_h, row["team"], 13, color=INK2, anchor=MSO_ANCHOR.MIDDLE,
            where=where)
        a = at(row["start"])
        b = at((date.fromisoformat(row["end"]) + timedelta(days=1)).isoformat())
        hot = row.get("critical")
        box(slide, a, y + row_h * 0.2, b - a, row_h * 0.6, fill=SUB_SOFT if hot else SUNK, line=SUB if hot else INK3)
        tail = "〜" + "/".join(str(int(v)) for v in row["end"].split("-")[1:])
        if hot:
            tail += "　" + hot
        tail_w = em(tail) * 12 / 72 + 0.1
        # 注記は棒の右に置く。右が節目の線か紙の端に当たり、左が空いていれば左に置く
        right_end, left_end = b + 0.08 + tail_w, a - 0.08 - tail_w
        right_ok = right_end <= PAGE_W - MARGIN and not any(b < x < right_end for x in marks)
        left_ok = left_end >= x0 and not any(left_end < x < a for x in marks)
        if not right_ok and not left_ok:
            warn(where, f"「{row['name']}」の注記が、線か欄に重なる見込み。短くするか、近くの節目を減らすか、start・end を広げる: {tail}")
        on_left = left_ok and not right_ok
        box(slide, left_end if on_left else b + 0.08, y, tail_w, row_h, tail, 12, color=SUB_INK if hot else INK2,
            anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.RIGHT if on_left else PP_ALIGN.LEFT)
    for mark in spec.get("milestones", []):
        x = at(mark["date"])
        segment(slide, x, top, x, bottom + 0.1, MAIN, 1.75)
        box(slide, x - 0.09, bottom + 0.1, 0.18, 0.18, fill=MAIN, shape=MSO_SHAPE.DIAMOND)
        text = f"{int(mark['date'][5:7])}/{int(mark['date'][8:])} {mark['label']}"
        text_w = em(text) * 14 / 72 + 0.15
        left = min(max(x - text_w / 2, MARGIN), PAGE_W - MARGIN - text_w)
        box(slide, left, bottom + 0.3, text_w, 0.3, text, 14, bold=True, color=MAIN, align=PP_ALIGN.CENTER)
    if spec.get("note"):
        box(slide, MARGIN, BODY_BOTTOM - 0.3, BODY_W, 0.32, spec["note"], 14, color=INK2, where=where)


def two_tables(slide, spec, meta, body_top, where):
    gap, share = 0.55, spec.get("share", 0.55)
    left_w = (BODY_W - gap) * share
    x = MARGIN
    for part, w in ((spec["left"], left_w), (spec["right"], BODY_W - gap - left_w)):
        label(slide, x, body_top, w, part["label"], MAIN if part.get("hl") else INK2, 14)
        table(slide, x, body_top + 0.35, w, part["columns"], part["rows"], part.get("widths"), 14, where=where)
        x += w + gap


# ---- 図の部品 ----------------------------------------------------------------
def connect(slide, a, b, side_a, side_b, *, color=INK3, dash=False, arrow=True):
    """図形どうしを、図形を動かしても付いてくる直線で結ぶ。side: 0 上 / 1 左 / 2 下 / 3 右。"""
    line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, 0, 0, 0, 0)
    line.begin_connect(a, side_a)
    line.end_connect(b, side_b)
    ends = line._element.nvCxnSpPr.cNvCxnSpPr
    for end, item, side in ((ends.stCxn, a, side_a), (ends.endCxn, b, side_b)):
        end.set("idx", str(SITES.get(item.auto_shape_type, (0, 1, 2, 3))[side]))
    finish_line(line, color, 1.25, arrow, dash)


def anchor_point(item, side):
    x, y, w, h = (v / 914400 for v in (item.left, item.top, item.width, item.height))
    return [(x + w / 2, y), (x, y + h / 2), (x + w / 2, y + h), (x + w, y + h / 2)][side]


SIDES = {"t": 0, "l": 1, "b": 2, "r": 3}
SITES = {MSO_SHAPE.OVAL: (0, 2, 4, 6), MSO_SHAPE.CAN: (1, 2, 3, 4)}  # 上・左・下・右の、つなぐ位置の番号。ほかの図形は 0〜3
NODE = {
    "box": MSO_SHAPE.RECTANGLE, "round": MSO_SHAPE.ROUNDED_RECTANGLE, "decision": MSO_SHAPE.DIAMOND,
    "db": MSO_SHAPE.CAN, "start": MSO_SHAPE.OVAL, "end": MSO_SHAPE.OVAL, "class": MSO_SHAPE.RECTANGLE,
}


def graph(slide, spec, meta, body_top, where):
    """格子の上に置いた図形と矢印の図。アクティビティ図・状態遷移図・クラス図・構成図に使う。"""
    note_h = 0.45 if spec.get("note") else 0
    lanes = spec.get("lanes")
    x0 = MARGIN + (1.5 if lanes else 0)
    y0, area_h = body_top, BODY_BOTTOM - body_top - note_h
    cols, rows = spec["grid"]
    cw, ch = (PAGE_W - MARGIN - x0) / cols, area_h / rows
    for i, lane in enumerate(lanes or []):
        y = y0 + ch * i
        segment(slide, MARGIN, y, PAGE_W - MARGIN, y, RULE, 1)
        box(slide, MARGIN, y, 1.4, ch, lane, 14, bold=True, anchor=MSO_ANCHOR.MIDDLE, where=where)
    if lanes:
        segment(slide, MARGIN, y0 + area_h, PAGE_W - MARGIN, y0 + area_h, RULE, 1)
    for group in spec.get("groups", []):
        c, r, w, h = group["at"]
        box(slide, x0 + cw * c + 0.06, y0 + ch * r + 0.06, cw * w - 0.12, ch * h - 0.12, line=INK3, dash=True)
        box(slide, x0 + cw * c + 0.18, y0 + ch * r + 0.1, cw * w - 0.4, 0.3, group["label"], 13, color=INK3, bold=True)
    placed = {}
    for node in spec["nodes"]:
        kind, (c, r) = node.get("shape", "box"), node["at"]
        w, h = node.get("w", 0.78) * cw, node.get("h", 0.56) * ch
        if kind in ("start", "end"):
            w = h = 0.3
        cx, cy = x0 + cw * (c + 0.5), y0 + ch * (r + 0.5)
        x, y = cx - w / 2, cy - h / 2
        tone = node.get("tone")
        fill, line = {"hl": (MAIN_SOFT, MAIN), "sub": (SUB_SOFT, SUB)}.get(tone, (PAPER, INK3))
        if kind in ("start", "end"):
            fill, line = (INK, None) if kind == "start" else (PAPER, INK)
        if kind == "class":
            head = 0.38
            item = box(slide, x, y, w, h, fill=fill, line=line)
            box(slide, x, y, w, head, node["text"], 14, bold=True, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER,
                where=where)
            segment(slide, x, y + head, x + w, y + head, line, 1)
            box(slide, x, y + head + 0.04, w, h - head - 0.04, "\n".join(node["items"]), 13, inset=0.12, where=where)
        else:
            inset = 0.0 if kind in ("decision", "start", "end") else 0.08
            if kind == "decision":
                check_diamond(node["text"], w, h, node.get("size", 13), where)
            item = box(slide, x, y, w, h, node.get("text", ""), node.get("size", 13), shape=NODE[kind], fill=fill,
                       line=line, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER, inset=inset, where=where)
        if kind == "end":  # 終わりの印は二重丸
            box(slide, x + 0.07, y + 0.07, w - 0.14, h - 0.14, shape=MSO_SHAPE.OVAL, fill=INK)
        placed[node["id"]] = item
    for edge in spec["edges"]:
        a, b = placed[edge["from"]], placed[edge["to"]]
        sa, sb = (SIDES[s] for s in edge.get("sides", "rl"))
        color, dash, arrow = SUB if edge.get("tone") == "sub" else INK3, edge.get("dash", False), edge.get("arrow", True)
        corners = [(x0 + cw * (c + 0.5), y0 + ch * (r + 0.5)) for c, r in edge.get("via", [])]
        points = [anchor_point(a, sa), *corners, anchor_point(b, sb)]
        legs = list(zip(points, points[1:]))
        if corners:  # 角のある矢印は、直線をつないで描く
            for i, (p, q) in enumerate(legs):
                segment(slide, *p, *q, color, 1.25, arrow and i == len(legs) - 1, dash)
        else:
            connect(slide, a, b, sa, sb, color=color, dash=dash, arrow=arrow)
        if edge.get("text"):
            edge_label(slide, max(legs, key=lambda leg: math.dist(*leg)), edge["text"], where)
    figure_note(slide, spec, where)


def check_diamond(text, w, h, size, where):
    """ひし形は角が狭い。文字を囲む四角は、幅と高さの割合の和が 1 以下なら収まる。"""
    longest = min(max(em(line) for line in text.split("\n")) * size / 72, w / 2)
    if longest / w + text_height(text, w / 2, size) / h > 1:
        warn(where, f"ひし形から文字がはみ出す見込み。短くするか、w・h を広げる: {text}")


def edge_label(slide, leg, text, where):
    """矢印のいちばん長い辺の、横線なら上、縦線なら右に言葉を添える。"""
    (ax, ay), (bx, by) = leg
    lines = text.split("\n")
    w, h = max(em(t) for t in lines) * 12 / 72 + 0.12, len(lines) * 12 * LINE / 72 + 0.02
    mx, my = (ax + bx) / 2, (ay + by) / 2
    if abs(ay - by) < 0.05:
        if w > abs(ax - bx):
            warn(where, f"矢印の言葉が、矢印より長い: {text}")
        box(slide, mx - w / 2, my - h - 0.05, w, h, text, 12, color=INK2, align=PP_ALIGN.CENTER, fill=PAPER)
    else:
        box(slide, mx + 0.08, my - h / 2, w, h, text, 12, color=INK2)


def sequence(slide, spec, meta, body_top, where):
    note_h = 0.45 if spec.get("note") else 0
    names, top = spec["participants"], body_top
    gap = BODY_W / len(names)
    center = {n["id"]: MARGIN + gap * (i + 0.5) for i, n in enumerate(names)}
    bottom = BODY_BOTTOM - note_h
    for n in names:
        x = center[n["id"]]
        segment(slide, x, top + 0.48, x, bottom, INK3, 1, dash=True)
        hot = n.get("tone") == "hl"
        box(slide, x - 1.05, top, 2.1, 0.48, n["text"], 14, bold=True, fill=MAIN_SOFT if hot else PAPER,
            line=MAIN if hot else INK3, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER, where=where)
    step = (bottom - top - 0.6) / len(spec["messages"])
    for i, m in enumerate(spec["messages"]):
        y = top + 0.62 + step * (i + 0.62)
        a, b = center[m["from"]], center[m["to"]]
        text = f"{i + 1}. {m['text']}"
        if m["from"] == m["to"]:
            box(slide, a + 0.12, y - 0.16, gap - 0.2, 0.3, text, 13, color=INK, where=where)
            continue
        segment(slide, a, y, b, y, INK2, 1.25, arrow=True, dash=m.get("reply", False))
        left, width = min(a, b), abs(a - b)
        text_w = min(em(text) * 13 / 72 + 0.15, width - 0.1)
        box(slide, left + (width - text_w) / 2, y - 0.31, text_w, 0.27, text, 13, fill=PAPER,
            align=PP_ALIGN.CENTER, where=where)
    figure_note(slide, spec, where)


def fishbone(slide, spec, meta, body_top, where):
    note_h = 0.45 if spec.get("note") else 0
    head_w, top, bottom = 2.5, body_top, BODY_BOTTOM - note_h
    mid, spine_end = (top + bottom) / 2, PAGE_W - MARGIN - head_w
    segment(slide, MARGIN, mid, spine_end, mid, INK, 2.25, arrow=True)
    box(slide, spine_end, mid - 0.65, head_w, 1.3, spec["effect"], 16, bold=True, fill=SUB_SOFT, line=SUB, inset=0.15,
        anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER, where=where)
    bones = spec["bones"]
    pairs = math.ceil(len(bones) / 2)
    pitch = (spine_end - MARGIN - 0.2) / pairs
    for i, bone in enumerate(bones):
        upper = i % 2 == 0
        joint = MARGIN + pitch * (i // 2 + 1) - 0.05
        tip_x, tip_y = joint - 1.0, top + 0.42 if upper else bottom - 0.42
        segment(slide, tip_x, tip_y, joint, mid, INK3, 1.5)
        hot = bone.get("tone") == "sub"
        box(slide, tip_x - 1.15, tip_y - 0.42 if upper else tip_y, 2.3, 0.4, bone["name"], 14, bold=True,
            fill=SUB_SOFT if hot else SUNK, color=SUB_INK if hot else INK, anchor=MSO_ANCHOR.MIDDLE,
            align=PP_ALIGN.CENTER, where=where)
        for k, cause in enumerate(bone["causes"]):
            ratio = (k + 1) / (len(bone["causes"]) + 1)
            y = tip_y + (mid - tip_y) * ratio
            x = tip_x + (joint - tip_x) * ratio
            length = pitch - 0.8
            segment(slide, x - length, y, x, y, RULE, 1)
            box(slide, x - length, y - 0.31, length - 0.05, 0.3, cause, 13, where=where)
    figure_note(slide, spec, where)


def chart(slide, spec, meta, body_top, where):
    """グラフを図形で描く。pptx のグラフは、Google スライドに変換すると画像になり、日本語が出ない。"""
    if not spec["data"]:
        raise SystemExit(f"{where}: book の「{CHART[spec['chart']][0]}」が無い")
    base = BODY_BOTTOM - (0.45 if spec.get("note") else 0) - 0.7
    CHART[spec["chart"]][1](slide, spec["data"], body_top + 0.35, base)
    segment(slide, MARGIN, base, PAGE_W - MARGIN, base, INK, 1.25)
    figure_note(slide, spec, where)


def polyline(slide, points, labels, color, ink):
    for p, q in zip(points, points[1:]):
        segment(slide, *p, *q, color, 2.25)
    for (x, y), text in zip(points, labels):
        box(slide, x - 0.06, y - 0.06, 0.12, 0.12, shape=MSO_SHAPE.OVAL, fill=color)
        box(slide, x - 0.5, y - 0.36, 1.0, 0.28, text, 14, color=ink, bold=True, align=PP_ALIGN.CENTER)


def pareto(slide, data, top, base):
    """棒の目盛りは 0〜合計。累積の線の 100% と同じ高さになり、1 本目の棒の上端から線が始まる。"""
    rows, total = data["rows"], sum(v for _, v in data["rows"])
    step, points, labels, done = BODY_W / len(rows), [], [], 0
    for i, (name, value) in enumerate(rows):
        x, h = MARGIN + step * i, (base - top) * value / total
        box(slide, x + step * 0.17, base - h, step * 0.66, h, fill=MAIN if i < data.get("highlight", 0) else BAR)
        box(slide, x, base + 0.08, step, 0.6, f"**{name}**\n{value} {data['unit']}", 14, align=PP_ALIGN.CENTER)
        done += value
        points.append((x + step / 2, base - (base - top) * done / total))
        labels.append(f"{done / total:.0%}")
    polyline(slide, points, labels, SUB, SUB_INK)


def trend(slide, data, top, base):
    rows, peak = data["rows"], max(v for _, v in data["rows"])
    step, points = BODY_W / len(rows), []
    for i, (name, value) in enumerate(rows):
        x = MARGIN + step * i
        box(slide, x, base + 0.08, step, 0.3, name, 14, color=INK2, align=PP_ALIGN.CENTER)
        points.append((x + step / 2, base - (base - top) * value / peak))
    polyline(slide, points, [str(v) for _, v in rows], MAIN, INK)
    label(slide, MARGIN, base + 0.4, BODY_W, f"単位: {data['unit']}")


CHART = {"パレート図": ("pareto", pareto), "折れ線グラフ": ("trend", trend)}


def figure_note(slide, spec, where):
    if spec.get("note"):
        box(slide, MARGIN, BODY_BOTTOM - 0.32, BODY_W, 0.34, spec["note"], 14, color=INK2, where=where)


RENDER = {
    "cover": cover, "summary": summary, "columns": columns, "table": grid_table, "scope": scope,
    "before_after": before_after, "context": context, "timeline": timeline, "two_tables": two_tables,
    "graph": graph, "sequence": sequence, "fishbone": fishbone, "chart": chart,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plan")
    parser.add_argument("out")
    parser.add_argument("--only", help="作る枚の番号（1 始まり、カンマ区切り）。見た目の確認用")
    args = parser.parse_args()
    with open(args.plan, encoding="utf-8") as f:
        plan = json.load(f)
    only = {int(v) for v in args.only.split(",")} if args.only else None
    deck = Deck(plan)
    for number, spec in enumerate(plan["slides"], 1):
        if spec["kind"] not in RENDER:
            raise SystemExit(f"{number} 枚目: 知らない kind「{spec['kind']}」。使えるのは {', '.join(RENDER)}")
        if only is None or number in only:
            deck.add(spec, number)
    deck.prs.core_properties.title = plan["meta"]["short"]
    deck.prs.core_properties.author = deck.prs.core_properties.last_modified_by = ""  # 既定では、ライブラリの作者名が入る
    deck.prs.core_properties.created = deck.prs.core_properties.modified = datetime.now(UTC).replace(tzinfo=None)
    deck.prs.save(args.out)
    print(f"{args.out}: {len(deck.prs.slides)} 枚")
    for line in warnings:
        print(line, file=sys.stderr)


if __name__ == "__main__":
    main()
