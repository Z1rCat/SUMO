from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
MD_PATH = ROOT / "project" / "docs" / "patent_disclosure_supplement.md"
DOCX_PATH = ROOT / "project" / "docs" / "patent_disclosure_supplement.docx"
ASSET_DIR = ROOT / "project" / "docs" / "patent_disclosure_assets"
ASSET_DIR.mkdir(parents=True, exist_ok=True)


def east_asia(run, font_name: str = "SimSun") -> None:
    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.rFonts
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.append(r_fonts)
    r_fonts.set(qn("w:eastAsia"), font_name)


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_text(cell, text: str, bold: bool = False) -> None:
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if len(text) < 18 else WD_ALIGN_PARAGRAPH.LEFT
    r = p.add_run(text)
    r.bold = bold
    r.font.size = Pt(8.5)
    r.font.name = "Times New Roman"
    east_asia(r)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def add_table(doc: Document, rows: list[list[str]]) -> None:
    if not rows:
        return
    col_count = max(len(r) for r in rows)
    table = doc.add_table(rows=1, cols=col_count)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for i in range(col_count):
        set_cell_text(table.rows[0].cells[i], rows[0][i] if i < len(rows[0]) else "", True)
        set_cell_shading(table.rows[0].cells[i], "D9EAF7")
    for row in rows[1:]:
        cells = table.add_row().cells
        for i in range(col_count):
            set_cell_text(cells[i], row[i] if i < len(row) else "")
    doc.add_paragraph("")


def add_code(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Pt(18)
    for line_i, line in enumerate(text.splitlines()):
        if line_i:
            p.add_run().add_break()
        r = p.add_run(line)
        r.font.name = "Consolas"
        r.font.size = Pt(9.2)


def add_paragraph(doc: Document, text: str, quote: bool = False) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.15
    if not quote:
        p.paragraph_format.first_line_indent = Pt(21)
    else:
        p.paragraph_format.left_indent = Pt(18)
    r = p.add_run(text)
    r.italic = quote
    east_asia(r)


def add_image(doc: Document, image_path: Path, caption: str | None, width: float = 6.2) -> None:
    if not image_path.exists():
        add_paragraph(doc, f"[image missing: {image_path}]")
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(image_path), width=Inches(width))
    if caption:
        cap = doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = cap.add_run(caption)
        r.bold = True
        r.font.size = Pt(9)
        east_asia(r, "Microsoft YaHei")


def font(size: int, bold: bool = False):
    candidates = [
        Path(r"C:\Windows\Fonts\msyhbd.ttc") if bold else Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
        Path(r"C:\Windows\Fonts\simsun.ttc"),
        Path(r"C:\Windows\Fonts\arial.ttf"),
    ]
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def draw_wrapped(draw: ImageDraw.ImageDraw, box, text: str, fnt, fill=(17, 24, 39)) -> None:
    x1, y1, x2, y2 = box
    max_w = x2 - x1 - 34
    lines: list[str] = []
    for raw in text.split("\n"):
        cur = ""
        for ch in raw:
            test = cur + ch
            if draw.textbbox((0, 0), test, font=fnt)[2] <= max_w:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = ch
        if cur:
            lines.append(cur)
    line_h = int(fnt.size * 1.25)
    y = y1 + max(0, (y2 - y1 - line_h * len(lines)) // 2)
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=fnt)
        x = x1 + (x2 - x1 - (bbox[2] - bbox[0])) // 2
        draw.text((x, y), line, fill=fill, font=fnt)
        y += line_h


def arrow(draw: ImageDraw.ImageDraw, start, end) -> None:
    import math

    line = (37, 99, 235)
    draw.line([start, end], fill=line, width=4)
    sx, sy = start
    ex, ey = end
    angle = math.atan2(ey - sy, ex - sx)
    size = 14
    pts = [
        (ex, ey),
        (ex - size * math.cos(angle - math.pi / 6), ey - size * math.sin(angle - math.pi / 6)),
        (ex - size * math.cos(angle + math.pi / 6), ey - size * math.sin(angle + math.pi / 6)),
    ]
    draw.polygon(pts, fill=line)


def make_mermaid_image(code: str, index: int) -> Path:
    labels = re.findall(r'\["([^"]+)"\]', code)
    if not labels:
        labels = [line.strip() for line in code.splitlines() if line.strip() and not line.strip().startswith("flowchart")]
    labels = labels[:12]
    w = 1700
    box_h = 118
    gap = 50
    top = 130
    h = max(650, top + len(labels) * (box_h + gap) + 80)
    img = Image.new("RGB", (w, h), (248, 250, 252))
    draw = ImageDraw.Draw(img)
    title_font = font(34, True)
    body_font = font(25)
    draw.text((70, 50), f"图{index} 流程图", fill=(17, 24, 39), font=title_font)
    centers = []
    x1, x2 = 190, 1510
    y = top
    for i, label in enumerate(labels):
        fill = (219, 234, 254) if i % 2 else (255, 255, 255)
        draw.rounded_rectangle((x1, y, x2, y + box_h), radius=18, fill=fill, outline=(37, 99, 235), width=3)
        draw_wrapped(draw, (x1, y, x2, y + box_h), label, body_font)
        centers.append((w // 2, y + box_h // 2))
        y += box_h + gap
    for i in range(len(centers) - 1):
        arrow(draw, (centers[i][0], centers[i][1] + box_h // 2), (centers[i + 1][0], centers[i + 1][1] - box_h // 2))
    path = ASSET_DIR / f"fig_mermaid_{index}.png"
    img.save(path)
    return path


def split_table_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip().replace("<br>", "\n") for c in line.split("|")]


def is_table_separator(line: str) -> bool:
    cells = split_table_row(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", c.strip()) for c in cells)


def build_docx() -> None:
    lines = MD_PATH.read_text(encoding="utf-8").splitlines()
    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = Inches(0.72)
    sec.bottom_margin = Inches(0.72)
    sec.left_margin = Inches(0.78)
    sec.right_margin = Inches(0.78)

    styles = doc.styles
    styles["Normal"].font.name = "Times New Roman"
    styles["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), "SimSun")
    styles["Normal"].font.size = Pt(10.5)
    for style_name in ["Heading 1", "Heading 2", "Heading 3"]:
        styles[style_name].font.name = "Times New Roman"
        styles[style_name]._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    styles["Heading 1"].font.size = Pt(16)
    styles["Heading 1"].font.bold = True
    styles["Heading 1"].font.color.rgb = RGBColor(31, 78, 121)
    styles["Heading 2"].font.size = Pt(13)
    styles["Heading 2"].font.bold = True
    styles["Heading 2"].font.color.rgb = RGBColor(31, 78, 121)
    styles["Heading 3"].font.size = Pt(11.5)
    styles["Heading 3"].font.bold = True

    i = 0
    mermaid_index = 1
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("```"):
            lang = stripped.strip("`").strip()
            block: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            i += 1
            code = "\n".join(block)
            if lang == "mermaid":
                img = make_mermaid_image(code, mermaid_index)
                add_image(doc, img, f"图{mermaid_index} 流程图", width=5.8)
                mermaid_index += 1
            else:
                add_code(doc, code)
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and is_table_separator(lines[i + 1]):
            rows = [split_table_row(stripped)]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(split_table_row(lines[i]))
                i += 1
            add_table(doc, rows)
            continue
        img_match = re.match(r"!\[([^\]]*)\]\(([^)]+)\)", stripped)
        if img_match:
            caption = img_match.group(1)
            rel = img_match.group(2)
            img_path = (MD_PATH.parent / rel).resolve()
            add_image(doc, img_path, caption or None, width=5.8)
            i += 1
            continue
        if stripped.startswith("# "):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(stripped[2:].strip())
            r.bold = True
            r.font.size = Pt(20)
            r.font.color.rgb = RGBColor(31, 78, 121)
            east_asia(r, "Microsoft YaHei")
        elif stripped.startswith("## "):
            doc.add_heading(stripped[3:].strip(), level=1)
        elif stripped.startswith("### "):
            doc.add_heading(stripped[4:].strip(), level=2)
        elif stripped.startswith(">"):
            add_paragraph(doc, stripped.lstrip("> ").strip(), quote=True)
        elif re.match(r"^[-*]\s+", stripped):
            text = re.sub(r"^[-*]\s+", "", stripped)
            p = doc.add_paragraph(style="List Bullet")
            r = p.add_run(text)
            east_asia(r)
        elif re.match(r"^\d+\.\s+", stripped):
            text = re.sub(r"^\d+\.\s+", "", stripped)
            p = doc.add_paragraph(style="List Number")
            r = p.add_run(text)
            east_asia(r)
        else:
            para = [stripped]
            i += 1
            while i < len(lines):
                nxt = lines[i].strip()
                if not nxt or nxt.startswith("#") or nxt.startswith("```") or nxt.startswith("|") or nxt.startswith(">") or re.match(r"^[-*]\s+", nxt) or re.match(r"^\d+\.\s+", nxt) or re.match(r"!\[([^\]]*)\]\(([^)]+)\)", nxt):
                    break
                para.append(nxt)
                i += 1
            add_paragraph(doc, " ".join(para))
            continue
        i += 1

    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = footer.add_run("补充交底材料 - 工程原型样例数据生成")
    east_asia(r)
    doc.save(DOCX_PATH)


if __name__ == "__main__":
    build_docx()
    print(DOCX_PATH)
