# Plaud → Notion 회의록 요약 루틴

Plaud AI에 새로 올라온 녹음 전사를 매일 읽어 Notion "회의록 써머리" 데이터베이스에 회의/통화/컨설팅 유형별로 요약해 쌓는 Claude 예약 루틴의 프롬프트입니다.

| 파일 | 내용 |
|------|------|
| `routine_prompt.txt` | 루틴에 그대로 넣는 프롬프트 본문 |
| `../../scripts/plaud/off-topic-detector.js` | 주제 이탈 구간 판별기 (프롬프트의 [주제 이탈 구간 처리 규칙]과 같은 기준) |
| `../../scripts/plaud/detect-off-topic.js` | 판별기 CLI |

## 루틴에 넣기 전에 채울 값

이 저장소는 공개 저장소라 Notion ID를 커밋하지 않습니다. 루틴에 프롬프트를 붙여 넣을 때 아래 자리표시자를 실제 값으로 바꿉니다.

| 자리표시자 | 값 |
|------------|----|
| `{{NOTION_PARENT_PAGE_ID}}` | "수행비서" 부모 페이지 ID |
| `{{NOTION_MEETING_DATA_SOURCE_ID}}` | "회의록 써머리" 데이터베이스의 데이터소스 ID (`collection://` 뒤의 값) |
| `{{NOTION_SYNC_LOG_PAGE_ID}}` | "동기화 로그" 페이지 ID |

```bash
sed -e "s/{{NOTION_PARENT_PAGE_ID}}/실제값/" \
    -e "s/{{NOTION_MEETING_DATA_SOURCE_ID}}/실제값/" \
    -e "s/{{NOTION_SYNC_LOG_PAGE_ID}}/실제값/" \
    prompts/plaud-notion-routine/routine_prompt.txt
```

## 왜 주제 이탈 규칙이 생겼나

첫 수동 테스트(2026-07)에서 한 회의 녹음의 후반 약 40%가 형사재판 드라마 대사였습니다. 회의가 끝난 뒤에도 녹음기가 켜져 있어 TV 소리가 전사된 것으로 보입니다. Plaud의 AI 노트에도 그 내용이 섞여 있어, 그대로 요약하면 회의록에 엉뚱한 결정사항이 들어갑니다.

그래서 프롬프트에 다음을 명문화했습니다.

- **감지 기준**: 앞부분 40%를 기준선으로 삼고, 구간마다 A 화자 변화, B 안건 키워드 불일치, C 방송 음성 표지(피고인·앵커·광고 등), D 대화 단절을 확인합니다.
- **판정**: B를 포함한 신호 2개 이상이면 "무관", 신호 1개면 "검토 필요". 끝까지 이어지는 꼬리 구간을 먼저 찾고, 중간 구간은 3개 이상 이어질 때만 제외합니다.
- **처리**: 무관 구간은 요약·결정사항·참석자에서 빼고 **원본 전사에 참고 메모로만** 남깁니다. 지우지 않으므로 판정이 틀려도 사람이 되살릴 수 있습니다.
- **원칙**: 애매하면 남깁니다. 회의 내용을 잘못 지우는 것이 무관 내용을 넣는 것보다 나쁩니다.

## 판별기 사용법

```bash
# 사람이 읽는 요약
node scripts/plaud/detect-off-topic.js transcript.json --keywords "네트워킹 행사,예산" --summary
# 판정: off_topic (무관 비율 40%, 발화 50개)
#   무관: 10:00 ~ 16:20 (발화 20개, 근거: speaker_shift, keyword_mismatch, media_cue)

# 전체 결과 JSON
node scripts/plaud/detect-off-topic.js transcript.json
```

입력은 Plaud `get_transcript` 결과를 그대로 저장한 JSON(`[{speaker, text, start}]`, 또는 `segments`/`data` 안의 배열)이나 `[00:01:05] 화자 1: 내용` 형식의 텍스트를 받습니다. `--keywords`에는 녹음 제목과 `get_note`의 핵심 토픽을 넣으면 정확도가 올라갑니다. `--window`로 구간당 발화 수(기본 12)를 바꿀 수 있습니다.

### 한계

- 코드는 신호 A·B·C만 봅니다. 신호 D(맥락 단절)는 루틴이 직접 판단합니다.
- 회의 참석자가 회의 뒤에 같은 자리에서 TV 내용에 대해 이야기하면, 핵심 화자가 그대로라 "검토 필요"로만 남을 수 있습니다.
- 녹음 대부분이 TV 소리이고 회의가 아주 짧으면 기준선이 흔들립니다. 기준선 안에 방송 표지가 몰려 있으면 그 앞까지만 쓰도록 보정했지만, 방송 표지가 없는 소리(음악, 예능)는 잡지 못할 수 있습니다.

## 테스트

```bash
npx jest scripts/plaud
```
