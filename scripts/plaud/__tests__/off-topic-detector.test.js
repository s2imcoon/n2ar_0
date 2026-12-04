'use strict';

const fs = require('fs');
const path = require('path');
const {
  detectOffTopic,
  extractKeywords,
  formatMs,
  parseTranscript,
  tokenize,
} = require('../off-topic-detector');
const { main, parseArgs, summarize } = require('../detect-off-topic');

const fixture = (name) => fs.readFileSync(path.join(__dirname, 'fixtures', name), 'utf-8');
const withTvTail = () => JSON.parse(fixture('meeting-with-tv-tail.json')).segments;
const cleanMeeting = () => JSON.parse(fixture('meeting-clean.json')).segments;

describe('detectOffTopic: 회의 뒤에 TV 소리가 섞인 녹음', () => {
  test('후반 40% 꼬리 구간을 무관으로 판정한다', () => {
    const result = detectOffTopic(withTvTail());
    expect(result.verdict).toBe('off_topic');
    expect(result.offTopicRatio).toBe(0.4);
    expect(result.offTopicRanges).toHaveLength(1);
    const [range] = result.offTopicRanges;
    expect(range.startIndex).toBe(30); // TV 대사가 시작되는 첫 발화
    expect(range.endIndex).toBe(49);
    expect(range.startTime).toBe('10:00');
    expect(range.reasons).toEqual(expect.arrayContaining(['keyword_mismatch', 'media_cue', 'speaker_shift']));
  });

  test.each([6, 8, 10, 12, 15])('구간 크기(%i)가 달라도 경계를 같은 발화에서 찾는다', (windowSize) => {
    const result = detectOffTopic(withTvTail(), { windowSize });
    expect(result.offTopicRanges.map((r) => [r.startIndex, r.endIndex])).toEqual([[30, 49]]);
    expect(result.reviewRanges).toEqual([]);
  });

  test('회의 발화는 하나도 무관 구간에 들어가지 않는다', () => {
    const segs = withTvTail();
    const result = detectOffTopic(segs);
    const off = result.offTopicRanges.flatMap((r) => segs.slice(r.startIndex, r.endIndex + 1));
    expect(off.every((s) => !['화자 1', '화자 2', '화자 3'].includes(s.speaker))).toBe(true);
  });

  test('무관 비율이 70% 이상이면 mostly_off_topic 으로 판정한다', () => {
    const segs = withTvTail();
    const tv = segs.slice(30);
    const shortMeeting = segs.slice(0, 8);
    // 짧은 회의 뒤 TV 소리가 길게 이어진 녹음 (TV 대사를 3번 반복)
    const transcript = [...shortMeeting, ...tv, ...tv, ...tv];
    const result = detectOffTopic(transcript, { keywords: ['네트워킹 행사', '예산'], windowSize: 6 });
    expect(result.verdict).toBe('mostly_off_topic');
    expect(result.offTopicRatio).toBeGreaterThanOrEqual(0.7);
    // TV 소리가 기준선(앞 40%)까지 들어와도 회의가 끝난 지점에서 자른다
    expect(result.offTopicRanges.map((r) => [r.startIndex, r.endIndex])).toEqual([[8, 67]]);
  });
});

describe('detectOffTopic: 오탐을 줄이는 규칙', () => {
  test('깨끗한 회의는 clean 이다', () => {
    const result = detectOffTopic(cleanMeeting());
    expect(result.verdict).toBe('clean');
    expect(result.offTopicRanges).toEqual([]);
    expect(result.reviewRanges).toEqual([]);
  });

  test('새 참석자가 합류해 안건을 이어 말하면 무관으로 보지 않는다', () => {
    const meeting = cleanMeeting();
    const joined = meeting.slice(0, 12).map((s, i) => ({
      ...s,
      speaker: '화자 9',
      start: (30 + i) * 20,
    }));
    const result = detectOffTopic([...meeting, ...joined]);
    expect(result.offTopicRanges).toEqual([]);
  });

  test('같은 참석자의 짧은 잡담(신호 하나)은 검토 필요로만 남긴다', () => {
    const meeting = cleanMeeting();
    const chat = [
      '점심은 뭐 먹을까요', '어제 비가 많이 왔죠', '주말에 등산 다녀왔어요', '아 그래요 어디로요',
      '속리산 갔다 왔어요', '단풍이 좋았겠네요', '사람이 엄청 많았어요', '다들 커피 드실래요',
      '저는 아이스로 주세요', '저도요', '그럼 제가 다녀올게요', '감사합니다',
    ].map((text, i) => ({ speaker: i % 2 ? '화자 1' : '화자 2', text, start: (30 + i) * 20 }));
    const result = detectOffTopic([...meeting, ...chat]);
    expect(result.offTopicRanges).toEqual([]);
    expect(result.verdict).toBe('review');
    expect(result.reviewRanges[0].reasons).toEqual(['keyword_mismatch']);
  });

  test('중간에 낀 짧은 무관 구간은 제외하지 않고 검토 필요로 둔다', () => {
    const meeting = cleanMeeting();
    const tv = withTvTail().slice(30, 40);
    const result = detectOffTopic([...meeting, ...tv, ...meeting.slice(0, 24)], { windowSize: 10 });
    expect(result.offTopicRanges).toEqual([]);
    expect(result.reviewRanges.length).toBeGreaterThan(0);
  });

  test('중간 무관 구간도 3개 구간 이상 이어지면 제외한다', () => {
    const meeting = cleanMeeting();
    const tv = withTvTail().slice(30);
    const transcript = [...meeting, ...meeting, ...tv, ...tv, ...meeting.slice(0, 20)];
    const result = detectOffTopic(transcript, { windowSize: 10 });
    expect(result.offTopicRanges).toHaveLength(1);
    expect(result.offTopicRanges[0].startIndex).toBe(60);
    expect(result.offTopicRanges[0].endIndex).toBe(99);
  });
});

describe('parseTranscript', () => {
  test('시각과 화자가 있는 텍스트 줄을 읽는다', () => {
    const segs = parseTranscript('[00:01:05] 화자 1: 안녕하세요\n화자 2: 반갑습니다\n\n그냥 문장');
    expect(segs).toEqual([
      { index: 0, speaker: '화자 1', text: '안녕하세요', startMs: 65000 },
      { index: 1, speaker: '화자 2', text: '반갑습니다', startMs: null },
      { index: 2, speaker: '미상', text: '그냥 문장', startMs: null },
    ]);
  });

  test('여러 JSON 필드 이름을 받아들인다', () => {
    const segs = parseTranscript({
      data: [
        { speaker_name: 'A', content: '첫 발화', start_time: '01:30' },
        { name: 'B', sentence: '둘째 발화', start_ms: 95000 },
        '문자열 발화',
      ],
    });
    expect(segs.map((s) => [s.speaker, s.text, s.startMs])).toEqual([
      ['A', '첫 발화', 90000],
      ['B', '둘째 발화', 95000],
      ['미상', '문자열 발화', null],
    ]);
  });

  test('JSON 문자열도 읽는다', () => {
    const segs = parseTranscript(JSON.stringify([{ speaker: 'A', text: 'x', start: 2 }]));
    expect(segs[0]).toEqual({ index: 0, speaker: 'A', text: 'x', startMs: 2000 });
  });

  test('빈 입력은 빈 배열이다', () => {
    expect(parseTranscript(null)).toEqual([]);
    expect(parseTranscript({})).toEqual([]);
    expect(detectOffTopic('').verdict).toBe('clean');
  });
});

describe('키워드와 보조 함수', () => {
  test('tokenize 는 조사와 서술어 어미를 걸러낸다', () => {
    expect(tokenize('행사를 예산에서 하겠습니다 보죠 다음')).toEqual(['행사', '예산']);
  });

  test('extractKeywords 는 직접 준 키워드를 앞에 둔다', () => {
    const kws = extractKeywords([{ text: '예산 예산' }, { text: '예산 논의' }], ['투자계획서']);
    expect(kws).toEqual(['투자계획서', '예산']);
  });

  test('formatMs', () => {
    expect(formatMs(65000)).toBe('01:05');
    expect(formatMs(3725000)).toBe('1:02:05');
    expect(formatMs(null)).toBeNull();
  });
});

describe('CLI', () => {
  let out;
  let err;
  beforeEach(() => {
    out = jest.spyOn(process.stdout, 'write').mockImplementation(() => true);
    err = jest.spyOn(process.stderr, 'write').mockImplementation(() => true);
  });
  afterEach(() => {
    out.mockRestore();
    err.mockRestore();
  });

  test('parseArgs', () => {
    expect(parseArgs(['f.json', '--keywords', '행사, 예산', '--window', '8', '--summary'])).toEqual({
      file: 'f.json', keywords: ['행사', '예산'], windowSize: 8, summary: true,
    });
  });

  test('--summary 출력', () => {
    const file = path.join(__dirname, 'fixtures', 'meeting-with-tv-tail.json');
    expect(main([file, '--summary'])).toBe(0);
    const text = out.mock.calls.map((c) => c[0]).join('');
    expect(text).toContain('판정: off_topic (무관 비율 40%');
    expect(text).toContain('무관: 10:00 ~ 16:20');
  });

  test('JSON 출력', () => {
    const file = path.join(__dirname, 'fixtures', 'meeting-clean.json');
    expect(main([file])).toBe(0);
    const json = JSON.parse(out.mock.calls.map((c) => c[0]).join(''));
    expect(json.verdict).toBe('clean');
  });

  test('파일이 없으면 사용법을 알리고 1을 돌려준다', () => {
    expect(main([])).toBe(1);
    expect(main(['--help'])).toBe(0);
  });

  test('summarize 는 시각이 없으면 발화 번호를 쓴다', () => {
    const text = summarize({
      verdict: 'review',
      offTopicRatio: 0,
      segmentCount: 3,
      offTopicRanges: [],
      reviewRanges: [{ startIndex: 1, endIndex: 2, startTime: null, endTime: null, segmentCount: 2, reasons: ['media_cue'] }],
    });
    expect(text).toContain('검토 필요: #1 ~ #2');
  });
});
