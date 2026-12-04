import copy
from pathlib import Path

import pytest
from docx import Document

from gongmun import TemplateError, build, generate, list_forms, load_content, load_template, to_text
from gongmun.__main__ import main

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = sorted((ROOT / "examples").glob("*.yaml"))


def all_text(path: Path) -> str:
    doc = Document(path)
    parts = [p.text for p in doc.paragraphs]

    def walk(tables):
        for t in tables:
            for row in t.rows:
                for cell in row.cells:
                    parts.extend(p.text for p in cell.paragraphs)
                    walk(cell.tables)

    walk(doc.tables)
    return "\n".join(parts)


# ---------- 템플릿 ----------

def test_all_forms_and_types_load():
    forms = list_forms()
    assert set(forms) == {"report", "plan", "proposal"}
    assert len(forms["report"]) == 11
    assert len(forms["plan"]) == 5
    assert len(forms["proposal"]) == 1
    for form, types in forms.items():
        for type_ in types:
            tpl = load_template(form, type_)
            assert tpl.sections, f"{form}/{type_}"
            keys = [s.key for s in tpl.sections]
            assert len(keys) == len(set(keys)), f"{form}/{type_} 섹션 제목 중복"


def test_bullet_hierarchy_per_form():
    assert load_template("report", "policy").bullets[:3] == ["○", "-", "·"]
    assert load_template("plan", "event").bullets[:3] == ["❍", "-", "·"]
    assert load_template("proposal").bullets[:3] == ["○", "-", "·"]


@pytest.mark.parametrize("form,type_,expected", [
    ("report", "policy", "□ 보고개요"),
    ("plan", "business_trip", "Ⅰ. 출장개요"),
    ("proposal", "default", "사업(정책)명"),
])
def test_section_labels(form, type_, expected):
    built = build({"form": form, "type": type_, "title": "제목"}, skeleton=True)
    assert built.sections[0].label == expected


def test_unknown_form_and_type():
    with pytest.raises(TemplateError, match="알 수 없는 양식"):
        load_template("memo")
    with pytest.raises(TemplateError, match="유형이 없습니다"):
        load_template("report", "nope")


# ---------- 입력 검증 ----------

BASE = {"form": "report", "type": "review", "title": "검토 보고"}


def test_unknown_section_rejected():
    with pytest.raises(TemplateError, match="없는 섹션"):
        build({**BASE, "sections": {"엉뚱한섹션": ["x"]}})


def test_section_key_ignores_spacing():
    built = build({**BASE, "sections": {"검토 개요": ["배경"]}})
    assert built.sections[0].section.title == "검토개요"


def test_missing_title_rejected():
    with pytest.raises(TemplateError, match="title"):
        build({"form": "report", "type": "review"})


def test_table_column_mismatch_rejected():
    bad = {**BASE, "sections": {"검토결과": [{"table": {"headers": ["a", "b"], "rows": [["1"]]}}]}}
    with pytest.raises(TemplateError, match="열 개수"):
        build(bad)


def test_too_deep_rejected():
    deep = {**BASE, "sections": {"검토결과": [{"a": [{"b": [{"c": [{"d": [{"e": ["f"]}]}]}]}]}]}}
    with pytest.raises(TemplateError, match="깊이"):
        build(deep)


# ---------- 블록 변환 ----------

def test_nested_items_get_level_bullets():
    content = {**BASE, "sections": {"검토내용 본문": [
        {"상위": ["중간", {"중간2": ["하위"]}]},
        {"note": "참고"},
        "※ 별표로 시작하는 참고",
    ]}}
    blocks = build(content).sections[0].blocks
    assert [(b.kind, b.level, b.bullet, b.text) for b in blocks] == [
        ("item", 1, "○", "상위"),
        ("item", 2, "-", "중간"),
        ("item", 2, "-", "중간2"),
        ("item", 3, "·", "하위"),
        ("note", 1, "※", "참고"),
        ("note", 1, "※", "별표로 시작하는 참고"),
    ]


def test_sections_follow_template_order_and_skip_empty():
    content = {**BASE, "sections": {"건의사항 등": ["건의"], "검토개요": ["배경"]}}
    built = build(content)
    assert [s.section.title for s in built.sections] == ["검토개요", "건의사항 등"]
    assert len(built.warnings) == 2


def test_skeleton_fills_guides():
    built = build({"form": "plan", "type": "business_trip", "title": "출장계획"}, skeleton=True)
    assert all(s.placeholder for s in built.sections)
    detail = next(s for s in built.sections if s.section.title == "세부계획")
    assert [b.caption for b in detail.blocks if b.kind == "table"] == ["출장명단", "세부일정", "담당임무"]


def test_to_text_preview():
    text = to_text(build(load_content(ROOT / "examples" / "report_policy.yaml")))
    assert text.splitlines()[0] == "2026. 12. 4.(금) 디지털정책팀 홍길동(☎1234)"
    assert "□ 정책수단과 대안" in text
    assert "  - 보고서 11종, 계획서 5종, 정책제안서 1종 우선 적용" in text


# ---------- docx 생성 ----------

@pytest.mark.parametrize("example", EXAMPLES, ids=lambda p: p.stem)
def test_examples_generate_docx(example, tmp_path):
    out = tmp_path / f"{example.stem}.docx"
    built = generate(example, out)
    assert out.exists() and out.stat().st_size > 5000
    text = all_text(out)
    for section in built.sections:
        assert section.label in text
    content = load_content(example)
    if content.get("title"):
        assert content["title"] in text


def test_report_docx_structure(tmp_path):
    out = tmp_path / "r.docx"
    generate(ROOT / "examples" / "report_policy.yaml", out)
    text = all_text(out)
    assert "○ 부서별로 서로 다른 보고서 서식을 사용하여 결재 과정에서 반복 수정이 발생" in text
    assert "- 표준 양식이 한글(HWP) 파일로만 배포되어 재사용이 불편" in text
    assert "※ 수치는 시범 부서 자체 조사 결과(2026. 11.)" in text
    assert "붙임  1. 공문서 자동 생성 시범 운영 계획(안) 1부." in text
    doc = Document(out)
    run = next(r for p in doc.paragraphs for r in p.runs if r.text.startswith("□"))
    assert run.font.name == "휴먼명조"


def test_plan_docx_has_approval_cover_and_references(tmp_path):
    out = tmp_path / "p.docx"
    generate(ROOT / "examples" / "plan_business_trip.yaml", out)
    text = all_text(out)
    for word in ["문서번호", "경영관리실-1234", "센터장", "- 지역 창업생태계 협력 강화를 위한 -",
                 "○○창조경제혁신센터", "참    고    자    료", "참고1", "Ⅱ. 출장목적", "❍ 지역 간 공동 프로그램 협력 방안 협의"]:
        assert word in text
    assert "< 세부일정 >" in text


def test_proposal_docx_is_two_column_table(tmp_path):
    out = tmp_path / "pr.docx"
    generate(ROOT / "examples" / "proposal_default.yaml", out)
    table = Document(out).tables[0]
    assert len(table.columns) == 2
    labels = [row.cells[0].paragraphs[0].text for row in table.rows]
    assert labels == [s.title for s in load_template("proposal").sections]
    assert "자료 : 임다희(2021)" in all_text(out)


def test_input_not_mutated(tmp_path):
    content = load_content(ROOT / "examples" / "report_policy.yaml")
    snapshot = copy.deepcopy(content)
    generate(content, tmp_path / "x.docx")
    assert content == snapshot


# ---------- CLI ----------

def test_cli_list(capsys):
    assert main(["list"]) == 0
    assert "overseas_trip" in capsys.readouterr().out


def test_cli_generate_and_skeleton(tmp_path, capsys):
    out = tmp_path / "a.docx"
    assert main(["generate", str(ROOT / "examples" / "proposal_default.yaml"), "-o", str(out)]) == 0
    assert out.exists()
    sk = tmp_path / "s.docx"
    assert main(["skeleton", "report", "survey", "-o", str(sk)]) == 0
    assert "□ 조사결과 분석 평가" in all_text(sk)


def test_cli_reports_errors(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("form: report\ntype: policy\ntitle: t\nsections:\n  없음: [x]\n", encoding="utf-8")
    assert main(["generate", str(bad), "-o", str(tmp_path / "o.docx")]) == 2
    assert "없는 섹션" in capsys.readouterr().err


# ---------- hwpx 생성 ----------

from hwpx.document import HwpxDocument  # noqa: E402

from gongmun import output_format  # noqa: E402


def hwpx_text(path: Path) -> str:
    return HwpxDocument.open(path).text.plain()


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda p: p.stem)
def test_examples_generate_valid_hwpx(example, tmp_path):
    out = tmp_path / f"{example.stem}.hwpx"
    built = generate(example, out)
    doc = HwpxDocument.open(out)
    assert not doc.validate().issues
    text = doc.text.plain()
    for section in built.sections:
        assert section.label in text
    content = load_content(example)
    if content.get("title"):
        assert content["title"] in text


def test_hwpx_report_content_and_fonts(tmp_path):
    out = tmp_path / "r.hwpx"
    generate(ROOT / "examples" / "report_policy.yaml", out)
    doc = HwpxDocument.open(out)
    text = doc.text.plain()
    assert "2026. 12. 4.(금) 디지털정책팀 홍길동(☎1234)" in text
    assert "○ 부서별로 서로 다른 보고서 서식을 사용하여 결재 과정에서 반복 수정이 발생" in text
    assert "※ 수치는 시범 부서 자체 조사 결과(2026. 11.)" in text
    assert "시범 운영\t'27. 1월\t정책기획팀 등 3개 부서" in text
    heading = next(p for p in doc.paragraphs if p.text.startswith("□ 보고개요"))
    run = heading.runs[0]
    assert run.font == "휴먼명조" and run.bold and run.size == 16
    margins = doc.page.margins()
    assert abs(margins.left - round(20 * 7200 / 25.4)) <= 1


def test_hwpx_plan_and_proposal_layout(tmp_path):
    plan = tmp_path / "p.hwpx"
    generate(ROOT / "examples" / "plan_business_trip.yaml", plan)
    text = hwpx_text(plan)
    for word in ["문서번호", "경영관리실-1234", "센터장", "○○창조경제혁신센터",
                 "참    고    자    료", "Ⅲ. 세부계획", "  < 세부일정 >"]:
        assert word in text
    assert any(p.page_break_before for p in HwpxDocument.open(plan).paragraphs)

    prop = tmp_path / "pr.hwpx"
    generate(ROOT / "examples" / "proposal_default.yaml", prop)
    table = HwpxDocument.open(prop).tables[0]
    assert table.column_count == 2
    labels = [table.cell(i, 0).paragraphs[0].text for i in range(table.row_count)]
    assert labels == [s.title for s in load_template("proposal").sections]


def test_output_format_selection():
    assert output_format("a.hwpx") == "hwpx"
    assert output_format("a.DOCX") == "docx"
    assert output_format("noext") == "hwpx"
    assert output_format("a.docx", "hwpx") == "hwpx"
    with pytest.raises(TemplateError, match="출력 형식"):
        output_format("a.pdf")


def test_cli_hwpx_skeleton(tmp_path):
    out = tmp_path / "s.hwpx"
    assert main(["skeleton", "plan", "contest", "-o", str(out)]) == 0
    assert "Ⅳ. 공모절차" in hwpx_text(out)
    forced = tmp_path / "forced.docx"
    assert main(["generate", str(ROOT / "examples" / "report_policy.yaml"), "-o", str(forced), "-f", "docx"]) == 0
    assert "□ 보고개요" in all_text(forced)
