"""Create the Chinese course report and workflow illustration."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
OUT_DOCX = HERE / "24336008-曾国财-《软件测试实验》课程报告.docx"
FLOW_PNG = HERE / "workflow.png"
NAVY = "17324D"
BLUE = "1D6FA5"
PALE = "EAF3F8"
LIGHT = "F3F6F9"
GRAY = "536574"


def font_file(size: int):
    candidates = (
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\msyh.ttf",
        r"C:\Windows\Fonts\simhei.ttf",
        "/mnt/c/Windows/Fonts/msyh.ttc",
        "/mnt/c/Windows/Fonts/msyh.ttf",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    )
    for candidate in candidates:
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                continue
    raise FileNotFoundError(
        "No Chinese-capable font found. Install fonts-noto-cjk or make Microsoft YaHei available."
    )


def draw_flowchart():
    image = Image.new("RGB", (1600, 1040), "#F7F9FC")
    draw = ImageDraw.Draw(image)
    title_font = font_file(34)
    box_font = font_file(28)
    small_font = font_file(23)
    draw.text((72, 28), "基于原始以太网帧的覆盖引导模糊测试", font=title_font, fill=f"#{NAVY}")

    def box(rect, lines, fill="#FFFFFF", outline=f"#{BLUE}", font=box_font):
        draw.rounded_rectangle(rect, radius=22, fill=fill, outline=outline, width=4)
        x1, y1, x2, y2 = rect
        items = lines.split("\n")
        heights = [draw.textbbox((0, 0), t, font=font)[3] for t in items]
        total = sum(heights) + (len(items) - 1) * 12
        y = y1 + (y2 - y1 - total) / 2
        for text in items:
            bounds = draw.textbbox((0, 0), text, font=font)
            x = x1 + (x2 - x1 - (bounds[2] - bounds[0])) / 2
            draw.text((x, y), text, font=font, fill=f"#{NAVY}")
            y += (bounds[3] - bounds[1]) + 12

    def arrow(start, end, color=f"#{GRAY}", width=5):
        draw.line((start, end), fill=color, width=width)
        import math
        angle = math.atan2(end[1] - start[1], end[0] - start[0])
        length = 18
        p1 = (end[0] - length * math.cos(angle - math.pi / 6), end[1] - length * math.sin(angle - math.pi / 6))
        p2 = (end[0] - length * math.cos(angle + math.pi / 6), end[1] - length * math.sin(angle + math.pi / 6))
        draw.polygon((end, p1, p2), fill=color)

    box((70, 105, 475, 245), "36 个确定性帧语料\nARP · IPv4 · IPv6", fill="#EAF3F8")
    box((598, 105, 1002, 245), "LibFuzzer 变异\n协议字典辅助", fill="#EAF3F8")
    box((1125, 105, 1530, 245), "持久 fuzz 进程\nLLVMFuzzerTestOneInput", fill="#EAF3F8", font=small_font)
    arrow((475, 175), (598, 175))
    arrow((1002, 175), (1125, 175))
    box((475, 330, 1125, 465), "构造 pbuf · 初始化 / 清理 netif\n每次输入隔离 ARP、ND 与 TCP 状态", fill="#FFF5DE", outline="#C68A20", font=small_font)
    arrow((1328, 245), (1328, 295))
    draw.line(((1328, 295), (800, 295), (800, 330)), fill=f"#{GRAY}", width=5)
    arrow((800, 465), (800, 520))
    box((475, 520, 1125, 650), "ethernet_input(frame, netif)\n以太网类型 / 长度边界 / 协议分派", fill="#E8F3EC", outline="#3C8A5B")
    arrow((800, 650), (800, 700))
    draw.line(((255, 700), (1345, 700)), fill=f"#{GRAY}", width=5)
    branch = [
        ((65, 740, 505, 865), "ARP · IPv4\nUDP · TCP · ICMP · IGMP", "#EDF3FB"),
        ((580, 740, 1020, 865), "IPv6 扩展头\nICMPv6 · ND · MLD", "#EDF3FB"),
        ((1095, 740, 1535, 865), "畸形 / 截断帧\n丢弃与异常边界", "#EDF3FB"),
    ]
    for rect, label, color in branch:
        box(rect, label, fill=color, outline="#6486A8", font=small_font)
        xmid = (rect[0] + rect[2]) // 2
        arrow((xmid, 700), (xmid, 740))
    box((445, 930, 1155, 1010), "ASan 检测 + 覆盖反馈 → 保留新路径 / 保存崩溃样本", fill="#F0EAF8", outline="#7854A3", font=small_font)
    for xmid in (285, 800, 1315):
        arrow((xmid, 865), (xmid, 900))
        if xmid != 800:
            draw.line(((xmid, 900), (xmid, 910), (800, 910), (800, 930)), fill=f"#{GRAY}", width=5)
    draw.line(((445, 970), (32, 970), (32, 280), (800, 280)), fill="#7854A3", width=4)
    arrow((800, 280), (800, 245), color="#7854A3", width=4)
    image.save(FLOW_PNG)


def set_run_font(run, name="Microsoft YaHei", size=9.5, bold=None, color=None):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shade = OxmlElement("w:shd")
    shade.set(qn("w:fill"), fill)
    tc_pr.append(shade)


def set_cell_margins(cell, top=75, start=100, bottom=75, end=100):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    margins = tc_pr.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        tc_pr.append(margins)
    for edge, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = margins.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            margins.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def format_table(table, header=True):
    table.autofit = True
    for row_index, row in enumerate(table.rows):
        for cell in row.cells:
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_margins(cell)
            if header and row_index == 0:
                set_cell_shading(cell, NAVY)
            elif row_index % 2 == 0:
                set_cell_shading(cell, LIGHT)
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.paragraph_format.space_before = Pt(0)
                for run in paragraph.runs:
                    set_run_font(run, size=8.5, color="FFFFFF" if header and row_index == 0 else NAVY)
                    if header and row_index == 0:
                        run.bold = True


def add_text(doc, text, bold_prefix=None, size=9.5, color=NAVY, after=3, style=None):
    p = doc.add_paragraph(style=style)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = 1.08
    if bold_prefix and text.startswith(bold_prefix):
        r = p.add_run(bold_prefix)
        set_run_font(r, size=size, bold=True, color=color)
        r = p.add_run(text[len(bold_prefix):])
        set_run_font(r, size=size, color=color)
    else:
        r = p.add_run(text)
        set_run_font(r, size=size, color=color)
    return p


def add_heading(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(5)
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run(text)
    set_run_font(r, size=12, bold=True, color=BLUE)
    return p


def add_bullet(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Inches(0.16)
    p.paragraph_format.first_line_indent = Inches(-0.13)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.05
    r = p.add_run("•  " + text)
    set_run_font(r, size=9.3, color=NAVY)
    return p


def set_page_field(paragraph):
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    value = OxmlElement("w:t")
    value.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for el in (begin, instr, separate, value, end):
        run._r.append(el)
    set_run_font(run, size=8, color=GRAY)


def create_report():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Inches(8.27)
    section.page_height = Inches(11.69)
    section.top_margin = Inches(0.62)
    section.bottom_margin = Inches(0.58)
    section.left_margin = Inches(0.67)
    section.right_margin = Inches(0.67)
    section.header_distance = Inches(0.28)
    section.footer_distance = Inches(0.28)
    normal = doc.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(9.5)
    normal.paragraph_format.space_after = Pt(3)

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = header.add_run("软件测试实验大作业  |  lwIP 网络协议栈模糊测试")
    set_run_font(r, size=8, color=GRAY)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = footer.add_run("fuzz-third_party_lwip  ·  ")
    set_run_font(r, size=8, color=GRAY)
    set_page_field(footer)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run("面向 lwIP 的覆盖引导模糊测试实践")
    set_run_font(r, size=20, bold=True, color=NAVY)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(8)
    r = p.add_run("目标：third_party_lwip · src/netif/ethernet.c::ethernet_input")
    set_run_font(r, size=10, color=BLUE)

    meta = doc.add_table(rows=2, cols=2)
    meta.cell(0, 0).text = "姓名：曾国财"
    meta.cell(0, 1).text = "学号：24336008"
    meta.cell(1, 0).text = "A/B：Windows x64；源码验证：Ubuntu 24.04"
    meta.cell(1, 1).text = "源码版本：lwIP 2.2.1"
    format_table(meta, header=False)
    for row in meta.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                for run in p.runs:
                    set_run_font(run, size=8.5, color=GRAY)

    add_heading(doc, "摘要")
    add_text(doc, "本实验围绕以太网接收入口构造原始帧 fuzz target，并以结构化语料和协议字典改善覆盖引导搜索。相同二进制、相同 20,000 次预算下，LibFuzzer 反馈 cov 从 766 增至 820（+7.1%），ft 从 909 增至 980（+7.8%）。两个公开缺陷已在 WSL / Clang 18 下通过 ASan 动态复现，完整日志已归档。36 种子配置的 120 秒预跑覆盖 2,123 / 3,932 行（53.99%）；六小时主 fuzz 完成 21,601 秒、2,561,764,357 次执行，退出码 0、峰值 RSS 520 MB、无 sanitizer 错误，最终覆盖 2,136 / 3,932 行（54.32%）。")

    add_heading(doc, "1 目标与测试思路")
    add_text(doc, "lwIP 是嵌入式 TCP/IP 协议栈，`ethernet_input` 接收长度不可信的二层帧，再根据 EtherType 分派到 ARP、IPv4、IPv6 等路径。边界长度、VLAN、分片、扩展头、协议选项和状态清理均适合覆盖引导模糊测试。课程默认配置关闭重组以保持单帧确定性；输入校验关闭若干 checksum gate，使变异更容易进入协议处理逻辑。")
    add_text(doc, "Driver 每次最多接收 4096 字节，包装为 pbuf 后调用 netif 的 `ethernet_input`；对每个输入重建并清理 netif、ARP / ND 状态和短时 TCP PCB。固定地址、时钟和随机种子降低非确定性，不使用真实网卡或主机 socket。")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(0)
    p.add_run().add_picture(str(FLOW_PNG), width=Inches(6.8))
    cap = doc.add_paragraph("图 1　Ethernet 输入、协议分派与覆盖反馈流程")
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(0)
    for run in cap.runs:
        set_run_font(run, size=8, color=GRAY)

    doc.add_page_break()
    add_heading(doc, "2 Driver 实现与优化")
    add_bullet(doc, "引擎：LibFuzzer 持久化接口 `LLVMFuzzerTestOneInput`；源码构建采用 Clang、ASan、LLVM profile instrumentation 与 CMake/Ninja。")
    add_bullet(doc, "输入：`make_corpus.py` 当前确定性生成 36 个 Ethernet 帧，覆盖 ARP 请求/响应、IPv4 选项/UDP/TCP/ICMP/IGMP、IPv6 扩展头/ND/MLD 和截断帧；另为 IPv4 multicast listener、IGMP group query/report 和动态 UDP 端口补充定向样本；SHA-256 manifest 用于回归核验。")
    add_bullet(doc, "字典：增加 EtherType、IP 版本头、端口、TCP flag、IPv6 ICMP 等结构字节，提升变异形成可解析协议前缀的机会。")
    add_bullet(doc, "隔离：Driver 清理每次输入创建的 netif、协议邻居状态和 TCP 临时连接；丢弃所有链路输出，避免外部网络副作用。")
    add_bullet(doc, "报告：`report_coverage.sh` 合并 profile，分别输出推荐目标源文件及 core 文件的行/区域/分支报告与 HTML。")

    add_heading(doc, "3 同预算对照与压力运行")
    add_text(doc, "对照使用课程包同一 Windows x64 预编译 fuzz binary；只替换语料与字典。两组均使用 `-runs=20000 -seed=17 -max_len=4096 -timeout=10 -rss_limit_mb=1024`，因此预算一致。")
    table = doc.add_table(rows=1, cols=5)
    for i, head in enumerate(("配置", "语料", "初始 → 最终 cov", "最终 ft", "峰值 RSS")):
        table.cell(0, i).text = head
    for values in (
        ("基线", "10 个", "532 → 766", "909", "47 MB"),
        ("改进", "33 个", "593 → 820", "980", "48 MB"),
    ):
        cells = table.add_row().cells
        for i, value in enumerate(values): cells[i].text = value
    format_table(table)
    add_text(doc, "最终 cov 提升 54（7.05%），ft 提升 71（7.81%）。cov/ft 是 LibFuzzer 的覆盖反馈计数，不等同于源代码行覆盖。初始值因种子集不同而不同；最终值是同等 fuzz 次数下观察到的结果。", size=9)
    add_text(doc, "优化语料短测完成 10,000,000 次运行：48 秒、约 208,333 exec/s、峰值 RSS 526 MB、退出码 0，日志未出现 ASan 报错。六小时主 fuzz 于 2026-12-03T16:08:05Z 至 2026-12-03T22:08:06Z 运行 21,601 秒，完成 2,561,764,357 次执行，平均 118,594 exec/s，峰值 RSS 520 MB，退出码 0，日志未发现 sanitizer/runtime error。运行记录见 `fuzz/runs/6h-20261203T160758Z/`。", size=9)

    add_heading(doc, "4 缺陷分析与复现状态")
    add_text(doc, "对 lwIP 2.2.1 源码与公开上游修复逐行比对，定位两个可由网络输入触发的栈越界写。两者位于默认课程 profile 未编译启用的可选应用，因此加入隔离的 ASan 回归 target；不把结果混入主 Ethernet 稳定性运行。漏洞编号均为公开 CVE，本实验目标是复核并形成可重复证据，不宣称独立原创发现。")

    vtable = doc.add_table(rows=1, cols=3)
    for i, head in enumerate(("缺陷", "触发条件 / 根因", "证据状态")):
        vtable.cell(0, i).text = head
    rows = [
        ("CVE-2026-112062\nmDNS", "服务搜索期间收到超长非法 PTR RDATA；解码失败后，网络长度被直接 memcpy 到栈上 `mdns_domain`。SRV RDLENGTH < 6 也会触发长度下溢。", "ASan 已确认：`mdns_handle_response`；日志 `reports/vulnerability-repro/20261203T142758Z/mdns/mdns.log`。被测进程 exit 1 为 ASan 中止的预期结果。"),
        ("CVE-2026-8836\nSNMPv3", "`msgAuthenticationParameters` 超过 12 字节；长度断言被注释，解码器以网络 TLV 长度拷贝到固定栈缓冲区。", "ASan 已确认：`snmp_parse_inbound_frame`；日志 `reports/vulnerability-repro/20261203T142758Z/snmpv3/snmpv3.log`。被测进程 exit 1 为 ASan 中止的预期结果。"),
    ]
    for row in rows:
        cells = vtable.add_row().cells
        for i, value in enumerate(row): cells[i].text = value
    format_table(vtable)
    add_heading(doc, "已提供的确定性回归")
    add_text(doc, "`fuzz/vuln_repro/` 含两个独立 driver、选项覆盖配置、CMake 构建脚本和确定性 Ethernet PoC。`config_vuln_repros.sh` 只有在日志同时包含 `AddressSanitizer: stack-buffer-overflow` 与对应函数名时才报告复现成功。用户在 WSL2 / Clang 18 下完成构建并成功复现两项越界：mDNS 300 字节非法 PTR RDATA 命中 `mdns_handle_response`；SNMPv3 4096 字节认证参数命中 `snmp_parse_inbound_frame`。ASan 中止使被测进程退出码为 1，脚本据日志校验后返回成功。原始日志与退出码保存在 `reports/vulnerability-repro/20261203T142758Z/`。")
    add_text(doc, "mDNS 上游修复：ab2f69c7；SNMPv3 上游修复：0c957ec。补丁将作为根因对照，不修改课程源代码。完整漏洞分析见 `reports/vulnerabilities/`。", size=9)

    doc.add_page_break()
    add_heading(doc, "5 迭代记录、模型协作与复现")
    add_text(doc, "基线阶段使用起始 10 个语料；按二层分派与协议前缀增加 23 个种子，得到 33 个种子的改进组，并在固定 20k budget 下完成 A/B。此后又加入组播、IGMP 与动态 UDP 端口等定向样本，最终主语料为 36 个。曾遇到 LibFuzzer 不接受词条尾部行内注释，删除注释后重跑；生成器加入 `--check` 和 SHA-256 manifest，避免手工修改样本导致不可复现。")
    add_heading(doc, "大模型辅助与问题迭代")
    add_text(doc, "开发期间将真实编译错误、首次未触发 ASan 的日志和配置片段提交给 Codex 进行多轮排查。模型输出仅作为诊断假设；是否采纳以本机重新构建、确定性语料检查和 sanitizer 日志为准。")
    add_bullet(doc, "构建配置：针对 `mdns.c` 中 `netif_alloc_client_data_id` 未声明和 SNMP MIB2 缺少统计配置的问题，结合 lwIP 选项补充 `LWIP_NUM_NETIF_CLIENT_DATA=1`、`MIB2_STATS=1`，并增加 SNMPv3 测试端口；随后在 WSL / Clang 18 下完成构建。")
    add_bullet(doc, "PoC 触达：首轮固定输入只显示执行结束，没有预期函数栈帧或 ASan 报告；根据日志回查报文路径、应用配置和目标回调，调整确定性 PoC 生成器及独立 driver。最终 mDNS 与 SNMPv3 日志分别命中目标函数和 `stack-buffer-overflow`。")
    add_bullet(doc, "复核方式：对模型建议逐项运行 corpus `--check`、Clang 构建及两项 ASan 回归；仅保留检查通过的改动。固定预算 A/B、源码覆盖和六小时运行均以实际日志/profile 作为结果依据。")
    add_text(doc, "复现环境为 WSL、Clang 18、CMake 与 Ninja；两项修订 PoC 的 ASan 日志归档在 `reports/vulnerability-repro/20261203T142758Z/`。36 种子配置的 120 秒预跑覆盖 2,123 / 3,932 行（53.99%）；六小时主 fuzz 的最终报告位于 `reports/6h-20261203T160758Z/`，覆盖 2,136 / 3,932 行（54.32%）。覆盖行数按 TOTAL 的 Lines − Missed Lines 计算，两次运行均超过 2,000 行起点。六小时运行耗时 21,601 秒，退出码 0，无 sanitizer/runtime error；详细日志及 profile 位于 `fuzz/runs/6h-20261203T160758Z/`。")
    add_heading(doc, "本机最终验证顺序")
    for item in (
        "在 Ubuntu 24.04 / WSL2 安装课程依赖：`clang-18 llvm-18 libclang-rt-18-dev cmake ninja-build`。",
        "从交付包目录运行 `python3 fuzz/make_corpus.py --check`，再运行 `./config_fuzzing.sh --runs 20000 fuzz/verify-run` 与 `./report_coverage.sh fuzz/verify-run`，保存 TOTAL 行和 HTML 报告。",
        "已完成：`python3 fuzz/vuln_repro/generate_cve_corpus.py --check && ./config_vuln_repros.sh`；两份日志均命中预期函数与 ASan 栈越界，见 `reports/vulnerability-repro/20261203T142758Z/`。",
        "已完成：`./run_6h.sh`；运行目录 `fuzz/runs/6h-20261203T160758Z/` 记录开始/结束时间、参数、退出码、fuzz 日志和 profile，耗时 21,601 秒，退出码 0。",
    ):
        add_bullet(doc, item)
    add_heading(doc, "加分证据检查表")
    evidence = doc.add_table(rows=1, cols=3)
    for i, head in enumerate(("项目", "证据文件", "提交判定")):
        evidence.cell(0, i).text = head
    for row in (
        ("行覆盖", "reports/6h-20261203T160758Z/targets-coverage.txt", "2,136 / 3,932 行（54.32%）；已超过 2,000 行起点"),
        ("mDNS / SNMPv3", "reports/vulnerability-repro/<时间戳>/*.log", "分别命中预期函数与 ASan 栈越界；exit code 记录在案"),
        ("6 小时长稳", "fuzz/runs/6h-20261203T160758Z/", "21,601 秒、退出码 0、无 sanitizer/runtime error"),
    ):
        cells = evidence.add_row().cells
        for i, value in enumerate(row): cells[i].text = value
    format_table(evidence)
    add_heading(doc, "结论")
    add_text(doc, "本阶段已完成 driver/语料/字典交付、20k 同预算优化对照、10M 短测、两项公开缺陷的 ASan 动态复现、超过 2,000 行的源码覆盖和六小时稳定性运行。mDNS `mdns_handle_response` 与 SNMPv3 `snmp_parse_inbound_frame` 均由 ASan 报告栈缓冲区溢出，原始日志和退出码已归档；六小时主 fuzz 运行 21,601 秒、退出码 0、无 sanitizer/runtime error，最终覆盖 2,136 / 3,932 行（54.32%）。")
    add_heading(doc, "参考资料")
    for item in (
        "LLVM, LibFuzzer 文档：llvm.org/docs/LibFuzzer.html",
        "lwIP 上游 mDNS 修复：github.com/lwip-tcpip/lwip/commit/ab2f69c7d8980c01cdd67ed4b23ac61118ed0205",
        "lwIP 上游 SNMPv3 修复：github.com/lwip-tcpip/lwip/commit/0c957ec03054eb6c8205e9c9d1d05d90ada3898c",
        "GitHub Advisory Database, CVE-2026-8836：GHSA-3w8m-3w76-f6mh；Debian Security Tracker, CVE-2026-112062。",
    ):
        add_bullet(doc, item)

    doc.core_properties.title = "面向 lwIP 的覆盖引导模糊测试实践"
    doc.core_properties.subject = "软件测试实验大作业报告"
    doc.core_properties.author = ""
    doc.save(OUT_DOCX)


if __name__ == "__main__":
    draw_flowchart()
    create_report()
    print(f"Created {OUT_DOCX}")
