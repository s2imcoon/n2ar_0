"""BuiltDocument → .hwpx (한글 문서 형식, OWPML).

python-hwpx(Apache-2.0)를 사용해 한글 프로그램 없이 hwpx 를 직접 만든다.
레이아웃은 docx 렌더러와 같은 규칙(제목 상자, 결재란, 표지, 기호 체계, 2열 표)을 따른다.
"""
from __future__ import annotations

from pathlib import Path

from hwpx.document import HwpxDocument

from .builder import Block, BuiltDocument, _items_to_blocks

HWPUNIT_PER_MM = 7200 / 25.4          # 1 HWPUNIT = 1/7200 inch
PLACEHOLDER_COLOR = "#808080"
SHADE = "#E7E6E6"
LIGHT_SHADE = "#F2F2F2"


def mm(value: float) -> int:
    return round(value * HWPUNIT_PER_MM)


class HwpxRenderer:
    def __init__(self, built: BuiltDocument):
        self.built = built
        self.tpl = built.template
        self.c = built.content
        self.meta = self.c.get("meta") or {}
        style = self.tpl.style
        self.fonts = style["fonts"]
        self.sizes = style["sizes_pt"]
        self.indent_chars = style.get("indent_chars", [1, 2, 3])
        self.doc = HwpxDocument.new(inherit_style=False)
        # 새 문서의 첫 문단(구역 정의 포함)을 첫 내용 문단으로 재사용
        self._first_para = self.doc.paragraphs[0]
        self._setup_page()

    # ---------- 공통 ----------
    def _setup_page(self):
        margins = self.tpl.style["page"]["margins_mm"]
        self.doc.page.set_size(width=mm(210), height=mm(297))
        self.doc.page.set_margins(left=mm(margins["left"]), right=mm(margins["right"]),
                                  top=mm(margins["top"]), bottom=mm(margins["bottom"]),
                                  header=mm(10), footer=mm(10))
        self.body_width = mm(210 - margins["left"] - margins["right"])

    def _para(self, container=None, *, align=None, before=0.0, after=2.0, page_break=False):
        if container is None:
            if self._first_para is not None:
                p, self._first_para = self._first_para, None
            else:
                p = self.doc.add_paragraph("")
        else:
            p = container.add_paragraph("")
        if align:
            p.alignment = align
        p.spacing_before_pt = before
        p.spacing_after_pt = after
        if page_break:
            p.page_break_before = True
        return p

    def _cell_para(self, cell, first: bool):
        return cell.paragraphs[0] if first else cell.add_paragraph("")

    def _run(self, p, text, *, font="body", size=None, bold=False, color=None):
        # 새 문단·셀에 기본으로 들어 있는 빈 글자 묶음(run)은 지워 서식이 첫 run 에 오도록 함
        for run in list(p.runs):
            if not run.text and not run.content_kinds:
                run.remove()
        return p.add_run(str(text), font=self.fonts.get(font, font),
                         size=size or self.sizes["level1"], bold=bold, color=color)

    def _level_size(self, level: int) -> float:
        return self.sizes[f"level{min(level, 3)}"]

    def _new_table(self, rows, cols, container=None):
        if container is None:
            self._first_para = None
            return self.doc.add_table(rows, cols)
        return container.add_table(rows, cols)

    def _boxed(self, text, *, font="title", size=None, bold=True, align="CENTER",
               edge_mm=0.7, fill=None):
        table = self._new_table(1, 1)
        table.set_width(self.body_width)
        if fill:
            table.set_borders(border_width_mm=0.12)
            table.set_shading(color=fill)
        else:
            table.set_borders(sides=["left", "right"], line_type="NONE")
            table.set_borders(sides=["top", "bottom"], border_width_mm=edge_mm)
        cell = table.cell(0, 0)
        p = cell.paragraphs[0]
        p.alignment = align
        if text:
            self._run(p, text, font=font, size=size or self.sizes["title"], bold=bold)
        return cell

    def _heading(self, label):
        p = self._para(before=10, after=4)
        self._run(p, label, font="heading", size=self.sizes["heading"], bold=True)

    def _blocks(self, blocks: list[Block], cell=None):
        unit_mm = self.sizes["level1"] * 25.4 / 72      # 1글자 폭(mm)
        first = cell is not None
        for b in blocks:
            color = PLACEHOLDER_COLOR if b.placeholder else None
            if b.kind == "table":
                self._table(b, cell)
                first = False
                continue
            p = self._cell_para(cell, first) if cell is not None else \
                self._para(before=2 if b.level == 1 else 0, after=2)
            first = False
            chars = self.indent_chars[min(b.level, len(self.indent_chars)) - 1]
            p.indent_left_mm = round(unit_mm * (chars + 1) - (3 if cell is not None else 0), 1)
            p.first_line_indent_mm = round(-unit_mm, 1)
            if b.kind == "note":
                size = self._level_size(b.level) + self.sizes.get("note_delta", -2)
                self._run(p, f"{b.bullet} {b.text}", font="note", size=size, color=color)
            elif b.kind == "source":
                p.alignment = "RIGHT"
                size = self._level_size(b.level) + self.sizes.get("note_delta", -2)
                self._run(p, b.text, font="note", size=size, color=color)
            else:
                self._run(p, f"{b.bullet} {b.text}", size=self._level_size(b.level), color=color)

    def _table(self, b: Block, cell=None):
        if b.caption:
            p = self._cell_para(cell, False) if cell is not None else self._para(before=4)
            self._run(p, f"  < {b.caption} >", font="table", size=self.sizes["table"] + 1, bold=True)
        ncols = len(b.headers or (b.rows[0] if b.rows else [""]))
        nrows = len(b.rows) + (1 if b.headers else 0)
        container = cell if cell is not None else None
        table = self._new_table(nrows, ncols, container)
        if cell is None:
            table.set_width(self.body_width)
        r0 = 0
        if b.headers:
            for j, h in enumerate(b.headers):
                table.set_cell_shading(0, j, SHADE)
                p = table.cell(0, j).paragraphs[0]
                p.alignment = "CENTER"
                self._run(p, h, font="table", size=self.sizes["table"], bold=True)
            r0 = 1
        for i, row in enumerate(b.rows):
            for j, val in enumerate(row):
                p = table.cell(r0 + i, j).paragraphs[0]
                p.alignment = "CENTER"
                if val:
                    self._run(p, val, font="table", size=self.sizes["table"])

    def _references_and_attachments(self):
        refs = self.c.get("references") or []
        if refs:
            self._para(page_break=True, after=0)
            self._boxed("참    고    자    료", size=self.sizes["heading"] + 2)
            for i, ref in enumerate(refs, 1):
                title = ref if isinstance(ref, str) else ref.get("title", "")
                p = self._para(before=12)
                self._run(p, f"참고{i}", font="heading", size=self.sizes["heading"], bold=True)
                self._run(p, f"  {title}", size=self.sizes["level1"])
                if isinstance(ref, dict) and ref.get("items"):
                    self._blocks(_items_to_blocks(self.tpl, ref["items"], 1))
        atts = self.c.get("attachments") or []
        for i, att in enumerate(atts, 1):
            p = self._para(before=12 if i == 1 else 0)
            label = "붙임" if i == 1 else "    "
            self._run(p, f"{label}  {i}. {att}", size=self.sizes["level2"])

    # ---------- 양식별 ----------
    def _render_report(self):
        m = self.meta
        head = " ".join(str(x) for x in [m.get("date"), m.get("department")] if x)
        if m.get("reporter"):
            head += f" {m['reporter']}" + (f"(☎{m['phone']})" if m.get("phone") else "")
        if head.strip():
            p = self._para(align="RIGHT")
            self._run(p, head.strip(), font="note", size=self.sizes["table"])
        self._boxed(self.c["title"])
        if self.c.get("purpose"):
            p = self._para(before=6, after=6)
            self._run(p, f" {self.c['purpose']}", size=self.sizes["level2"])
        for s in self.built.sections:
            self._heading(s.label)
            self._blocks(s.blocks)
        self._references_and_attachments()

    def _approval_table(self):
        defaults = self.tpl.raw.get("approval_defaults", {})
        ap = {**defaults, **(self.meta.get("approval") or {})}
        signers = list(ap.get("signers") or []) or [""]
        cols = len(signers) + 1
        table = self._new_table(4, cols)
        table.set_width(self.body_width)
        table.set_column_widths([1.3] + [1] * len(signers))
        small = self.sizes["table"] - 1
        for j, name in enumerate(signers, 1):
            table.set_cell_shading(0, j, SHADE)
            p = table.cell(0, j).paragraphs[0]
            p.alignment = "CENTER"
            self._run(p, name, font="table", size=small, bold=True)
        info = [
            ("문서번호", ap.get("doc_number", "")),
            ("협    조", ap.get("cooperation", "")),
            ("보존기간", f"{ap.get('retention', '')}   결재일자 {ap.get('approval_date', '')}   "
                         f"공개구분 {ap.get('disclosure', '')}"),
        ]
        for i, (k, v) in enumerate(info, 1):
            table.set_cell_shading(i, 0, SHADE)
            self._run(table.cell(i, 0).paragraphs[0], k, font="table", size=small, bold=True)
            if cols > 2:
                table.merge_cells(i, 1, i, cols - 1)
            if v:
                self._run(table.cell(i, 1).paragraphs[0], v, font="table", size=small)

    def _render_plan(self):
        m = self.meta
        subtitle = m.get("subtitle")
        self._approval_table()
        for _ in range(6):
            self._para()
        if subtitle:
            p = self._para(align="CENTER")
            self._run(p, subtitle, font="heading", size=self.sizes["subtitle"] + 2)
        self._boxed(self.c["title"], size=self.sizes["title"] + 6, edge_mm=1.0)
        for _ in range(8):
            self._para()
        for text, size in ((m.get("date"), self.sizes["heading"]),
                           (m.get("organization"), self.sizes["title"])):
            if text:
                p = self._para(align="CENTER", after=10)
                self._run(p, text, font="title", size=size, bold=True)
        # 본문 첫 장
        p = self._para(align="CENTER", page_break=True)
        if subtitle:
            self._run(p, subtitle, font="heading", size=self.sizes["subtitle"])
        self._boxed(self.c["title"])
        if self.c.get("purpose"):
            self._para(after=0)
            cell = self._boxed("", font="body", fill=LIGHT_SHADE, align="LEFT")
            self._run(cell.paragraphs[0], f"{self.tpl.bullets[0]} {self.c['purpose']}",
                      size=self.sizes["level1"])
        for s in self.built.sections:
            self._heading(s.label)
            self._blocks(s.blocks)
        self._references_and_attachments()

    def _render_proposal(self):
        title = self.c.get("title") or self.tpl.raw.get("default_title", "정책제안서")
        p = self._para(align="CENTER", after=10)
        self._run(p, title, font="title", size=self.sizes["title"] + 4, bold=True)
        if self.meta.get("proposer") or self.meta.get("date"):
            info = " ".join(str(x) for x in [self.meta.get("date"), self.meta.get("proposer")] if x)
            p = self._para(align="RIGHT")
            self._run(p, info, font="note", size=self.sizes["table"])
        table = self._new_table(len(self.built.sections), 2)
        table.set_width(self.body_width)
        table.set_column_widths([32, 138])
        for i, s in enumerate(self.built.sections):
            table.set_cell_shading(i, 0, SHADE)
            left = table.cell(i, 0)
            lp = left.paragraphs[0]
            lp.alignment = "CENTER"
            self._run(lp, s.section.title, font="heading", size=self.sizes["level2"], bold=True)
            if s.section.subtitle:
                sp = left.add_paragraph("")
                sp.alignment = "CENTER"
                self._run(sp, s.section.subtitle, font="note", size=self.sizes["table"])
            right = table.cell(i, 1)
            if len(s.blocks) == 1 and s.blocks[0].kind == "item" and s.blocks[0].level == 1 \
                    and s.section.title.startswith("사업"):
                rp = right.paragraphs[0]
                rp.alignment = "CENTER"
                self._run(rp, s.blocks[0].text, size=self.sizes["level1"], bold=True,
                          color=PLACEHOLDER_COLOR if s.blocks[0].placeholder else None)
                continue
            self._blocks(s.blocks, cell=right)
        self._references_and_attachments()

    def render(self) -> HwpxDocument:
        layout = self.tpl.layout
        if layout == "report":
            self._render_report()
        elif layout == "plan":
            self._render_plan()
        elif layout == "table":
            self._render_proposal()
        else:  # pragma: no cover - 템플릿 오류
            raise ValueError(f"알 수 없는 layout: {layout}")
        return self.doc


def render_hwpx(built: BuiltDocument, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = HwpxRenderer(built).render()
    report = doc.validate()
    if report.issues:
        raise ValueError(f"hwpx 검증 실패: {report.issues}")
    doc.save(path)
    return path
