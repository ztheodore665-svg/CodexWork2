#!/usr/bin/env python3
"""Build an editable Chinese Word report from 工作报告.md."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Cm, Inches, Pt, RGBColor

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "工作报告.md"
DRAFT_OUTPUT = HERE / "工作报告_草稿.docx"
FINAL_OUTPUT = HERE / "工作报告.docx"
FONT = "宋体"
FONT_ASCII = "Times New Roman"
CODE_FONT = "Consolas"
PENDING_MARKERS = ("待真实运行", "待完成真实 LLM", "待补入", "必须由", "待完成", "待运行", "尚未完成")
CITATIONS = {
    "1": "https://llvm.org/docs/LibFuzzer.html",
    "2": "https://doi.org/10.1145/3597503.3639121",
    "3": "https://arxiv.org/abs/2405.15793",
    "4": "https://security-tracker.debian.org/tracker/CVE-2026-112062",
    "5": "https://access.redhat.com/security/cve/cve-2026-8836",
    "6": "https://github.com/lwip-tcpip/lwip/releases/tag/STABLE_2_2_1_RELEASE",
    "7": "https://conferences.ieeeauthorcenter.ieee.org/write-your-paper/authoring-tools-and-templates/",
}
INLINE_TOKEN = re.compile(r"(\*\*.*?\*\*|`[^`]+`|\[[^\]]+\]\(https?://[^)]+\)|\[(\d+)\])")


def set_run_font(run, name: str = FONT, size: float | None = None, bold: bool | None = None) -> None:
    run.font.name = name
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), FONT_ASCII if name != CODE_FONT else CODE_FONT)
    rfonts.set(qn("w:hAnsi"), FONT_ASCII if name != CODE_FONT else CODE_FONT)
    rfonts.set(qn("w:eastAsia"), FONT if name != CODE_FONT else FONT)


def set_style_font(style, size: float, bold: bool = False) -> None:
    style.font.name = FONT_ASCII
    style.font.size = Pt(size)
    style.font.bold = bold
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), FONT_ASCII)
    rfonts.set(qn("w:hAnsi"), FONT_ASCII)
    rfonts.set(qn("w:eastAsia"), FONT)


def add_hyperlink(paragraph, text: str, url: str, *, code: bool = False) -> None:
    rel_id = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), rel_id)
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "0563C1")
    rpr.append(color)
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    rpr.append(underline)
    fonts = OxmlElement("w:rFonts")
    fonts.set(qn("w:ascii"), CODE_FONT if code else FONT_ASCII)
    fonts.set(qn("w:hAnsi"), CODE_FONT if code else FONT_ASCII)
    fonts.set(qn("w:eastAsia"), FONT)
    rpr.append(fonts)
    size = OxmlElement("w:sz")
    size.set(qn("w:val"), "21" if code else "24")
    rpr.append(size)
    run.append(rpr)
    text_node = OxmlElement("w:t")
    text_node.text = text
    run.append(text_node)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def add_inline(paragraph, text: str) -> None:
    cursor = 0
    for match in INLINE_TOKEN.finditer(text):
        if match.start() > cursor:
            run = paragraph.add_run(text[cursor:match.start()])
            set_run_font(run)
        token = match.group(0)
        if token.startswith("**"):
            run = paragraph.add_run(token[2:-2])
            set_run_font(run, bold=True)
        elif token.startswith("`"):
            run = paragraph.add_run(token[1:-1])
            set_run_font(run, CODE_FONT, 10.5)
        elif token.startswith("[") and "](" in token:
            label, url = re.match(r"\[([^\]]+)\]\((https?://[^)]+)\)", token).groups()
            add_hyperlink(paragraph, label, url)
        else:
            citation = match.group(2)
            if citation not in CITATIONS:
                run = paragraph.add_run(token)
                set_run_font(run)
            else:
                add_hyperlink(paragraph, token, CITATIONS[citation])
        cursor = match.end()
    if cursor < len(text):
        run = paragraph.add_run(text[cursor:])
        set_run_font(run)


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_table_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.find(qn("w:tblBorders"))
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node = borders.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), "4")
        node.set(qn("w:color"), "D9E0E6")


def parse_table(lines: list[str]) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in lines:
        row = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if row and all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in row):
            continue
        rows.append(row)
    return rows


def add_table(doc: Document, lines: list[str]) -> None:
    rows = parse_table(lines)
    if not rows:
        return
    cols = max(len(row) for row in rows)
    table = doc.add_table(rows=len(rows), cols=cols)
    table.autofit = False
    table.alignment = WD_ALIGN_PARAGRAPH.CENTER
    usable = 17.0
    if cols == 2:
        widths = [Cm(5.1), Cm(11.9)]
    elif cols == 3:
        widths = [Cm(5.4), Cm(5.8), Cm(5.8)]
    else:
        widths = [Cm(usable / cols)] * cols
    for row_idx, row in enumerate(rows):
        tr_pr = table.rows[row_idx]._tr.get_or_add_trPr()
        if row_idx == 0:
            repeat = OxmlElement("w:tblHeader")
            repeat.set(qn("w:val"), "true")
            tr_pr.append(repeat)
        for col_idx in range(cols):
            cell = table.cell(row_idx, col_idx)
            cell.width = widths[col_idx]
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER if row_idx == 0 else WD_CELL_VERTICAL_ALIGNMENT.TOP
            cell.text = ""
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(2)
            paragraph.paragraph_format.line_spacing = 1.1
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            value = row[col_idx] if col_idx < len(row) else ""
            add_inline(paragraph, value)
            for run in paragraph.runs:
                if run.font.size is None:
                    set_run_font(run, size=10.5, bold=(row_idx == 0))
                else:
                    run.font.size = Pt(10.5)
                    if row_idx == 0:
                        run.bold = True
            if row_idx == 0:
                set_cell_shading(cell, "DCE8F1")
            elif row_idx % 2 == 0:
                set_cell_shading(cell, "F7F9FB")
    for row in table.rows:
        for idx, width in enumerate(widths):
            row.cells[idx].width = width
    set_table_borders(table)
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(2)
    spacer.paragraph_format.space_before = Pt(0)


def add_page_number(paragraph) -> None:
    run = paragraph.add_run()
    set_run_font(run, size=9)
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for item in (begin, instr, separate, text, end):
        run._r.append(item)


def build(final: bool = False) -> Path:
    markdown = SOURCE.read_text(encoding="utf-8")
    if final:
        pending = [marker for marker in PENDING_MARKERS if marker in markdown]
        if pending:
            raise SystemExit("Cannot create final report; unresolved result markers: " + ", ".join(pending))
    title_match = re.search(r"^# (.+)$", markdown, flags=re.M)
    title = title_match.group(1).strip() if title_match else "软件测试理论课期末论文"
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)

    normal = doc.styles["Normal"]
    set_style_font(normal, 12)
    normal.paragraph_format.line_spacing = 1.25
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.widow_control = True
    for style_name, size in (("Title", 22), ("Heading 1", 16), ("Heading 2", 13)):
        style = doc.styles[style_name]
        set_style_font(style, size, bold=True)
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.space_before = Pt(12 if style_name == "Heading 1" else 9)
        style.paragraph_format.space_after = Pt(6)
    set_style_font(doc.styles["List Bullet"], 12)
    set_style_font(doc.styles["List Number"], 12)

    doc.core_properties.title = title
    doc.core_properties.subject = "选题一：搭建测试 Agent 并进行对照实验"
    doc.core_properties.author = "曾国财"
    doc.core_properties.keywords = "软件测试, 测试 Agent, lwIP, 模糊测试"

    # Cover page: the assignment excludes the cover from the 10-page body limit.
    for _ in range(4):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(14)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(20)
    run = p.add_run(title)
    set_run_font(run, size=23, bold=True)
    for line, size, bold in (
        ("《软件测试》理论课期末论文", 16, True),
        ("选题一：搭建测试 Agent，撰写工作报告", 14, False),
    ):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(14)
        run = p.add_run(line)
        set_run_font(run, size=size, bold=bold)
    for _ in range(3):
        doc.add_paragraph()
    for line in ("学生：曾国财", "学号：24336008", "被测项目：fuzz-third_party_lwip（lwIP 2.2.1）", "2026 年 12 月"):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(10)
        run = p.add_run(line)
        set_run_font(run, size=13)

    body_section = doc.add_section(WD_SECTION.NEW_PAGE)
    body_section.page_width = Cm(21.0)
    body_section.page_height = Cm(29.7)
    body_section.top_margin = Cm(2.0)
    body_section.bottom_margin = Cm(2.0)
    body_section.left_margin = Cm(2.0)
    body_section.right_margin = Cm(2.0)
    body_section.footer.is_linked_to_previous = False
    pg_num_type = OxmlElement("w:pgNumType")
    pg_num_type.set(qn("w:start"), "1")
    body_section._sectPr.append(pg_num_type)
    footer = body_section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.paragraph_format.space_before = Pt(0)
    footer.paragraph_format.space_after = Pt(0)
    label = footer.add_run("《软件测试》理论课期末论文　")
    set_run_font(label, size=9)
    add_page_number(footer)

    lines = markdown.splitlines()
    started = False
    i = 0
    while i < len(lines):
        raw = lines[i].strip()
        if not raw:
            i += 1
            continue
        if raw.startswith("# ") and not started:
            started = True
            i += 1
            continue
        if raw.startswith("## 参考文献"):
            doc.add_page_break()
            p = doc.add_paragraph(style="Heading 1")
            p.add_run("参考文献")
            i += 1
            continue
        if raw.startswith("## "):
            p = doc.add_paragraph(style="Heading 1")
            add_inline(p, raw[3:])
            i += 1
            continue
        if raw.startswith("### "):
            p = doc.add_paragraph(style="Heading 2")
            add_inline(p, raw[4:])
            i += 1
            continue
        if raw.startswith("![") and raw.endswith(")"):
            image_match = re.match(r"!\[[^\]]*\]\(([^)]+)\)", raw)
            image_path = HERE / image_match.group(1) if image_match else None
            if image_path and image_path.is_file():
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(2)
                p.add_run().add_picture(str(image_path), width=Inches(6.25))
            i += 1
            continue
        if raw.startswith("|"):
            group = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                group.append(lines[i].strip())
                i += 1
            add_table(doc, group)
            continue
        if raw.startswith("> "):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.45)
            p.paragraph_format.right_indent = Cm(0.25)
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(8)
            p.paragraph_format.line_spacing = 1.25
            pPr = p._p.get_or_add_pPr()
            pBdr = OxmlElement("w:pBdr")
            left = OxmlElement("w:left")
            left.set(qn("w:val"), "single")
            left.set(qn("w:sz"), "14")
            left.set(qn("w:space"), "7")
            left.set(qn("w:color"), "D5A74F")
            pBdr.append(left)
            pPr.append(pBdr)
            add_inline(p, raw[2:])
            i += 1
            continue
        if raw.startswith("- "):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.left_indent = Cm(0.72)
            p.paragraph_format.first_line_indent = Cm(-0.32)
            p.paragraph_format.line_spacing = 1.25
            add_inline(p, raw[2:])
            i += 1
            continue
        paragraph_text = [raw]
        i += 1
        while i < len(lines):
            next_line = lines[i].strip()
            if not next_line or next_line.startswith(("# ", "## ", "### ", "|", "> ", "- ", "![")):
                break
            paragraph_text.append(next_line)
            i += 1
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.25
        p.paragraph_format.space_after = Pt(6)
        if re.match(r"^\d+\. ", paragraph_text[0]):
            p.paragraph_format.left_indent = Cm(0.65)
            p.paragraph_format.first_line_indent = Cm(-0.65)
        add_inline(p, " ".join(paragraph_text))

    output = FINAL_OUTPUT if final else DRAFT_OUTPUT
    doc.save(output)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", action="store_true", help="refuse output while result placeholders remain")
    args = parser.parse_args()
    output = build(final=args.final)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
