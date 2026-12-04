"""양식 템플릿(YAML) 로딩과 입력 내용 검증."""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

TEMPLATE_DIR = Path(__file__).parent / "templates"
FORMS = ("report", "plan", "proposal")
RESERVED_ITEM_KEYS = ("table", "note", "source")


class TemplateError(ValueError):
    """양식 또는 입력 내용이 규칙에 맞지 않을 때 발생."""


def normalize_key(text: str) -> str:
    """섹션 제목 비교용 정규화: 공백 제거, 가운뎃점 통일."""
    return re.sub(r"\s+", "", str(text)).replace("ㆍ", "·").replace("‧", "·")


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise TemplateError(f"{path}: 최상위는 매핑이어야 합니다")
    return data


@dataclass
class Section:
    title: str
    guide: list[str] = field(default_factory=list)
    subtitle: str | None = None
    tables: list[dict] = field(default_factory=list)

    @property
    def key(self) -> str:
        return normalize_key(self.title)


@dataclass
class FormTemplate:
    form: str
    type: str
    name: str
    type_name: str
    layout: str
    numbering: str
    heading_bullet: str
    style: dict
    sections: list[Section]
    raw: dict
    type_raw: dict

    @property
    def bullets(self) -> list[str]:
        return list(self.style["bullets"]["levels"])

    def section_by_key(self, key: str) -> Section | None:
        norm = normalize_key(key)
        for section in self.sections:
            if section.key == norm:
                return section
        return None


def list_forms() -> dict[str, dict[str, str]]:
    """{form: {type: 표시이름}}"""
    out: dict[str, dict[str, str]] = {}
    for form in FORMS:
        raw = load_yaml(TEMPLATE_DIR / f"{form}.yaml")
        out[form] = {k: v.get("name", k) for k, v in raw["types"].items()}
    return out


def load_template(form: str, type_: str | None = None) -> FormTemplate:
    if form not in FORMS:
        raise TemplateError(f"알 수 없는 양식 '{form}'. 사용 가능: {', '.join(FORMS)}")
    common = load_yaml(TEMPLATE_DIR / "common.yaml")
    raw = load_yaml(TEMPLATE_DIR / f"{form}.yaml")
    types = raw.get("types") or {}
    if type_ is None:
        type_ = next(iter(types))
    if type_ not in types:
        raise TemplateError(
            f"'{form}' 양식에 '{type_}' 유형이 없습니다. 사용 가능: {', '.join(types)}"
        )
    type_raw = types[type_]
    style = _deep_merge(common, {"bullets": raw.get("bullets", {})})
    sections = [
        Section(
            title=s["title"],
            guide=list(s.get("guide") or []),
            subtitle=s.get("subtitle"),
            tables=list(s.get("tables") or []),
        )
        for s in type_raw.get("sections", [])
    ]
    if not sections:
        raise TemplateError(f"{form}/{type_}: 섹션이 정의되지 않았습니다")
    return FormTemplate(
        form=form,
        type=type_,
        name=raw.get("name", form),
        type_name=type_raw.get("name", type_),
        layout=raw.get("layout", form),
        numbering=raw.get("numbering", "none"),
        heading_bullet=raw.get("heading_bullet", ""),
        style=style,
        sections=sections,
        raw=raw,
        type_raw=type_raw,
    )


def _validate_items(items: Any, where: str, depth: int = 0) -> None:
    if items is None:
        return
    if isinstance(items, (str, int, float)):
        return
    if not isinstance(items, list):
        raise TemplateError(f"{where}: 항목은 문자열 또는 목록이어야 합니다")
    if depth > 3:
        raise TemplateError(f"{where}: 항목 깊이는 최대 4단계(○ - · 이하)까지입니다")
    for i, item in enumerate(items):
        loc = f"{where}[{i}]"
        if isinstance(item, (str, int, float)):
            continue
        if not isinstance(item, dict) or len(item) != 1:
            raise TemplateError(
                f"{loc}: 항목은 문자열이거나 '상위항목: [하위항목…]' 형태의 키 하나짜리 매핑이어야 합니다"
            )
        (key, value), = item.items()
        if key == "table":
            if not isinstance(value, dict) or "rows" not in value:
                raise TemplateError(f"{loc}: table 에는 rows 가 필요합니다")
            headers = value.get("headers")
            for r, row in enumerate(value["rows"]):
                if not isinstance(row, list):
                    raise TemplateError(f"{loc}.rows[{r}]: 행은 목록이어야 합니다")
                if headers and len(row) != len(headers):
                    raise TemplateError(
                        f"{loc}.rows[{r}]: 열 개수({len(row)})가 headers({len(headers)})와 다릅니다"
                    )
        elif key in ("note", "source"):
            if not isinstance(value, (str, int, float)):
                raise TemplateError(f"{loc}: {key} 값은 문자열이어야 합니다")
        else:
            _validate_items(value, f"{loc}.{key}", depth + 1)


def validate_content(content: dict) -> FormTemplate:
    """입력 내용을 검증하고 해당 양식 템플릿을 돌려준다."""
    if not isinstance(content, dict):
        raise TemplateError("입력 내용의 최상위는 매핑이어야 합니다")
    form = content.get("form")
    if not form:
        raise TemplateError("'form' 값(report | plan | proposal)이 필요합니다")
    tpl = load_template(form, content.get("type"))
    if not content.get("title") and tpl.form != "proposal":
        raise TemplateError("'title' 값이 필요합니다")
    sections = content.get("sections") or {}
    if not isinstance(sections, dict):
        raise TemplateError("'sections' 는 '섹션제목: 항목목록' 형태의 매핑이어야 합니다")
    allowed = [s.title for s in tpl.sections]
    for key, items in sections.items():
        if tpl.section_by_key(key) is None:
            raise TemplateError(
                f"'{tpl.type_name}'에 없는 섹션 '{key}'. 사용 가능: {', '.join(allowed)}"
            )
        _validate_items(items, f"sections.{key}")
    for key in ("references", "attachments"):
        val = content.get(key)
        if val is not None and not isinstance(val, list):
            raise TemplateError(f"'{key}' 는 목록이어야 합니다")
    return tpl
