"""build_weekly_report.py 동작 테스트 (pytest)."""

import json
import sys
from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook

SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS))

import build_weekly_report as bwr  # noqa: E402

SAMPLE = SCRIPTS / "samples" / "weekly_report_sample.json"
REF = date(2026, 12, 4)  # 금요일


@pytest.fixture
def sample():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


# --- 기간 계산 -------------------------------------------------------------

@pytest.mark.parametrize("d, start", [
    (date(2026, 11, 29), date(2026, 11, 29)),  # 일요일 → 그 주 시작
    (date(2026, 12, 4), date(2026, 11, 29)),   # 금요일
    (date(2026, 12, 5), date(2026, 11, 29)),   # 토요일 → 그 주 끝
    (date(2026, 12, 6), date(2026, 12, 6)),    # 다음 일요일 → 새 주
])
def test_week_is_sunday_to_saturday(d, start):
    p = bwr.week_of(d)
    assert p.start == start
    assert p.start.weekday() == 6 and p.end.weekday() == 5
    assert (p.end - p.start).days == 6


def test_prev_this_next_periods():
    p = bwr.compute_periods(REF)
    assert (p["prev"].start, p["prev"].end) == (date(2026, 11, 22), date(2026, 11, 28))
    assert (p["this"].start, p["this"].end) == (date(2026, 11, 29), date(2026, 12, 5))
    assert (p["next"].start, p["next"].end) == (date(2026, 12, 6), date(2026, 12, 12))


def test_period_label():
    assert bwr.week_of(REF).label() == "2026.11.29(일) ~ 12.05(토)"


# --- 매칭 ------------------------------------------------------------------

def test_matching_by_title_keyword_tag_and_item_field(sample):
    _, rows = bwr.build_workbook(sample, REF)
    by_title = {r.item.title: r for r in rows}

    startup = by_title["예비창업패키지"]
    assert [e.date for e in startup.sources["prev"]] == [date(2026, 11, 24)]  # 키워드 '예창패'
    assert len(startup.sources["this"]) == 2

    ir = by_title["투자유치 IR"]
    # 회의록의 item 필드로 명시 매칭
    assert [e.source for e in ir.sources["prev"]] == ["회의록"]
    assert ir.sources["next"][0].title == "데모데이 개최 예정"

    council = by_title["지역혁신 협의회"]
    assert council.sources["this"][0].source == "회의록"


def test_item_field_overrides_text_matching():
    item = bwr.Item("투자", "투자유치 IR", ["IR"])
    entry = bwr.Entry("회의록", REF, "IR 관련 논의", item="다른 항목")
    assert not bwr.matches(item, entry)


# --- 요약 ------------------------------------------------------------------

def test_summary_is_at_most_two_lines():
    entries = [bwr.Entry("업무일지", REF, f"업무 {i}", "내용") for i in range(4)]
    s = bwr.summarize(entries)
    lines = s.split("\n")
    assert len(lines) == 2
    assert lines[-1].endswith("외 2건")


def test_summary_single_entry_is_title_plus_first_sentence():
    e = bwr.Entry("회의록", REF, "협의회 정기회의", "첫 문장입니다. 둘째 문장입니다.")
    assert bwr.summarize([e]) == "· [회의] 협의회 정기회의\n· [회의] 첫 문장입니다."


def test_summary_without_title_uses_sentences_and_truncates():
    long = "가" * 100
    e = bwr.Entry("업무일지", REF, "", f"첫 문장입니다. {long}")
    lines = bwr.summarize([e]).split("\n")
    assert lines[0] == "· 첫 문장입니다."
    assert len(lines[1]) == bwr.SUMMARY_LINE_MAX_CHARS + 2  # "· " 접두어 포함
    assert lines[1].endswith("…")


# --- 엑셀 출력 -------------------------------------------------------------

def test_workbook_end_to_end(sample, tmp_path):
    out = tmp_path / "report.xlsx"
    assert bwr.main(["-i", str(SAMPLE), "-d", "2026-12-04", "-o", str(out)]) == 0

    wb = load_workbook(out)
    assert wb.sheetnames == ["요약정보", "주간업무보고", "템플릿"]

    ws = wb["주간업무보고"]
    rows = {ws.cell(r, 2).value: r for r in range(3, ws.max_row + 1)}
    budget = rows["예산 집행 점검"]  # Notion 기록 없음
    for col in (3, 4, 5):
        c = ws.cell(budget, col)
        assert c.value == bwr.MANUAL_INPUT
        assert c.fill.start_color.rgb.endswith("FFFF00")

    startup = rows["예비창업패키지"]
    filled = ws.cell(startup, 4)
    assert filled.value != bwr.MANUAL_INPUT
    assert filled.fill.fill_type is None
    assert len(filled.value.split("\n")) <= 2
    assert ws.cell(startup, 5).value == bwr.MANUAL_INPUT  # 차주 계획 없음

    summary = {wb["요약정보"].cell(r, 1).value: wb["요약정보"].cell(r, 2).value
               for r in range(2, wb["요약정보"].max_row + 1)}
    assert summary["기관명"] == "충북창조경제혁신센터"
    assert summary["보고 항목 수"] == 4
    assert summary["자동 작성 칸"] + summary["직접입력필요 칸"] == 12
    assert summary["금주 기간"] == "2026.11.29(일) ~ 12.05(토)"
