"""BuiltDocument → .docx (한글/HWP 에서 열어 편집 가능)."""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from .builder import Block, BuiltDocument, _items_to_blocks

PLACEHOLDER_COLOR = RGBColor(0x80, 0x80, 0x80)


class _Styler:
    def __init__(self, style: dict):
        self.fonts = style["fonts"]
        self.sizes = style["sizes_pt"]
        self.indent_chars = style.get("indent_chars", [1, 2, 3])

    def run(self, paragraph, text, *, font="body", size=None, bold=False, color=None):
        run = paragraph.add_run(text)
        name = self.fonts.get(font, font)
        run.font.name = name
        rpr = run._element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.insert(0, rfonts)
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rfonts.set(qn(attr), name)
        run.font.size = Pt(size or self.sizes["level1"])
        run.bold = bold
        if color is not None:
            run.font.color.rgb = color
        return run

    def level_size(self, level: int) -> float:
        key = f"level{min(level, 3)}"
        return self.sizes[key]


def _set_cell_border(cell, **edges):
    """edges: top/bottom/left/right = (size_eighths_pt, 'single')"""
    tc_pr = cell._element.get_or_add_tcPr()
    borders = tc_pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge, (size, val) in edges.items():
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), val)
        el.set(qn("w:sz"), str(size))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)


def _shade(cell, fill="E7E6E6"):
    tc_pr = cell._element.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def _clear_first_paragraph(cell):
    """새 셀의 기본 빈 문단을 재사용하기 위한 헬퍼."""
    return cell.paragraphs[0]


class DocxRenderer:
    def __init__(self, built: BuiltDocument):
        self.built = built
        self.tpl = built.template
        self.c = built.content
        self.meta = self.c.get("meta") or {}
        self.s = _Styler(self.tpl.style)
        self.doc = Document()
        self._setup_page()

    # ---------- 공통 ----------
    def _setup_page(self):
        margins = self.tpl.style["page"]["margins_mm"]
        sec = self.doc.sections[0]
        sec.orientation = WD_ORIENT.PORTRAIT
        sec.page_width, sec.page_height = Mm(210), Mm(297)
        sec.top_margin, sec.bottom_margin = Mm(margins["top"]), Mm(margins["bottom"])
        sec.left_margin, sec.right_margin = Mm(margins["left"]), Mm(margins["right"])
        normal = self.doc.styles["Normal"]
        normal.font.name = self.s.fonts["body"]
        normal.element.rPr.rFonts.set(qn("w:eastAsia"), self.s.fonts["body"])
        normal.paragraph_format.space_after = Pt(2)
        normal.paragraph_format.line_spacing = 1.15

    def _para(self, container, align=None, space_before=0, space_after=2):
        p = container.add_paragraph()
        if align is not None:
            p.alignment = align
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(space_after)
        return p

    def _page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def _boxed(self, text, *, font="title", size=None, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER,
               top=18, bottom=18, fill=None):
        table = self.doc.add_table(rows=1, cols=1)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = table.cell(0, 0)
        _set_cell_border(cell, top=(top, "single"), bottom=(bottom, "single"),
                         left=(4 if fill else 0, "single" if fill else "nil"),
                         right=(4 if fill else 0, "single" if fill else "nil"))
        if fill:
            _shade(cell, fill)
        p = _clear_first_paragraph(cell)
        p.alignment = align
        self.s.run(p, text, font=font, size=size or self.s.sizes["title"], bold=bold)
        return cell

    def _heading(self, container, label):
        p = self._para(container, space_before=10, space_after=4)
        self.s.run(p, label, font="heading", size=self.s.sizes["heading"], bold=True)

    def _blocks(self, container, blocks: list[Block], base_level_offset=0):
        unit = self.s.sizes["level1"]
        for b in blocks:
            level = b.level + base_level_offset
            color = PLACEHOLDER_COLOR if b.placeholder else None
            if b.kind == "table":
                self._table(container, b)
                continue
            p = self._para(container, space_before=2 if b.level == 1 else 0)
            indent_chars = self.s.indent_chars[min(level, len(self.s.indent_chars)) - 1]
            p.paragraph_format.left_indent = Pt(unit * (indent_chars + 1))
            p.paragraph_format.first_line_indent = Pt(-unit)
            if b.kind == "note":
                size = self.s.level_size(b.level) + self.s.sizes.get("note_delta", -2)
                self.s.run(p, f"{b.bullet} {b.text}", font="note", size=size, color=color)
            elif b.kind == "source":
                size = self.s.level_size(b.level) + self.s.sizes.get("note_delta", -2)
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                self.s.run(p, b.text, font="note", size=size, color=color)
            else:
                self.s.run(p, f"{b.bullet} {b.text}", size=self.s.level_size(b.level),
                           color=color)

    def _table(self, container, b: Block):
        if b.caption:
            p = self._para(container, space_before=4)
            self.s.run(p, f"  < {b.caption} >", font="table", size=self.s.sizes["table"] + 1, bold=True)
        ncols = len(b.headers or (b.rows[0] if b.rows else [""]))
        nrows = len(b.rows) + (1 if b.headers else 0)
        table = container.add_table(rows=nrows, cols=ncols)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        r0 = 0
        if b.headers:
            for j, h in enumerate(b.headers):
                cell = table.cell(0, j)
                _shade(cell)
                p = _clear_first_paragraph(cell)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                self.s.run(p, h, font="table", size=self.s.sizes["table"], bold=True)
            r0 = 1
        for i, row in enumerate(b.rows):
            for j, val in enumerate(row):
                p = _clear_first_paragraph(table.cell(r0 + i, j))
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                self.s.run(p, val, font="table", size=self.s.sizes["table"])
        # 표 뒤 간격
        if hasattr(container, "add_paragraph"):
            self._para(container, space_after=0)

    def _references_and_attachments(self):
        refs = self.c.get("references") or []
        if refs:
            self._page_break()
            self._boxed("참    고    자    료", size=self.s.sizes["heading"] + 2)
            for i, ref in enumerate(refs, 1):
                title = ref if isinstance(ref, str) else ref.get("title", "")
                p = self._para(self.doc, space_before=12)
                self.s.run(p, f"참고{i}", font="heading", size=self.s.sizes["heading"], bold=True)
                self.s.run(p, f"  {title}", size=self.s.sizes["level1"])
                if isinstance(ref, dict) and ref.get("items"):
                    self._blocks(self.doc, _items_to_blocks(self.tpl, ref["items"], 1))
        atts = self.c.get("attachments") or []
        if atts:
            p = self._para(self.doc, space_before=12)
            for i, att in enumerate(atts, 1):
                label = "붙임" if i == 1 else "    "
                self.s.run(p, f"{label}  {i}. {att}", size=self.s.sizes["level2"])
                if i < len(atts):
                    p = self._para(self.doc)

    # ---------- 양식별 ----------
    def _render_report(self):
        m = self.meta
        head = " ".join(str(x) for x in [m.get("date"), m.get("department")] if x)
        if m.get("reporter"):
            head += f" {m['reporter']}" + (f"(☎{m['phone']})" if m.get("phone") else "")
        if head.strip():
            p = self._para(self.doc, align=WD_ALIGN_PARAGRAPH.RIGHT)
            self.s.run(p, head.strip(), font="note", size=self.s.sizes["table"])
        self._boxed(self.c["title"])
        if self.c.get("purpose"):
            p = self._para(self.doc, space_before=6, space_after=6)
            self.s.run(p, f" {self.c['purpose']}", size=self.s.sizes["level2"])
        for s in self.built.sections:
            self._heading(self.doc, s.label)
            self._blocks(self.doc, s.blocks)

    def _approval_table(self):
        defaults = self.tpl.raw.get("approval_defaults", {})
        ap = {**defaults, **(self.meta.get("approval") or {})}
        signers = list(ap.get("signers") or [])
        table = self.doc.add_table(rows=4, cols=max(len(signers), 1) + 1)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.RIGHT
        for j, name in enumerate(signers, 1):
            p = _clear_first_paragraph(table.cell(0, j))
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            self.s.run(p, str(name), font="table", size=self.s.sizes["table"] - 1, bold=True)
            _shade(table.cell(0, j))
        info = [
            ("문서번호", ap.get("doc_number", "")),
            ("협    조", ap.get("cooperation", "")),
            ("보존기간", f"{ap.get('retention', '')}   결재일자 {ap.get('approval_date', '')}   "
                         f"공개구분 {ap.get('disclosure', '')}"),
        ]
        for i, (k, v) in enumerate(info, 1):
            left = table.cell(i, 0)
            _shade(left)
            self.s.run(_clear_first_paragraph(left), k, font="table", size=self.s.sizes["table"] - 1, bold=True)
            right = table.cell(i, 1)
            if len(signers) > 1:
                right = right.merge(table.cell(i, len(signers)))
            self.s.run(_clear_first_paragraph(right), str(v), font="table", size=self.s.sizes["table"] - 1)
        self._para(self.doc)

    def _render_plan(self):
        m = self.meta
        subtitle = m.get("subtitle")
        self._approval_table()
        # 표지
        for _ in range(6):
            self._para(self.doc)
        if subtitle:
            p = self._para(self.doc, align=WD_ALIGN_PARAGRAPH.CENTER)
            self.s.run(p, subtitle, font="heading", size=self.s.sizes["subtitle"] + 2)
        self._boxed(self.c["title"], size=self.s.sizes["title"] + 6, top=24, bottom=24)
        for _ in range(8):
            self._para(self.doc)
        for text, size in ((m.get("date"), self.s.sizes["heading"]),
                           (m.get("organization"), self.s.sizes["title"])):
            if text:
                p = self._para(self.doc, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)
                self.s.run(p, str(text), font="title", size=size, bold=True)
        self._page_break()
        # 본문 첫 장
        if subtitle:
            p = self._para(self.doc, align=WD_ALIGN_PARAGRAPH.CENTER)
            self.s.run(p, subtitle, font="heading", size=self.s.sizes["subtitle"])
        self._boxed(self.c["title"])
        if self.c.get("purpose"):
            self._para(self.doc, space_after=0)
            cell = self._boxed("", font="body", top=4, bottom=4, fill="F2F2F2",
                               align=WD_ALIGN_PARAGRAPH.LEFT)
            p = cell.paragraphs[0]
            mark = self.tpl.bullets[0]
            self.s.run(p, f"{mark} {self.c['purpose']}", size=self.s.sizes["level1"])
        for s in self.built.sections:
            self._heading(self.doc, s.label)
            self._blocks(self.doc, s.blocks)
        self._references_and_attachments()

    def _render_proposal(self):
        title = self.c.get("title") or self.tpl.raw.get("default_title", "정책제안서")
        p = self._para(self.doc, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)
        self.s.run(p, title, font="title", size=self.s.sizes["title"] + 4, bold=True)
        if self.meta.get("proposer") or self.meta.get("date"):
            info = " ".join(str(x) for x in [self.meta.get("date"), self.meta.get("proposer")] if x)
            p = self._para(self.doc, align=WD_ALIGN_PARAGRAPH.RIGHT)
            self.s.run(p, info, font="note", size=self.s.sizes["table"])
        table = self.doc.add_table(rows=len(self.built.sections), cols=2)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        for col, width in zip(table.columns, (Mm(32), Mm(138))):
            col.width = width
        for i, s in enumerate(self.built.sections):
            left, right = table.cell(i, 0), table.cell(i, 1)
            left.width, right.width = Mm(32), Mm(138)
            _shade(left)
            lp = _clear_first_paragraph(left)
            lp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            self.s.run(lp, s.section.title, font="heading", size=self.s.sizes["level2"], bold=True)
            if s.section.subtitle:
                sp = left.add_paragraph()
                sp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                self.s.run(sp, s.section.subtitle, font="note", size=self.s.sizes["table"])
            # 사업명처럼 한 줄 값이면 기호 없이 굵게
            if len(s.blocks) == 1 and s.blocks[0].kind == "item" and s.blocks[0].level == 1 \
                    and s.section.title.startswith("사업"):
                rp = _clear_first_paragraph(right)
                rp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                self.s.run(rp, s.blocks[0].text, size=self.s.sizes["level1"], bold=True,
                           color=PLACEHOLDER_COLOR if s.blocks[0].placeholder else None)
                continue
            first = right.paragraphs[0]
            self._blocks(right, s.blocks)
            first._element.getparent().remove(first._element)
        self._references_and_attachments()

    def render(self) -> Document:
        layout = self.tpl.layout
        if layout == "report":
            self._render_report()
        elif layout == "plan":
            self._render_plan()
        elif layout == "table":
            self._render_proposal()
        else:  # pragma: no cover - 템플릿 오류
            raise ValueError(f"알 수 없는 layout: {layout}")
        if self.tpl.layout == "report":
            self._references_and_attachments()
        core = self.doc.core_properties
        core.title = str(self.c.get("title") or self.tpl.name)
        core.subject = f"{self.tpl.name} - {self.tpl.type_name}"
        return self.doc


def render_docx(built: BuiltDocument, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    DocxRenderer(built).render().save(path)
    return path
