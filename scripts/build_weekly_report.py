#!/usr/bin/env python3
"""
주간업무보고 엑셀 생성기 (충북창조경제혁신센터 양식)

Notion 업무일지·회의록을 JSON으로 내보낸 데이터를 읽어
'요약정보 / 주간업무보고 / 템플릿' 3개 시트로 된 .xlsx 파일을 만듭니다.

- 기간: 일요일~토요일을 한 주로 보고, 기준일이 속한 주를 '금주',
  그 앞뒤 주를 '전주'/'차주'로 계산합니다.
- 매칭: 보고 항목(items)마다 해당 기간의 업무일지·회의록 중
  item 필드가 같거나, 제목/본문/태그에 항목명 또는 키워드가 들어간 것을 모읍니다.
- 요약: 매칭된 내용을 최대 2줄로 요약합니다.
- 매칭 결과가 없으면 셀을 노란색으로 칠하고 '직접입력필요'를 적습니다.

사용법:
    python scripts/build_weekly_report.py --input data.json \
        --date 2026-12-04 --output 주간업무보고.xlsx
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

MANUAL_INPUT = "직접입력필요"
SUMMARY_MAX_LINES = 2
SUMMARY_LINE_MAX_CHARS = 60

YELLOW_FILL = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")
HEADER_FILL = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
THIN = Side(style="thin", color="808080")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)

PERIOD_KEYS = ("prev", "this", "next")
PERIOD_LABELS = {"prev": "전주 실적", "this": "금주 실적", "next": "차주 계획"}
WEEKDAY_KO = "월화수목금토일"


# ---------------------------------------------------------------------------
# 기간 계산
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Period:
    start: date  # 일요일
    end: date    # 토요일

    def contains(self, d: date) -> bool:
        return self.start <= d <= self.end

    def label(self) -> str:
        def fmt(d: date) -> str:
            return f"{d.month:02d}.{d.day:02d}({WEEKDAY_KO[d.weekday()]})"
        return f"{self.start.year}.{fmt(self.start)} ~ {fmt(self.end)}"


def week_of(d: date) -> Period:
    """d가 속한 일~토 주를 반환합니다."""
    # date.weekday(): 월=0 ... 일=6  →  일요일로부터 지난 일수
    days_since_sunday = (d.weekday() + 1) % 7
    start = d - timedelta(days=days_since_sunday)
    return Period(start, start + timedelta(days=6))


def compute_periods(ref: date) -> dict[str, Period]:
    this = week_of(ref)
    return {
        "prev": Period(this.start - timedelta(days=7), this.end - timedelta(days=7)),
        "this": this,
        "next": Period(this.start + timedelta(days=7), this.end + timedelta(days=7)),
    }


# ---------------------------------------------------------------------------
# 데이터 모델
# ---------------------------------------------------------------------------

@dataclass
class Entry:
    source: str  # "업무일지" | "회의록"
    date: date
    title: str
    content: str = ""
    tags: list[str] = field(default_factory=list)
    item: str | None = None


@dataclass
class Item:
    category: str
    title: str
    keywords: list[str] = field(default_factory=list)
    note: str = ""


def _parse_date(value: str) -> date:
    return datetime.strptime(value[:10], "%Y-%m-%d").date()


def load_entries(raw: Iterable[dict], source: str) -> list[Entry]:
    entries = []
    for r in raw or []:
        if not r.get("date"):
            continue
        entries.append(Entry(
            source=source,
            date=_parse_date(r["date"]),
            title=(r.get("title") or "").strip(),
            content=(r.get("content") or "").strip(),
            tags=list(r.get("tags") or []),
            item=r.get("item"),
        ))
    return entries


def load_items(raw: Iterable[dict]) -> list[Item]:
    return [
        Item(
            category=r.get("category", ""),
            title=r["title"],
            keywords=list(r.get("keywords") or []),
            note=r.get("note", ""),
        )
        for r in raw
    ]


# ---------------------------------------------------------------------------
# 매칭 & 요약
# ---------------------------------------------------------------------------

def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "").lower()


def matches(item: Item, entry: Entry) -> bool:
    if entry.item:
        return _norm(entry.item) == _norm(item.title)
    haystack = _norm(" ".join([entry.title, entry.content, " ".join(entry.tags)]))
    needles = [item.title, *item.keywords]
    return any(_norm(n) and _norm(n) in haystack for n in needles)


def match_entries(item: Item, entries: list[Entry], period: Period) -> list[Entry]:
    found = [e for e in entries if period.contains(e.date) and matches(item, e)]
    return sorted(found, key=lambda e: (e.date, e.source))


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?。])\s+|\n+", text or "")
    return [p.strip(" -•·\t") for p in parts if p.strip(" -•·\t")]


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def summarize(entries: list[Entry],
              max_lines: int = SUMMARY_MAX_LINES,
              max_chars: int = SUMMARY_LINE_MAX_CHARS) -> str:
    """매칭된 항목들을 최대 max_lines 줄로 요약합니다.

    항목이 여러 개면 항목당 한 줄(제목 위주), 하나뿐이면 제목 + 본문 첫 문장입니다.
    """
    if not entries:
        return ""
    lines: list[str] = []
    if len(entries) == 1:
        e = entries[0]
        prefix = "[회의] " if e.source == "회의록" else ""
        # 제목 한 줄 + 본문 첫 문장 (제목이 없으면 본문 문장으로만)
        candidates = [s for s in [e.title, *_sentences(e.content)] if s]
        for c in candidates[:max_lines]:
            lines.append(prefix + c)
    else:
        for e in entries[:max_lines]:
            prefix = "[회의] " if e.source == "회의록" else ""
            text = e.title or (_sentences(e.content) or [""])[0]
            lines.append(f"{prefix}{text}")
        extra = len(entries) - max_lines
        if extra > 0:
            lines[-1] = f"{lines[-1]} 외 {extra}건"
    return "\n".join("· " + _truncate(l, max_chars) for l in lines)


@dataclass
class ReportRow:
    item: Item
    cells: dict[str, str]          # period key → 요약 or MANUAL_INPUT
    sources: dict[str, list[Entry]]

    def needs_input(self, key: str) -> bool:
        return self.cells[key] == MANUAL_INPUT


def build_rows(items: list[Item], entries: list[Entry],
               periods: dict[str, Period]) -> list[ReportRow]:
    rows = []
    for item in items:
        cells, sources = {}, {}
        for key in PERIOD_KEYS:
            found = match_entries(item, entries, periods[key])
            sources[key] = found
            cells[key] = summarize(found) or MANUAL_INPUT
        rows.append(ReportRow(item, cells, sources))
    return rows


# ---------------------------------------------------------------------------
# 엑셀 작성
# ---------------------------------------------------------------------------

def _header(ws, row: int, headers: list[str]) -> None:
    for col, h in enumerate(headers, start=1):
        c = ws.cell(row=row, column=col, value=h)
        c.font = Font(bold=True)
        c.fill = HEADER_FILL
        c.alignment = CENTER
        c.border = BORDER


def _widths(ws, widths: list[int]) -> None:
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def write_summary_sheet(ws, meta: dict, periods: dict[str, Period],
                        rows: list[ReportRow], ref: date) -> None:
    ws.title = "요약정보"
    total_cells = len(rows) * len(PERIOD_KEYS)
    manual = sum(r.needs_input(k) for r in rows for k in PERIOD_KEYS)
    info = [
        ("기관명", meta.get("organization", "충북창조경제혁신센터")),
        ("부서", meta.get("department", "")),
        ("작성자", meta.get("author", "")),
        ("기준일", ref.isoformat()),
        ("전주 기간", periods["prev"].label()),
        ("금주 기간", periods["this"].label()),
        ("차주 기간", periods["next"].label()),
        ("보고 항목 수", len(rows)),
        ("자동 작성 칸", total_cells - manual),
        ("직접입력필요 칸", manual),
    ]
    _header(ws, 1, ["구분", "내용"])
    for i, (k, v) in enumerate(info, start=2):
        ws.cell(row=i, column=1, value=k).border = BORDER
        c = ws.cell(row=i, column=2, value=v)
        c.border = BORDER
        if k == "직접입력필요 칸" and manual:
            c.fill = YELLOW_FILL
    _widths(ws, [18, 50])


def write_report_sheet(ws, meta: dict, periods: dict[str, Period],
                       rows: list[ReportRow]) -> None:
    ws.title = "주간업무보고"
    title = f"{meta.get('organization', '충북창조경제혁신센터')} 주간업무보고"
    ws.cell(row=1, column=1, value=title).font = Font(bold=True, size=14)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=6)
    ws.cell(row=1, column=1).alignment = CENTER
    headers = ["구분", "업무항목"] + [
        f"{PERIOD_LABELS[k]}\n{periods[k].label()}" for k in PERIOD_KEYS
    ] + ["비고"]
    _header(ws, 2, headers)
    ws.row_dimensions[2].height = 32
    for r, row in enumerate(rows, start=3):
        values = [row.item.category, row.item.title,
                  *(row.cells[k] for k in PERIOD_KEYS), row.item.note]
        for col, v in enumerate(values, start=1):
            c = ws.cell(row=r, column=col, value=v)
            c.alignment = WRAP
            c.border = BORDER
        for i, k in enumerate(PERIOD_KEYS):
            if row.needs_input(k):
                ws.cell(row=r, column=3 + i).fill = YELLOW_FILL
        ws.row_dimensions[r].height = 36
    _widths(ws, [12, 24, 40, 40, 40, 16])
    ws.freeze_panes = "C3"


def write_template_sheet(ws, periods: dict[str, Period]) -> None:
    ws.title = "템플릿"
    ws.cell(row=1, column=1, value="주간업무보고 작성 템플릿 (직접 작성용)").font = Font(bold=True, size=12)
    headers = ["구분", "업무항목"] + [PERIOD_LABELS[k] for k in PERIOD_KEYS] + ["비고"]
    _header(ws, 2, headers)
    for r in range(3, 13):
        for col in range(1, len(headers) + 1):
            c = ws.cell(row=r, column=col)
            c.border = BORDER
            c.alignment = WRAP
    guide_row = 14
    guides = [
        "작성 요령",
        "· 한 칸은 2줄 이내로 요약합니다.",
        f"· 기간: 일~토 기준 (금주 {periods['this'].label()})",
        f"· 노란색 칸('{MANUAL_INPUT}')은 Notion 기록이 없어 직접 채워야 하는 칸입니다.",
    ]
    for i, g in enumerate(guides):
        ws.cell(row=guide_row + i, column=1, value=g).font = Font(bold=(i == 0))
    _widths(ws, [12, 24, 40, 40, 40, 16])


def build_workbook(data: dict, ref: date) -> tuple[Workbook, list[ReportRow]]:
    periods = compute_periods(ref)
    items = load_items(data.get("items", []))
    entries = load_entries(data.get("worklogs"), "업무일지") + \
        load_entries(data.get("meetings"), "회의록")
    rows = build_rows(items, entries, periods)
    meta = data.get("meta", {})

    wb = Workbook()
    write_summary_sheet(wb.active, meta, periods, rows, ref)
    write_report_sheet(wb.create_sheet(), meta, periods, rows)
    write_template_sheet(wb.create_sheet(), periods)
    return wb, rows


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="주간업무보고 엑셀 생성")
    p.add_argument("--input", "-i", required=True, help="Notion 업무일지·회의록 JSON 파일")
    p.add_argument("--date", "-d", help="기준일 YYYY-MM-DD (기본: 오늘)")
    p.add_argument("--output", "-o", help="출력 .xlsx 경로 (기본: 주간업무보고_<금주시작일>.xlsx)")
    args = p.parse_args(argv)

    ref = _parse_date(args.date) if args.date else date.today()
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    wb, rows = build_workbook(data, ref)

    start = week_of(ref).start
    out = Path(args.output or f"주간업무보고_{start:%Y%m%d}.xlsx")
    wb.save(out)
    manual = sum(r.needs_input(k) for r in rows for k in PERIOD_KEYS)
    print(f"저장: {out}  (항목 {len(rows)}개, 직접입력필요 {manual}칸)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
