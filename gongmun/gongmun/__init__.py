"""공공기관 공문서 표준 양식 자동 생성기.

사용 예:
    from gongmun import generate
    generate("examples/report_policy.yaml", "out/정책보고서.docx")
"""
from __future__ import annotations

from pathlib import Path

import yaml

from .builder import BuiltDocument, build, to_text
from .docx_renderer import render_docx
from .templates import TemplateError, list_forms, load_template, validate_content

__all__ = [
    "BuiltDocument", "TemplateError", "build", "generate", "list_forms",
    "load_content", "load_template", "render_docx", "to_text", "validate_content",
]


def load_content(path: str | Path) -> dict:
    """YAML 또는 JSON 입력 파일을 읽는다 (JSON 은 YAML 의 부분집합)."""
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise TemplateError(f"{path}: 최상위는 매핑이어야 합니다")
    return data


def generate(content: dict | str | Path, output: str | Path, skeleton: bool = False) -> BuiltDocument:
    """입력 내용(dict 또는 파일 경로)으로 docx 문서를 생성한다."""
    if not isinstance(content, dict):
        content = load_content(content)
    built = build(content, skeleton=skeleton)
    render_docx(built, output)
    return built
