from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "report_assets"
OUTPUT = ROOT / "report.pdf"
PAGE_W, PAGE_H = A4
LEFT = RIGHT = 19 * mm
TOP = 18 * mm
BOTTOM = 18 * mm
CONTENT_W = PAGE_W - LEFT - RIGHT

pdfmetrics.registerFont(TTFont("YaHei", r"C:\Windows\Fonts\msyh.ttc", subfontIndex=0))
pdfmetrics.registerFont(TTFont("YaHeiBold", r"C:\Windows\Fonts\msyhbd.ttc", subfontIndex=0))
pdfmetrics.registerFont(TTFont("Consolas", r"C:\Windows\Fonts\consola.ttf"))
pdfmetrics.registerFontFamily("YaHei", normal="YaHei", bold="YaHeiBold", italic="YaHei", boldItalic="YaHeiBold")

NAVY = colors.HexColor("#17365D")
BLUE = colors.HexColor("#245A8D")
TEAL = colors.HexColor("#168C91")
INK = colors.HexColor("#263238")
MUTED = colors.HexColor("#5F6B73")
PALE = colors.HexColor("#F2F6FA")
LINE = colors.HexColor("#D7E0E8")
GREEN = colors.HexColor("#207A52")

styles = {
    "title": ParagraphStyle(
        "Title", fontName="YaHeiBold", fontSize=24, leading=32,
        textColor=NAVY, alignment=TA_CENTER, spaceAfter=7,
    ),
    "subtitle": ParagraphStyle(
        "Subtitle", fontName="YaHei", fontSize=11, leading=17,
        textColor=MUTED, alignment=TA_CENTER, spaceAfter=14,
    ),
    "h1": ParagraphStyle(
        "H1", fontName="YaHeiBold", fontSize=16, leading=22,
        textColor=NAVY, spaceBefore=5, spaceAfter=8,
    ),
    "h2": ParagraphStyle(
        "H2", fontName="YaHeiBold", fontSize=11.5, leading=16,
        textColor=BLUE, spaceBefore=7, spaceAfter=4,
    ),
    "body": ParagraphStyle(
        "Body", fontName="YaHei", fontSize=9.2, leading=14.4,
        textColor=INK, wordWrap="CJK", spaceAfter=5,
    ),
    "small": ParagraphStyle(
        "Small", fontName="YaHei", fontSize=8.1, leading=12,
        textColor=MUTED, wordWrap="CJK", spaceAfter=3,
    ),
    "cell": ParagraphStyle(
        "Cell", fontName="YaHei", fontSize=8.1, leading=11.5,
        textColor=INK, wordWrap="CJK",
    ),
    "cell_header": ParagraphStyle(
        "CellHeader", fontName="YaHeiBold", fontSize=8.1, leading=11.5,
        textColor=colors.white, alignment=TA_LEFT, wordWrap="CJK",
    ),
    "caption": ParagraphStyle(
        "Caption", fontName="YaHei", fontSize=8, leading=11,
        textColor=MUTED, alignment=TA_CENTER, spaceBefore=4, spaceAfter=8,
    ),
    "code": ParagraphStyle(
        "Code", fontName="Consolas", fontSize=7.25, leading=9.2,
        textColor=INK, leftIndent=2, rightIndent=2,
    ),
}


def P(text, style="body"):
    return Paragraph(text, styles[style])


def code_block(text):
    pre = Preformatted(text.strip("\n"), styles["code"], maxLineLength=110)
    table = Table([[pre]], colWidths=[CONTENT_W])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PALE),
        ("BOX", (0, 0), (-1, -1), 0.55, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return table


def section_title(text, number=None):
    label = f"{number}　{text}" if number else text
    return P(label, "h1")


def screenshot(path, max_height=205 * mm):
    image = Image(str(path))
    scale = min(CONTENT_W / image.imageWidth, max_height / image.imageHeight)
    image.drawWidth = image.imageWidth * scale
    image.drawHeight = image.imageHeight * scale
    image.hAlign = "CENTER"
    return image


def page_chrome(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(LEFT, PAGE_H - 11 * mm, PAGE_W - RIGHT, PAGE_H - 11 * mm)
    canvas.setFont("YaHei", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(LEFT, PAGE_H - 8.5 * mm, "编译原理实验　·　LAB3 中间代码生成")
    canvas.line(LEFT, 12 * mm, PAGE_W - RIGHT, 12 * mm)
    canvas.drawString(LEFT, 7.5 * mm, "实验报告　|　VMware Ubuntu 24.04.4")
    canvas.drawRightString(PAGE_W - RIGHT, 7.5 * mm, f"第 {doc.page} 页")
    canvas.restoreState()


doc = SimpleDocTemplate(
    str(OUTPUT), pagesize=A4, leftMargin=LEFT, rightMargin=RIGHT,
    topMargin=TOP, bottomMargin=BOTTOM,
    title="实验三：从语法树到中间代码",
    author="编译原理实验报告",
    subject="C-- 线性中间代码生成与优化",
)

story = []

# Overview
story += [Spacer(1, 4 * mm), P("实验三：从语法树到中间代码", "title")]
story += [P("编译原理实验报告　·　C-- 线性中间代码生成与优化", "subtitle")]
meta = Table([
    [P("实验环境", "cell"), P("VMware Workstation · Ubuntu 24.04.4 LTS", "cell"),
     P("验证工具", "cell"), P("哈工大 Web IR 虚拟机", "cell")],
    [P("编译工具", "cell"), P("Flex · Bison · GCC · GNU Make", "cell"),
     P("输出目录", "cell"), P("Lab03/result/*.ir", "cell")],
], colWidths=[22 * mm, 62 * mm, 22 * mm, CONTENT_W - 106 * mm])
meta.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, -1), PALE),
    ("TEXTCOLOR", (0, 0), (0, -1), BLUE),
    ("TEXTCOLOR", (2, 0), (2, -1), BLUE),
    ("BOX", (0, 0), (-1, -1), 0.6, LINE),
    ("INNERGRID", (0, 0), (-1, -1), 0.35, LINE),
    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ("LEFTPADDING", (0, 0), (-1, -1), 7),
    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ("TOPPADDING", (0, 0), (-1, -1), 7),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
]))
story += [meta, Spacer(1, 7 * mm)]
story += [section_title("实验目标与要求", "一")]
story += [P("本实验将语法树翻译成线性三地址中间代码，并按指导书格式写入输出文件。报告需说明五个 TODO 的处理方法、给出详细编译步骤，并附至少三张 IR 虚拟机测试输出截图。", "body")]
for item in [
    "支持函数、形参、局部变量初始化、表达式、条件跳转、读写和返回等中间代码。",
    "支持结构体成员访问、结构体形参、一维数组形参及多维局部数组；聚合实参按地址传递。",
    "实现常量折叠与安全的减法、乘法恒等项优化。",
    "所有生成的 `.ir` 文件写入 `Lab03/result`。",
]:
    story.append(P(f"<font color='{TEAL.hexval()}'><b>•</b></font>　{item}", "body"))
story += [Spacer(1, 2 * mm), section_title("实现概述", "二")]
story += [P("翻译从程序外部定义开始，按源程序顺序建立函数中间代码链表。函数定义生成 FUNCTION 与 PARAM；局部聚合对象生成 DEC；表达式、语句和条件分别生成算术、赋值、跳转、READ、WRITE 与 RETURN 指令。结构体成员偏移和数组下标偏移按元素大小计算，聚合类型形参在函数体中按地址访问。", "body")]
story += [P("为使链表、操作数和符号表节点的状态确定，相关对象使用零初始化分配；结构体名称通过首字符判断空串。", "body")]

story.append(PageBreak())

# TODO 1-3
story += [section_title("五个 TODO 的实现", "三")]
story += [P("TODO1：登记具名结构体", "h2")]
story += [P("复制结构体标识符，创建类型描述并标记为结构体定义；类型描述共享结构体字段链表，再将该类型加入符号表。", "body")]
story += [code_block("""
strcpy(res->name, type->structure->name);
res->type = (Type)calloc(1, sizeof(Type_));
res->type->kind = ENUM_STRUCT_DEF;
res->type->structure = type->structure;
""")]
story += [P("TODO2：生成形参声明", "h2")]
story += [P("遍历形参链表，按声明顺序生成 PARAM 指令并接入当前函数代码链表，保证实参与形参位置一一对应。", "body")]
story += [code_block("""
InterCode param = (InterCode)calloc(1, sizeof(InterCode_));
param->kind = PARAM_IR;
param->ops[0] = getVar(head->name);
insertInterCode(param, code1);
""")]
story += [P("TODO3：生成局部变量初始化赋值", "h2")]
story += [P("先将初始化表达式翻译到临时操作数，再生成赋值指令，把临时值存入声明的变量。", "body")]
story += [code_block("""
InterCode code2 = (InterCode)calloc(1, sizeof(InterCode_));
code2->kind = ASSIGN_IR;
code2->ops[0] = getVar(res->name);
code2->ops[1] = tmp1;
insertInterCode(code2, code);
""")]

story.append(PageBreak())

# TODO 4-5
story += [section_title("五个 TODO 的实现（续）", "三")]
story += [P("TODO4：减法优化", "h2")]
story += [P("两个操作数均为常量时直接折叠。只有右操作数为零时才能消去减法；`0 - x` 不能改写为 `x`。为保留地址与解引用语义，地址或解引用操作数不进行恒等项替换。", "body")]
story += [code_block("""
if (src1->kind == CONSTANT_OP && src2->kind == CONSTANT_OP) {
    operandCpy(dest, getValue(src1->value - src2->value));
    return getNullInterCode();
} else if (src2->kind == CONSTANT_OP && src2->value == 0 &&
           src1->kind != GET_ADDR_OP && src1->kind != GET_VAL_OP) {
    operandCpy(dest, src1);
    return getNullInterCode();
} else {
    InterCode code1 = (InterCode)calloc(1, sizeof(InterCode_));
    code1->kind = SUB_IR;
    code1->ops[0] = dest;
    code1->ops[1] = src1;
    code1->ops[2] = src2;
    return code1;
}
""")]
story += [P("TODO5：乘法优化", "h2")]
story += [P("常量乘法直接折叠；任意一侧为零时结果为零；乘以一时复用另一操作数。对地址或解引用操作数保留原始乘法指令。", "body")]
story += [code_block("""
if (src1->kind == CONSTANT_OP && src2->kind == CONSTANT_OP) {
    operandCpy(dest, getValue(src1->value * src2->value));
    return getNullInterCode();
} else if ((src1->kind == CONSTANT_OP && src1->value == 0) ||
           (src2->kind == CONSTANT_OP && src2->value == 0)) {
    operandCpy(dest, getValue(0));
    return getNullInterCode();
} else if (src1->kind == CONSTANT_OP && src1->value == 1 &&
           src2->kind != GET_ADDR_OP && src2->kind != GET_VAL_OP) {
    operandCpy(dest, src2);
    return getNullInterCode();
} else if (src2->kind == CONSTANT_OP && src2->value == 1 &&
           src1->kind != GET_ADDR_OP && src1->kind != GET_VAL_OP) {
    operandCpy(dest, src1);
    return getNullInterCode();
} else {
    InterCode code1 = (InterCode)calloc(1, sizeof(InterCode_));
    code1->kind = MUL_IR;
    code1->ops[0] = dest;
    code1->ops[1] = src1;
    code1->ops[2] = src2;
    return code1;
}
""")]

story.append(PageBreak())

# Build and observed tests
story += [section_title("编译步骤与测试结果", "四")]
story += [P("在 VMware Ubuntu 24.04.4 中安装构建工具，然后进入共享目录中的代码目录：", "body")]
story += [code_block("""
sudo apt update
sudo apt install build-essential flex bison
cd /mnt/hgfs/compiler/LAB3/Lab03/Code
make
make test
""")]
story += [P("`make` 调用 Flex、Bison 和 GCC（GNU99、`-lfl`）生成 parser。`make test` 重建 parser，并将 `Test` 目录内每个 `.cmm` 转换为同名 `.ir`，写入 `result`；它不会启动 IR 虚拟机。单独生成一个文件可运行：", "body")]
story += [code_block("./parser ../Test/test1.cmm ../result/test1.ir")]
story += [P("当前 `result` 目录包含 `test1.ir`、`test2.ir`、`test_d1.ir`、`test_o1.ir` 至 `test_o5.ir`、`test_opt.ir`。", "body")]

test_rows = [
    [P("用例", "cell_header"), P("输入", "cell_header"), P("实际输出", "cell_header"), P("状态与步数", "cell_header")],
    [P("test_d1.ir", "cell"), P("无", "cell"), P("500, 0, 121, 256, 361, 64", "cell"), P("返回 0；9,520 步", "cell")],
    [P("test1.ir", "cell"), P("5 / -3 / 0", "cell"), P("1 / -1 / 0", "cell"), P("均返回 0；5 / 7 / 7 步", "cell")],
    [P("test2.ir", "cell"), P("5", "cell"), P("120", "cell"), P("返回 0；39 步", "cell")],
]
test_table = Table(test_rows, colWidths=[25 * mm, 28 * mm, 60 * mm, CONTENT_W - 113 * mm], repeatRows=1)
test_table.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), NAVY),
    ("BACKGROUND", (0, 1), (-1, -1), colors.white),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
    ("BOX", (0, 0), (-1, -1), 0.6, LINE),
    ("INNERGRID", (0, 0), (-1, -1), 0.35, LINE),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ("TOPPADDING", (0, 0), (-1, -1), 6),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
]))
story += [test_table, Spacer(1, 4 * mm)]
story += [P("上述三组虚拟机运行均显示正常退出（返回值 0）。其中 test1 覆盖输入、输出与条件分支；test2 覆盖递归调用；test_d1 用于检查复杂表达式和指令步数。", "body")]

story.append(PageBreak())

# Screenshots
story += [section_title("虚拟机测试截图", "五")]
story += [P("test_d1.ir：复杂运算用例，无输入；输出 500、0、121、256、361、64，返回值 0，执行 9,520 步。", "body")]
story += [screenshot(ASSETS / "test_d1_vm_report.png", max_height=190 * mm)]
story += [P("图 1　test_d1.ir 在 Web IR 虚拟机中的实际运行结果", "caption")]

story.append(PageBreak())

story += [section_title("虚拟机测试截图（续）", "五")]
story += [P("test1.ir：输入 5、-3、0，分别输出 1、-1、0，程序均正常退出。", "body")]
story += [screenshot(ASSETS / "test1_vm.png", max_height=72 * mm)]
story += [P("图 2　test1.ir 的三组输入与输出", "caption")]

story.append(PageBreak())

story += [section_title("虚拟机测试截图（续）", "五")]
story += [P("test2.ir：输入 5，输出 120，返回值 0，执行 39 步。", "body")]
story += [screenshot(ASSETS / "test2_vm.png", max_height=190 * mm)]
story += [P("图 3　test2.ir 的递归阶乘结果", "caption")]
story += [P("三张截图均由实验环境的 IR 虚拟机实际运行生成。", "small")]

doc.build(story, onFirstPage=page_chrome, onLaterPages=page_chrome)
print(f"Wrote {OUTPUT}")
