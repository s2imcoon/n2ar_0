"""입력 내용을 양식 규칙에 따라 렌더링 독립적인 블록 목록으로 변환."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .templates import FormTemplate, Section, normalize_key, validate_content

ROMAN = ["Ⅰ", "Ⅱ", "Ⅲ", "Ⅳ", "Ⅴ", "Ⅵ", "Ⅶ", "Ⅷ", "Ⅸ", "Ⅹ", "Ⅺ", "Ⅻ"]


@dataclass
class Block:
    kind: str                 # item | note | source | table
    text: str = ""
    level: int = 1            # 1 = ○, 2 = -, 3 = ·, 4 = · (추가 들여쓰기)
    bullet: str = ""
    headers: list[str] | None = None
    rows: list[list[str]] = field(default_factory=list)
    caption: str | None = None
    placeholder: bool = False


@dataclass
class BuiltSection:
    section: Section
    label: str                # "Ⅰ. 출장개요" / "□ 보고개요" / "배경 및 필요성"
    blocks: list[Block]
    placeholder: bool = False


@dataclass
class BuiltDocument:
    template: FormTemplate
    content: dict
    sections: list[BuiltSection]
    warnings: list[str] = field(default_factory=list)


def _bullet(tpl: FormTemplate, level: int) -> str:
    levels = tpl.bullets
    return levels[min(level, len(levels)) - 1]


def _items_to_blocks(tpl: FormTemplate, items: Any, level: int, placeholder=False) -> list[Block]:
    if items is None:
        return []
    if not isinstance(items, list):
        items = [items]
    blocks: list[Block] = []
    for item in items:
        if isinstance(item, dict):
            (key, value), = item.items()
            if key == "table":
                blocks.append(Block(
                    kind="table",
                    headers=[str(h) for h in value.get("headers") or []] or None,
                    rows=[[("" if c is None else str(c)) for c in row] for row in value["rows"]],
                    caption=value.get("caption"),
                    level=level,
                    placeholder=placeholder,
                ))
            elif key == "note":
                blocks.append(Block(kind="note", text=str(value), level=level,
                                    bullet=tpl.style["bullets"]["note"], placeholder=placeholder))
            elif key == "source":
                blocks.append(Block(kind="source", text=f"자료 : {value}", level=level,
                                    placeholder=placeholder))
            else:
                blocks.append(Block(kind="item", text=str(key), level=level,
                                    bullet=_bullet(tpl, level), placeholder=placeholder))
                blocks.extend(_items_to_blocks(tpl, value, level + 1, placeholder))
        else:
            text = str(item)
            note_mark = tpl.style["bullets"]["note"]
            if text.startswith(note_mark):
                blocks.append(Block(kind="note", text=text.lstrip(note_mark).strip(), level=level,
                                    bullet=note_mark, placeholder=placeholder))
            else:
                blocks.append(Block(kind="item", text=text, level=level,
                                    bullet=_bullet(tpl, level), placeholder=placeholder))
    return blocks


def _skeleton_blocks(tpl: FormTemplate, section: Section) -> list[Block]:
    blocks: list[Block] = []
    for table in section.tables:
        headers = [str(h) for h in table.get("headers", [])]
        blocks.append(Block(kind="table", headers=headers, rows=[[""] * len(headers)],
                            caption=table.get("caption"), placeholder=True))
    blocks.extend(_items_to_blocks(tpl, section.guide, 1, placeholder=True))
    return blocks


def section_label(tpl: FormTemplate, index: int, section: Section) -> str:
    if tpl.numbering == "roman":
        return f"{ROMAN[index]}. {section.title}"
    if tpl.heading_bullet:
        return f"{tpl.heading_bullet} {section.title}"
    return section.title


def build(content: dict, skeleton: bool = False) -> BuiltDocument:
    """입력 내용 → BuiltDocument.

    skeleton=True 이면 내용이 비어 있는 섹션도 양식의 작성 안내(guide)로 채운다.
    섹션 순서는 항상 양식(템플릿)의 순서를 따른다.
    """
    tpl = validate_content(content)
    given = {normalize_key(k): v for k, v in (content.get("sections") or {}).items()}
    built: list[BuiltSection] = []
    warnings: list[str] = []
    for section in tpl.sections:
        if section.key in given and given[section.key] not in (None, [], ""):
            blocks = _items_to_blocks(tpl, given[section.key], 1)
            is_placeholder = False
        elif skeleton:
            blocks = _skeleton_blocks(tpl, section)
            is_placeholder = True
        else:
            warnings.append(f"'{section.title}' 섹션 내용이 없어 생략했습니다")
            continue
        built.append(BuiltSection(section=section, label="", blocks=blocks,
                                  placeholder=is_placeholder))
    for i, b in enumerate(built):
        b.label = section_label(tpl, i, b.section)
    return BuiltDocument(template=tpl, content=content, sections=built, warnings=warnings)


def to_text(doc: BuiltDocument) -> str:
    """미리보기·검수용 평문 렌더링 (한글 문서에 붙여넣기에도 사용 가능)."""
    tpl, c = doc.template, doc.content
    meta = c.get("meta") or {}
    lines: list[str] = []
    if tpl.layout == "report":
        head = " ".join(str(x) for x in [meta.get("date"), meta.get("department")] if x)
        reporter = meta.get("reporter")
        if reporter:
            head += f" {reporter}" + (f"(☎{meta['phone']})" if meta.get("phone") else "")
        if head:
            lines.append(head.strip())
    if tpl.layout == "plan" and meta.get("subtitle"):
        lines.append(meta["subtitle"])
    lines.append(c.get("title") or tpl.raw.get("default_title", tpl.name))
    if c.get("purpose"):
        lines.append(f" {c['purpose']}")
    lines.append("")
    for s in doc.sections:
        lines.append(s.label)
        for b in s.blocks:
            pad = " " * b.level
            if b.kind == "table":
                if b.caption:
                    lines.append(f"{pad}[{b.caption}]")
                if b.headers:
                    lines.append(pad + " | ".join(b.headers))
                for row in b.rows:
                    lines.append(pad + " | ".join(row))
            elif b.kind == "source":
                lines.append(f"{pad}{b.text}")
            else:
                lines.append(f"{pad}{b.bullet} {b.text}")
        lines.append("")
    for i, ref in enumerate(c.get("references") or [], 1):
        lines.append(f"참고{i} {ref if isinstance(ref, str) else ref.get('title', '')}")
    for i, att in enumerate(c.get("attachments") or [], 1):
        lines.append(f"붙임{i} {att}")
    return "\n".join(lines).rstrip() + "\n"
