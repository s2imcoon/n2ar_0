# gongmun: 공공기관 공문서 표준 양식 자동 생성기

내용만 YAML(또는 JSON)로 적으면, 공공기관 표준 양식(보고서 11종, 계획서 5종, 정책제안서 1종)의
제목·결재란·항목 기호 체계(□ ○ - · / Ⅰ. ❍ - ·)·표를 갖춘 **한글 문서(`.hwpx`)** 또는 Word 문서(`.docx`)를 만들어 줍니다.
hwpx 는 [python-hwpx](https://pypi.org/project/python-hwpx/)(Apache-2.0)로 한글 프로그램 없이 직접 생성합니다.

양식 구조 분석 결과는 [docs/structure.md](docs/structure.md) 에 있습니다.

## 설치

```bash
cd gongmun
pip install -e ".[test]"      # 또는: pip install python-hwpx python-docx PyYAML pytest
```

## 사용법

```bash
python -m gongmun list                                   # 양식·유형 목록
python -m gongmun generate examples/report_policy.yaml -o out/정책보고서.hwpx   # 한글 문서
python -m gongmun generate examples/report_policy.yaml -o out/정책보고서.docx   # Word 문서
python -m gongmun preview  examples/report_policy.yaml   # 평문 미리보기
python -m gongmun skeleton plan event -o out/행사계획_빈양식.hwpx   # 작성 안내가 들어간 빈 양식
```

Python 에서:

```python
from gongmun import generate
generate({"form": "report", "type": "review", "title": "…", "sections": {"검토개요": ["…"]}},
         "검토보고서.hwpx")    # 확장자로 형식 결정 (.hwpx 기본, .docx 가능)
```

## 입력 형식

```yaml
form: report            # report | plan | proposal
type: policy            # python -m gongmun list 로 확인
title: 공문서 작성 자동화 도입 방안
purpose: …하기 위하여 …방안을 보고드림      # 제목 아래 목적 문장 (계획서는 목적 상자)
meta:
  date: "2026. 12. 4.(금)"
  department: 디지털정책팀
  reporter: 홍길동
  phone: "1234"
  # 계획서 전용: subtitle, organization, approval{signers, doc_number, cooperation, retention, approval_date, disclosure}
sections:               # 키 = 양식의 섹션 제목 (띄어쓰기는 무시)
  보고개요:
    - 한 줄 항목                       # ○
    - 상위 항목:                       # ○
        - 하위 항목                    #   -
        - 더 하위를 가진 항목:         #   -
            - 최하위 항목              #     ·
    - note: 참고 사항                  # ※ (또는 "※ …" 로 시작하는 문자열)
    - source: 임다희(2021)             # 자료 : 임다희(2021)
    - table:
        caption: 세부일정              # 선택
        headers: [일자, 내용]
        rows: [[12.15, 견학]]
references: [{title: 방문지 자료, items: [...]}]   # 참고1, 참고2 … (새 쪽)
attachments: [시범 운영 계획(안) 1부.]             # 붙임 1. …
```

- 섹션은 항상 양식에 정의된 순서로 배치되며, 양식에 없는 섹션 이름은 오류로 알려 줍니다.
- 비어 있는 섹션은 생략(경고)되고, `--skeleton` 을 주면 작성 안내(회색)로 채워집니다.

## 양식 바꾸기

`gongmun/templates/*.yaml` 이 양식 정의입니다. 섹션 추가·이름 변경·기호·글꼴·여백 변경은 코드 수정 없이 YAML 만 고치면 됩니다.

## 샘플

`samples/` 에 양식별 샘플 출력이 hwpx·docx 두 형식으로 있습니다 (`examples/` 의 입력으로 생성).

| 입력 | 출력 |
|---|---|
| `examples/report_policy.yaml` | `samples/report_policy.hwpx` / `.docx` (정책 보고서) |
| `examples/plan_business_trip.yaml` | `samples/plan_business_trip.hwpx` / `.docx` (출장계획) |
| `examples/proposal_default.yaml` | `samples/proposal_default.hwpx` / `.docx` (정책제안서) |

## 테스트

```bash
cd gongmun && python -m pytest
```

## HWP 양식 분석 도구

```bash
pip install olefile
python scripts/hwp_extract.py "--((각종 보고서 서식))--.hwp"
```
