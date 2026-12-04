"""공공기관 공문서 표준 양식 자동 생성기.

사용 예:
    from gongmun import generate
    generate("examples/report_policy.yaml", "out/정책보고서.hwpx")   # 한글 문서
    generate("examples/report_policy.yaml", "out/정책보고서.docx")   # Word 문서
"""
from __future__ import annotations

from pathlib import Path

import yaml

from .builder import BuiltDocument, build, to_text
from .docx_renderer import render_docx
from .hwpx_renderer import render_hwpx
from .templates import TemplateError, list_forms, load_template, validate_content

__all__ = [
    "BuiltDocument", "TemplateError", "build", "generate", "output_format", "list_forms",
    "load_content", "load_template", "render_docx", "render_hwpx", "to_text", "validate_content",
]


def load_content(path: str | Path) -> dict:
    """YAML 또는 JSON 입력 파일을 읽는다 (JSON 은 YAML 의 부분집합)."""
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise TemplateError(f"{path}: 최상위는 매핑이어야 합니다")
    return data


RENDERERS = {"hwpx": render_hwpx, "docx": render_docx}


def output_format(output: str | Path, fmt: str | None = None) -> str:
    """출력 형식 결정: 명시값 > 파일 확장자 > 기본값(hwpx)."""
    fmt = (fmt or Path(output).suffix.lstrip(".") or "hwpx").lower()
    if fmt not in RENDERERS:
        raise TemplateError(f"지원하지 않는 출력 형식 '{fmt}'. 사용 가능: hwpx, docx")
    return fmt


def generate(content: dict | str | Path, output: str | Path, skeleton: bool = False,
             fmt: str | None = None) -> BuiltDocument:
    """입력 내용(dict 또는 파일 경로)으로 hwpx 또는 docx 문서를 생성한다.

    형식은 fmt 인자 또는 output 확장자(.hwpx / .docx)로 정하며, 기본값은 hwpx.
    """
    if not isinstance(content, dict):
        content = load_content(content)
    built = build(content, skeleton=skeleton)
    RENDERERS[output_format(output, fmt)](built, output)
    return built
