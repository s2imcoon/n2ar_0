"""명령행 도구.

  python -m gongmun list
  python -m gongmun generate examples/report_policy.yaml -o out/정책보고서.hwpx
  python -m gongmun generate examples/report_policy.yaml -o out/정책보고서.docx
  python -m gongmun skeleton report policy -o out/정책보고서_빈양식.hwpx
  python -m gongmun preview examples/plan_business_trip.yaml
"""
from __future__ import annotations

import argparse
import sys

from . import build, generate, list_forms, load_content, to_text
from .templates import TemplateError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gongmun", description="공공기관 공문서 표준 양식 생성기")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="사용 가능한 양식과 유형 목록")

    g = sub.add_parser("generate", help="입력 YAML/JSON 으로 hwpx/docx 생성")
    g.add_argument("input")
    g.add_argument("-o", "--output", required=True, help="출력 파일 (.hwpx 또는 .docx)")
    g.add_argument("-f", "--format", choices=["hwpx", "docx"], help="확장자 대신 형식 지정")
    g.add_argument("--skeleton", action="store_true", help="비어 있는 섹션을 작성 안내로 채움")

    sk = sub.add_parser("skeleton", help="빈 양식(작성 안내 포함) hwpx/docx 생성")
    sk.add_argument("form", choices=["report", "plan", "proposal"])
    sk.add_argument("type", nargs="?")
    sk.add_argument("-o", "--output", required=True)
    sk.add_argument("-f", "--format", choices=["hwpx", "docx"])

    pv = sub.add_parser("preview", help="평문 미리보기 출력")
    pv.add_argument("input")
    pv.add_argument("--skeleton", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "list":
            for form, types in list_forms().items():
                print(form)
                for key, name in types.items():
                    print(f"  {key:<16} {name}")
        elif args.cmd == "generate":
            built = generate(args.input, args.output, skeleton=args.skeleton, fmt=args.format)
            for w in built.warnings:
                print(f"주의: {w}", file=sys.stderr)
            print(f"생성됨: {args.output}")
        elif args.cmd == "skeleton":
            content = {"form": args.form, "type": args.type,
                       "title": "○○○ 제목", "purpose": "목적 등 …하기 위하여 …을 보고드림",
                       "meta": {"date": "0000. 00. 00.(0)", "department": "부서명",
                                "reporter": "보고자", "phone": "0000",
                                "subtitle": "- ○○○○ 제고를 위한 -", "organization": "기관명"}}
            if args.type is None:
                content.pop("type")
            generate(content, args.output, skeleton=True, fmt=args.format)
            print(f"생성됨: {args.output}")
        elif args.cmd == "preview":
            print(to_text(build(load_content(args.input), skeleton=args.skeleton)), end="")
    except TemplateError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
