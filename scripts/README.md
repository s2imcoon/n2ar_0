# scripts

| 스크립트 | 용도 |
|---|---|
| `generate_components_json.py` | 컴포넌트 카탈로그(`docs/components.json`) 생성 |
| `build_weekly_report.py` | 충북창조경제혁신센터 주간업무보고 엑셀 생성 |

## 주간업무보고 생성 (`build_weekly_report.py`)

Notion 업무일지·회의록을 JSON으로 정리한 파일을 읽어 3개 시트로 된 엑셀을 만듭니다.

| 시트 | 내용 |
|---|---|
| 요약정보 | 기관·부서·작성자, 기준일, 전주/금주/차주 기간, 자동 작성 칸 수와 `직접입력필요` 칸 수 |
| 주간업무보고 | 구분 · 업무항목 · 전주 실적 · 금주 실적 · 차주 계획 · 비고 |
| 템플릿 | 직접 작성용 빈 양식과 작성 요령 |

### 설치

```bash
pip install -r scripts/requirements-weekly-report.txt
```

### 실행

```bash
python scripts/build_weekly_report.py \
  --input scripts/samples/weekly_report_sample.json \
  --date 2026-12-04 \
  --output 주간업무보고.xlsx
```

- `--date` 를 생략하면 오늘 날짜가 기준일입니다.
- `--output` 을 생략하면 `주간업무보고_<금주 일요일 YYYYMMDD>.xlsx` 로 저장합니다.

### 동작 규칙

1. **기간**: 한 주는 **일요일 ~ 토요일**입니다. 기준일이 속한 주가 금주, 그 앞 주가 전주, 다음 주가 차주입니다.
   예) 기준일 2026-12-04(금) → 전주 11.22~11.28, 금주 11.29~12.05, 차주 12.06~12.12
2. **매칭**: 보고 항목마다 해당 기간 안의 업무일지·회의록을 모읍니다.
   - 기록에 `item` 필드가 있으면 항목명과 정확히 같은 경우에만 매칭합니다.
   - 없으면 제목·본문·태그에 항목명이나 `keywords` 중 하나가 들어있으면 매칭합니다 (공백·대소문자 무시).
3. **2줄 요약**: 한 칸은 최대 2줄, 줄당 60자입니다.
   - 기록이 1건이면 제목 + 본문 첫 문장, 여러 건이면 건당 한 줄(제목)이고 넘치는 건수는 `외 N건` 으로 붙입니다.
   - 회의록에서 온 줄은 `[회의]` 로 시작합니다.
4. **빈 칸 표시**: 매칭된 기록이 없는 칸은 **노란색**으로 칠하고 `직접입력필요` 를 적습니다.

### 입력 JSON 형식

```json
{
  "meta": {"organization": "충북창조경제혁신센터", "department": "창업성장팀", "author": "홍길동"},
  "items": [
    {"category": "창업지원", "title": "예비창업패키지", "keywords": ["예창패"], "note": ""}
  ],
  "worklogs": [
    {"date": "2026-12-02", "title": "예비창업패키지 발표평가", "content": "15개사 발표평가 진행.", "tags": ["예창패"]}
  ],
  "meetings": [
    {"date": "2026-12-01", "title": "지역혁신 협의회 정기회의", "content": "...", "item": "지역혁신 협의회"}
  ]
}
```

- `items`: 보고서 행이 될 업무 항목 (`category`, `title` 필수 / `keywords`, `note` 선택)
- `worklogs`: Notion 업무일지 (`date` 필수, `title`, `content`, `tags`, `item` 선택)
- `meetings`: Notion 회의록 (형식은 `worklogs` 와 같음)
- `date` 는 `YYYY-MM-DD` 로 시작하면 되며 시간 부분은 무시합니다.

전체 예시는 [`samples/weekly_report_sample.json`](samples/weekly_report_sample.json) 에 있습니다.

### 테스트

```bash
python -m pytest scripts/tests
```
