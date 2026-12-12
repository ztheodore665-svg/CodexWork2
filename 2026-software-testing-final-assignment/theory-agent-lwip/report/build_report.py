#!/usr/bin/env python3
"""Render the report Markdown to a linked, print-ready PDF (Chinese, A4)."""
from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "工作报告.md"
OUTPUT = HERE / "工作报告_草稿.pdf"
LINKS = {
    "1": "https://llvm.org/docs/LibFuzzer.html",
    "2": "https://doi.org/10.1145/3597503.3639121",
    "3": "https://arxiv.org/abs/2405.15793",
    "4": "https://security-tracker.debian.org/tracker/CVE-2026-112062",
    "5": "https://access.redhat.com/security/cve/cve-2026-8836",
    "6": "https://github.com/lwip-tcpip/lwip/releases/tag/STABLE-2_2_1_RELEASE",
    "7": "https://conferences.ieeeauthorcenter.ieee.org/write-your-paper/authoring-tools-and-templates/",
}
PENDING_MARKERS = ("待真实运行", "待运行", "尚未完成", "待补入", "待完成", "必须由")
INLINE_TOKEN = re.compile(
    r"(\*\*.*?\*\*|`[^`]+`|\[[^\]]+\]\(https?://[^)]+\)|\[(\d+)\]|(?<!\*)\*[^*]+\*(?!\*))"
)


def register_fonts() -> tuple[str, str]:
    # The Windows SimSun TTC can be subset into a PDF with a broken CJK cmap by
    # ReportLab, which produces tofu glyphs in Poppler. Use the standard Adobe
    # GB1 CID font; Windows PDF viewers resolve STSong-Light to a compatible
    # Songti font, and the glyphs render correctly without copying system fonts.
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return "STSong-Light", "STSong-Light"


def build_workflow_image(path: Path) -> None:
    width, height = 1600, 850
    image = Image.new("RGB", (width, height), "#F7F9FC")
    draw = ImageDraw.Draw(image)
    font_path = r"C:\Windows\Fonts\msyh.ttc"
    title = ImageFont.truetype(font_path, 40)
    body = ImageFont.truetype(font_path, 29)
    small = ImageFont.truetype(font_path, 25)
    draw.text((60, 36), "覆盖反馈型 lwIP 测试 Agent", fill="#18324E", font=title)

    boxes = {
        "context": (70, 160, 390, 360, "任务与上下文\nREADME、driver、源码清单\n36 个确定性协议种子", "#EAF2F8", "#2B70A8"),
        "planner": (450, 160, 770, 360, "LLM 规划器\n读取覆盖增量和历史决策\n选择下一语料类别", "#EAF2F8", "#2B70A8"),
        "gate": (830, 160, 1150, 360, "JSON 白名单校验\n限定 5 个语料类别\n拒绝命令和路径输出", "#F2EBFA", "#7550A3"),
        "runner": (1210, 160, 1530, 360, "确定性执行器\nClang 18、ASan、LibFuzzer\n每轮预算固定", "#E8F4EC", "#3C8C5A"),
        "observe": (910, 520, 1350, 720, "采集与反馈\ncov / ft、源码行覆盖\n崩溃、耗时、RSS", "#FFF4DE", "#C98819"),
        "stop": (300, 520, 740, 720, "预算耗尽或 Sanitizer 错误\n保存 profile、输入、日志和模型轨迹\n输出可复核实验摘要", "#F2EBFA", "#7550A3"),
    }
    for _, (x1, y1, x2, y2, label, fill, stroke) in boxes.items():
        draw.rounded_rectangle((x1, y1, x2, y2), radius=28, fill=fill, outline=stroke, width=4)
        lines = label.split("\n")
        heights = [body if i == 0 else small for i in range(len(lines))]
        total = sum(f.size + 12 for f in heights)
        y = y1 + (y2 - y1 - total) / 2
        for i, text in enumerate(lines):
            f = heights[i]
            bbox = draw.textbbox((0, 0), text, font=f)
            draw.text((x1 + ((x2 - x1) - (bbox[2] - bbox[0])) / 2, y), text, fill="#193652", font=f)
            y += f.size + 12

    def arrow(start: tuple[int, int], end: tuple[int, int], color: str = "#53687B", width_px: int = 7) -> None:
        draw.line((start, end), fill=color, width=width_px)
        x1, y1 = start
        x2, y2 = end
        if abs(x2 - x1) >= abs(y2 - y1):
            sign = 1 if x2 > x1 else -1
            points = [(x2, y2), (x2 - 20 * sign, y2 - 13), (x2 - 20 * sign, y2 + 13)]
        else:
            sign = 1 if y2 > y1 else -1
            points = [(x2, y2), (x2 - 13, y2 - 20 * sign), (x2 + 13, y2 - 20 * sign)]
        draw.polygon(points, fill=color)

    arrow((390, 260), (450, 260))
    arrow((770, 260), (830, 260))
    arrow((1150, 260), (1210, 260))
    arrow((1370, 360), (1370, 440))
    arrow((1370, 440), (1120, 440))
    arrow((1120, 440), (1120, 520))
    arrow((910, 620), (740, 620))
    # Explicit feedback loop from the observer back to the next LLM decision.
    draw.line((910, 660, 810, 660, 810, 445, 610, 445, 610, 360), fill="#7550A3", width=6)
    draw.polygon([(610, 360), (597, 382), (623, 382)], fill="#7550A3")
    draw.text((625, 414), "覆盖反馈进入下一轮规划", fill="#7550A3", font=small)
    arrow((740, 680), (870, 680), color="#53687B")
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", optimize=True)


def escape_markup(text: str) -> str:
    def plain(value: str) -> str:
        escaped = html.escape(value, quote=False)
        return re.sub(
            r"[A-Za-z0-9][A-Za-z0-9_./:+%-]*",
            lambda match: f'<font name="Helvetica">{match.group(0)}</font>',
            escaped,
        )

    pieces: list[str] = []
    cursor = 0
    for match in INLINE_TOKEN.finditer(text):
        pieces.append(plain(text[cursor:match.start()]))
        token = match.group(0)
        if token.startswith("**"):
            pieces.append(f"<b>{plain(token[2:-2])}</b>")
        elif token.startswith("`"):
            pieces.append(f'<font name="Courier">{html.escape(token[1:-1], quote=False)}</font>')
        elif token.startswith("[") and "](" in token:
            label, url = re.match(r"\[([^\]]+)\]\((https?://[^)]+)\)", token).groups()
            pieces.append(f'<link href="{html.escape(url, quote=True)}" color="#0563C1">{plain(label)}</link>')
        elif match.group(2):
            citation = match.group(2)
            if citation in LINKS:
                label = plain(token)
                pieces.append(f'<link href="{LINKS[citation]}" color="#0563C1">{label}</link>')
            else:
                pieces.append(plain(token))
        else:
            pieces.append(f"<i>{plain(token[1:-1])}</i>")
        cursor = match.end()
    pieces.append(plain(text[cursor:]))
    return "".join(pieces)


def md_table_rows(lines: list[str]) -> list[list[str]]:
    parsed = []
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in cells):
            continue
        parsed.append(cells)
    return parsed


def parse_flow(markdown: str, regular: str, bold: str) -> list[object]:
    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "BodyCJK", parent=styles["BodyText"], fontName=regular, fontSize=12,
        leading=15, alignment=TA_LEFT, textColor=colors.HexColor("#1F2933"),
        spaceBefore=0, spaceAfter=6, allowWidows=0, allowOrphans=0,
    )
    h1 = ParagraphStyle("H1CJK", parent=body, fontName=bold, fontSize=16, leading=22, spaceBefore=12, spaceAfter=7, keepWithNext=True, textColor=colors.HexColor("#173C5A"))
    h2 = ParagraphStyle("H2CJK", parent=body, fontName=bold, fontSize=13, leading=18, spaceBefore=9, spaceAfter=5, keepWithNext=True, textColor=colors.HexColor("#244F73"))
    h2_table = ParagraphStyle("H2TableCJK", parent=h2, keepWithNext=False)
    note = ParagraphStyle("NoteCJK", parent=body, fontSize=10.5, leading=14, backColor=colors.HexColor("#FFF4DE"), borderColor=colors.HexColor("#D5A74F"), borderWidth=0.6, borderPadding=7, spaceBefore=4, spaceAfter=8)
    caption = ParagraphStyle("CaptionCJK", parent=body, fontSize=10.5, leading=13, alignment=TA_CENTER, textColor=colors.HexColor("#586777"), spaceAfter=8)
    table_style = ParagraphStyle("TableCJK", parent=body, fontSize=10.5, leading=13.5, alignment=TA_LEFT, spaceAfter=0)
    story: list[object] = []
    lines = markdown.splitlines()
    started = False
    references = False
    i = 0
    while i < len(lines):
        raw = lines[i].strip()
        if not raw or raw.startswith("<!--"):
            i += 1
            continue
        if raw.startswith("# ") and not started:
            i += 1
            continue
        if raw.startswith("## 摘要"):
            started = True
        if not started:
            i += 1
            continue
        if raw.startswith("## 参考文献"):
            story.append(PageBreak())
            story.append(Paragraph("参考文献", h1))
            references = True
            i += 1
            continue
        if raw.startswith("## "):
            story.append(Paragraph(escape_markup(raw[3:]), h1))
            i += 1
            continue
        if raw.startswith("### "):
            next_content = next((line.strip() for line in lines[i + 1:] if line.strip()), "")
            heading_style = h2_table if next_content.startswith("|") else h2
            story.append(Paragraph(escape_markup(raw[4:]), heading_style))
            i += 1
            continue
        if raw.startswith("![") and raw.endswith(")"):
            image_path = HERE / "workflow.png"
            if image_path.is_file():
                story.append(Spacer(1, 3))
                story.append(RLImage(str(image_path), width=16.3 * cm, height=8.67 * cm))
            i += 1
            continue
        if raw.startswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            rows = md_table_rows(table_lines)
            if rows:
                cell_rows = [[Paragraph(escape_markup(cell), table_style) for cell in row] for row in rows]
                ncols = max(len(row) for row in rows)
                page_width = A4[0] - 4.2 * cm
                if ncols == 2:
                    widths = [page_width * 0.32, page_width * 0.68]
                elif ncols == 3:
                    widths = [page_width * 0.28, page_width * 0.36, page_width * 0.36]
                elif ncols == 4:
                    widths = [page_width * 0.2, page_width * 0.27, page_width * 0.27, page_width * 0.26]
                else:
                    widths = [page_width / ncols] * ncols
                table = Table(cell_rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
                table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DCE8F1")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#183B58")),
                    ("FONTNAME", (0, 0), (-1, -1), regular),
                    ("FONTNAME", (0, 0), (-1, 0), bold),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#AAB8C4")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]))
                story.extend([table, Spacer(1, 8)])
            continue
        if raw.startswith("> "):
            story.append(Paragraph(escape_markup(raw[2:]), note))
            i += 1
            continue
        if raw.startswith("- "):
            story.append(Paragraph("• " + escape_markup(raw[2:]), body))
            i += 1
            continue
        if raw.startswith("**图 "):
            story.append(Paragraph(escape_markup(raw.replace("**", "")), caption))
            i += 1
            continue
        if references and re.match(r"^\d+\.\s", raw):
            story.append(Paragraph(escape_markup(raw), body))
            i += 1
            continue
        # Join soft-wrapped Markdown lines into a single paragraph.
        parts = [raw]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if not nxt or nxt.startswith(("#", "|", "> ", "![")):
                break
            parts.append(nxt)
            i += 1
        story.append(Paragraph(escape_markup(" ".join(parts)), body))
    return story


def page_callback(font_name: str):
    def draw_page(canvas, doc) -> None:
        canvas.saveState()
        if doc.page > 1:
            canvas.setFont(font_name, 8.5)
            canvas.setFillColor(colors.HexColor("#728090"))
            canvas.drawString(2.1 * cm, A4[1] - 1.25 * cm, "《软件测试》理论课期末论文")
            canvas.drawRightString(A4[0] - 2.1 * cm, 1.15 * cm, f"第 {doc.page - 1} 页")
            canvas.setStrokeColor(colors.HexColor("#D5DDE4"))
            canvas.line(2.1 * cm, A4[1] - 1.42 * cm, A4[0] - 2.1 * cm, A4[1] - 1.42 * cm)
        canvas.restoreState()
    return draw_page


def make_pdf(markdown_path: Path, output_path: Path, draft: bool) -> None:
    markdown = markdown_path.read_text(encoding="utf-8")
    is_incomplete = any(marker in markdown for marker in PENDING_MARKERS)
    if is_incomplete and not draft:
        raise RuntimeError("Report still contains pending experiment data; run the study and finalize it before final PDF export.")
    regular, bold = register_fonts()
    if not (regular == "SimSun"):
        print("Warning: using fallback CJK CID font; review on a system with SimSun installed.", file=sys.stderr)
    build_workflow_image(HERE / "workflow.png")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path), pagesize=A4, rightMargin=2.1 * cm, leftMargin=2.1 * cm,
        topMargin=1.85 * cm, bottomMargin=1.8 * cm,
        title="基于覆盖反馈与受限大模型规划的 lwIP 模糊测试 Agent",
        author="曾国财",
    )
    story: list[object] = []
    cover_title = ParagraphStyle("CoverTitle", fontName=bold, fontSize=22, leading=31, alignment=TA_CENTER, textColor=colors.HexColor("#173C5A"))
    cover_info = ParagraphStyle("CoverInfo", fontName=regular, fontSize=14, leading=24, alignment=TA_CENTER, textColor=colors.HexColor("#3E5265"))
    story.extend([
        Spacer(1, 4.0 * cm),
        Paragraph("《软件测试》理论课期末论文", cover_info),
        Spacer(1, 1.0 * cm),
        Paragraph("基于覆盖反馈与受限大模型规划的<br/><font name='Helvetica'>lwIP</font> 模糊测试 <font name='Helvetica'>Agent</font>", cover_title),
        Spacer(1, 1.4 * cm),
        Paragraph("选题一：搭建测试 Agent，撰写工作报告", cover_info),
        Spacer(1, 3.2 * cm),
        Paragraph("学生：曾国财", cover_info),
        Paragraph("学号：24336008", cover_info),
        Paragraph("被测项目：fuzz-third_party_lwip（lwIP 2.2.1）", cover_info),
        Spacer(1, 2.2 * cm),
        Paragraph("2026 年 12 月", cover_info),
        PageBreak(),
    ])
    story.extend(parse_flow(markdown, regular, bold))
    draw_page = page_callback(regular)
    doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    print(output_path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--draft", action="store_true", help="Allow explicit pending-data markers and label the output as a draft")
    args = parser.parse_args()
    output = args.output or (HERE / ("工作报告_草稿.pdf" if args.draft else "工作报告.pdf"))
    try:
        make_pdf(args.input.resolve(), output.resolve(), args.draft)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
