#!/usr/bin/env python3
"""
cli-tool/components/ 디렉토리를 스캔하여 docs/components.json 및
dashboard/public/components.json을 생성합니다.
"""

import json
import os
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).parent.parent
COMPONENTS_DIR = ROOT / "cli-tool" / "components"
OUTPUT_DOCS = ROOT / "docs" / "components.json"
OUTPUT_DASHBOARD = ROOT / "dashboard" / "public" / "components.json"

COMPONENT_TYPES = ["agents", "commands", "mcps", "settings", "hooks", "templates"]


def parse_frontmatter(content: str) -> tuple[dict, str]:
    """YAML frontmatter를 파싱하고 나머지 본문을 반환합니다."""
    if not content.startswith("---"):
        return {}, content

    end = content.find("---", 3)
    if end == -1:
        return {}, content

    frontmatter_text = content[3:end].strip()
    body = content[end + 3:].strip()

    metadata = {}
    for line in frontmatter_text.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            metadata[key.strip()] = value.strip()

    return metadata, body


def scan_components() -> dict:
    catalog = {}

    for component_type in COMPONENT_TYPES:
        type_dir = COMPONENTS_DIR / component_type
        if not type_dir.exists():
            continue

        components = []
        for md_file in sorted(type_dir.rglob("*.md")):
            if md_file.name == "README.md":
                continue

            relative_path = md_file.relative_to(COMPONENTS_DIR)
            content = md_file.read_text(encoding="utf-8")
            frontmatter, body = parse_frontmatter(content)

            # 경로에서 카테고리 추출
            parts = list(relative_path.parts)
            category = parts[1] if len(parts) > 2 else "general"
            name = md_file.stem

            component = {
                "name": name,
                "type": component_type,
                "category": category,
                "path": str(relative_path),
                "description": frontmatter.get("description", ""),
                "content": content,
            }

            if frontmatter.get("tags"):
                component["tags"] = [t.strip() for t in frontmatter["tags"].split(",")]

            components.append(component)

        catalog[component_type] = components
        print(f"  {component_type}: {len(components)}개")

    return catalog


def main():
    print("컴포넌트 카탈로그 생성 중...")
    catalog = scan_components()

    total = sum(len(v) for v in catalog.values())
    output = {
        "version": "1.0.0",
        "total": total,
        "components": catalog,
    }

    OUTPUT_DOCS.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_DOCS.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\ndocs/components.json 생성 완료 (총 {total}개 컴포넌트)")

    OUTPUT_DASHBOARD.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(OUTPUT_DOCS, OUTPUT_DASHBOARD)
    print("dashboard/public/components.json 복사 완료")


if __name__ == "__main__":
    main()
