'use strict';

/**
 * Plaud 전사에서 회의와 무관한 구간(TV·라디오 등 주변 미디어 음성)을 찾는 판별기.
 *
 * 규칙은 prompts/plaud-notion-routine/routine_prompt.txt 의
 * [주제 이탈 구간 처리 규칙]과 같다. 루틴(LLM)이 최종 판단을 하고,
 * 이 모듈은 그 판단을 돕는 근거(구간, 신호, 비율)를 계산한다.
 */

const DEFAULT_OPTIONS = {
  windowSize: 12, // 구간당 발화 수
  baselineRatio: 0.4, // 기준선으로 쓰는 앞부분 비율
  newSpeakerThreshold: 0.5, // 신호 A: 새 화자 발화 비율
  keywordHitThreshold: 0.1, // 신호 B: 안건 키워드가 등장하는 발화 비율이 이보다 낮으면 불일치
  mediaCueMinHits: 2, // 신호 C: 방송 음성 표지 최소 등장 횟수
  minMiddleRun: 3, // 중간 무관 구간은 이만큼 연속될 때만 제외
  maxKeywords: 30,
};

// 신호 C: 재판·뉴스·드라마·광고 등 방송 음성에서 자주 나오는 어휘
const DEFAULT_MEDIA_CUES = [
  '피고인', '원고', '재판장', '판사님', '검사', '변호인', '증인', '판결', '선고', '공판', '법정',
  '앵커', '기자', '시청자', '뉴스', '다음 소식', '속보', '광고', '구독',
];

// 한국어 조사·어미 (긴 것부터 떼어 낸다)
const JOSA = [
  '에서는', '으로는', '에게서', '이라고', '라고', '에서', '으로', '에게', '한테', '까지', '부터', '처럼',
  '보다', '이나', '이랑', '하고', '은', '는', '이', '가', '을', '를', '의', '에', '도', '만', '와', '과', '로', '랑',
];

const STOPWORDS = new Set([
  '그리고', '그래서', '그런데', '근데', '그러면', '그러니까', '이제', '우리', '저희', '지금', '그냥', '이거', '그거',
  '저거', '이런', '그런', '저런', '어떻게', '이렇게', '그렇게', '하는', '있는', '없는', '같은', '네네', '아니',
  '진짜', '정말', '조금', '많이', '일단', '혹시', '했는데', '하면', '해서', '했어요', '합니다', '있어요', '있습니다',
  '거예요', '거죠', '그래요', '맞아요', '네', '예', '음', '어', '아',
  '다음', '같이', '여기', '오늘', '이번', '정도', '모두', '우선', '먼저', '나중', '그날',
]);

// 서술어 어미로 끝나는 토큰은 안건 키워드로 쓰지 않는다 (예: 하겠습니다, 보죠, 할게요)
const VERB_ENDING = /(니다|어요|아요|해요|세요|네요|게요|까요|군요|지요|죠|요)$/;

function toMs(value) {
  if (value === undefined || value === null || value === '') return null;
  if (typeof value === 'number') {
    // 1e6 미만이면 초 단위로 본다 (약 11일 이하)
    return value < 1e6 ? Math.round(value * 1000) : Math.round(value);
  }
  const str = String(value).trim();
  const hms = str.match(/^(\d{1,2}):(\d{2})(?::(\d{2}))?(?:\.(\d+))?$/);
  if (hms) {
    const parts = [hms[1], hms[2], hms[3]].filter((p) => p !== undefined).map(Number);
    const seconds = parts.length === 3
      ? parts[0] * 3600 + parts[1] * 60 + parts[2]
      : parts[0] * 60 + parts[1];
    return seconds * 1000;
  }
  const num = Number(str);
  return Number.isFinite(num) ? toMs(num) : null;
}

function formatMs(ms) {
  if (ms === null || ms === undefined) return null;
  const total = Math.floor(ms / 1000);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (n) => String(n).padStart(2, '0');
  return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

/**
 * 전사를 [{ index, speaker, text, startMs }] 로 정규화한다.
 * - 배열: { speaker | speaker_name | name, text | content | sentence, start | start_time | startMs }
 * - 객체: { segments | transcript | data: [...] }
 * - 문자열: 줄마다 "[00:01:02] 화자 1: 내용" 또는 "화자 1: 내용"
 */
function parseTranscript(input) {
  if (input === null || input === undefined) return [];

  if (typeof input === 'string') {
    const trimmed = input.trim();
    if (trimmed.startsWith('[{') || trimmed.startsWith('{')) {
      try {
        return parseTranscript(JSON.parse(trimmed));
      } catch (_) {
        // 일반 텍스트로 처리
      }
    }
    const lines = input.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    return lines.map((line, index) => {
      const m = line.match(/^(?:\[?(\d{1,2}:\d{2}(?::\d{2})?)\]?\s*)?([^:：]{1,20})[:：]\s*(.*)$/);
      if (m) {
        return { index, speaker: m[2].trim(), text: m[3], startMs: toMs(m[1]) };
      }
      return { index, speaker: '미상', text: line, startMs: null };
    });
  }

  if (!Array.isArray(input)) {
    const list = input.segments || input.transcript || input.data || input.items;
    return Array.isArray(list) || typeof list === 'string' ? parseTranscript(list) : [];
  }

  return input
    .map((seg) => {
      if (typeof seg === 'string') return { speaker: '미상', text: seg, startMs: null };
      const speaker = seg.speaker ?? seg.speaker_name ?? seg.speakerName ?? seg.name ?? '미상';
      const text = seg.text ?? seg.content ?? seg.sentence ?? '';
      const start = seg.startMs ?? seg.start_ms ?? seg.start ?? seg.start_time ?? seg.startTime ?? null;
      const startMs = seg.startMs !== undefined || seg.start_ms !== undefined
        ? Number(start)
        : toMs(start);
      return { speaker: String(speaker).trim() || '미상', text: String(text), startMs };
    })
    .map((seg, index) => ({ index, ...seg }));
}

function stripJosa(token) {
  for (const j of JOSA) {
    if (token.length > j.length + 1 && token.endsWith(j)) return token.slice(0, -j.length);
  }
  return token;
}

function tokenize(text) {
  return String(text)
    .split(/[^가-힣A-Za-z0-9]+/)
    .map((t) => stripJosa(t.toLowerCase()))
    .filter((t) => t.length >= 2 && !STOPWORDS.has(t) && !/^\d+$/.test(t) && !VERB_ENDING.test(t));
}

/**
 * 안건 키워드: 직접 준 키워드(제목, get_note 토픽) + 기준선 구간에서 2번 이상 나온 단어
 */
function extractKeywords(baselineSegments, extraKeywords = [], maxKeywords = DEFAULT_OPTIONS.maxKeywords) {
  const counts = new Map();
  for (const seg of baselineSegments) {
    for (const tok of new Set(tokenize(seg.text))) {
      counts.set(tok, (counts.get(tok) || 0) + 1);
    }
  }
  const frequent = [...counts.entries()]
    .filter(([, c]) => c >= 2)
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, maxKeywords)
    .map(([t]) => t);

  const extra = extraKeywords
    .flatMap((k) => tokenize(k))
    .filter(Boolean);

  return [...new Set([...extra, ...frequent])];
}

function countMediaCues(text, cues) {
  let hits = 0;
  for (const cue of cues) {
    let pos = text.indexOf(cue);
    while (pos !== -1) {
      hits += 1;
      pos = text.indexOf(cue, pos + cue.length);
    }
  }
  return hits;
}

function evaluateWindow(segs, ctx) {
  const { coreSpeakers, keywords, mediaCues, opts } = ctx;
  const total = segs.length;
  const newSpeakerCount = segs.filter((s) => !coreSpeakers.has(s.speaker)).length;
  const coreSpoke = segs.some((s) => coreSpeakers.has(s.speaker));
  const newSpeakerRatio = total ? newSpeakerCount / total : 0;

  const keywordHits = segs.filter((s) => {
    const lower = s.text.toLowerCase();
    return keywords.some((k) => lower.includes(k));
  }).length;
  const keywordHitRatio = total ? keywordHits / total : 0;

  const mediaCueHits = segs.reduce((sum, s) => sum + countMediaCues(s.text, mediaCues), 0);

  const reasons = [];
  if (coreSpeakers.size > 0 && (newSpeakerRatio >= opts.newSpeakerThreshold || !coreSpoke)) {
    reasons.push('speaker_shift');
  }
  if (keywords.length > 0 && keywordHitRatio < opts.keywordHitThreshold) {
    reasons.push('keyword_mismatch');
  }
  if (mediaCueHits >= opts.mediaCueMinHits) {
    reasons.push('media_cue');
  }

  let label = 'on_topic';
  if (reasons.includes('keyword_mismatch') && reasons.length >= 2) label = 'off_topic';
  else if (reasons.length >= 1) label = 'review';

  return {
    startIndex: segs[0].index,
    endIndex: segs[segs.length - 1].index,
    startMs: segs[0].startMs,
    label,
    reasons,
    stats: {
      newSpeakerRatio: round(newSpeakerRatio),
      keywordHitRatio: round(keywordHitRatio),
      mediaCueHits,
    },
  };
}

function round(n) {
  return Math.round(n * 100) / 100;
}

function toRange(startIndex, endIndex, segments, reasons) {
  const startMs = segments[startIndex].startMs;
  const endMs = segments[endIndex].startMs;
  return {
    startIndex,
    endIndex,
    startMs,
    endMs,
    startTime: formatMs(startMs),
    endTime: formatMs(endMs),
    segmentCount: endIndex - startIndex + 1,
    reasons,
  };
}

/**
 * 전사에서 주제 이탈 구간을 찾는다.
 * @param {*} transcript parseTranscript 가 받는 모든 형식
 * @param {object} [options]
 * @param {string[]} [options.keywords] 안건 키워드 (녹음 제목, get_note 핵심 토픽 등)
 * @param {string[]} [options.mediaCues] 방송 음성 표지 어휘 (기본값 대체)
 */
function detectOffTopic(transcript, options = {}) {
  const defined = Object.fromEntries(Object.entries(options).filter(([, v]) => v !== undefined && v !== null));
  const opts = { ...DEFAULT_OPTIONS, ...defined };
  const mediaCues = options.mediaCues || DEFAULT_MEDIA_CUES;
  const segments = parseTranscript(transcript).filter((s) => s.text.trim() !== '');
  segments.forEach((s, i) => { s.index = i; });

  const empty = {
    verdict: 'clean',
    offTopicRatio: 0,
    offTopicRanges: [],
    reviewRanges: [],
    keywords: [],
    coreSpeakers: [],
    windows: [],
    segmentCount: segments.length,
  };
  if (segments.length === 0) return empty;

  // 기준선은 앞부분 baselineRatio 만큼이되, 그 안에서 방송 음성 표지가 몰린 구간이 나오면
  // (짧은 회의 뒤 TV 소리가 길게 이어진 경우) 그 앞까지만 쓴다
  let baselineCount = Math.max(1, Math.ceil(segments.length * opts.baselineRatio));
  for (let start = opts.windowSize; start < baselineCount; start += opts.windowSize) {
    const cueHits = segments
      .slice(start, start + opts.windowSize)
      .reduce((sum, seg) => sum + countMediaCues(seg.text, mediaCues), 0);
    if (cueHits >= opts.mediaCueMinHits) {
      baselineCount = start;
      break;
    }
  }
  const baseline = segments.slice(0, baselineCount);
  const coreSpeakers = new Set(baseline.map((s) => s.speaker).filter((s) => s !== '미상'));
  const keywords = extractKeywords(baseline, options.keywords || [], opts.maxKeywords);

  const ctx = { coreSpeakers, keywords, mediaCues, opts };
  const windows = [];
  for (let i = 0; i < segments.length; i += opts.windowSize) {
    windows.push(evaluateWindow(segments.slice(i, i + opts.windowSize), ctx));
  }

  // 기준선 구간은 정의상 회의로 본다 (키워드를 거기서 뽑았으므로)
  const baselineWindowCount = Math.floor(baselineCount / opts.windowSize);
  for (let i = 0; i < baselineWindowCount; i += 1) {
    if (windows[i].label === 'off_topic') windows[i].label = 'review';
  }

  // 1) 꼬리 구간: 끝에서부터 off_topic/review 가 이어지는 동안, off_topic 이 하나라도 있으면 전체를 무관 처리
  const finalLabels = windows.map((w) => w.label);
  let tailStart = windows.length;
  for (let i = windows.length - 1; i >= baselineWindowCount; i -= 1) {
    if (windows[i].label === 'on_topic') break;
    tailStart = i;
  }
  // 꼬리 앞쪽의 review 는 경계가 애매한 구간이므로 review 로 남긴다
  while (tailStart < windows.length && windows[tailStart].label === 'review') tailStart += 1;
  const tailHasOff = windows.slice(tailStart).some((w) => w.label === 'off_topic');
  if (tailHasOff) {
    for (let i = tailStart; i < windows.length; i += 1) finalLabels[i] = 'off_topic';
  } else {
    tailStart = windows.length;
  }

  // 2) 중간 구간: off_topic 이 minMiddleRun 개 이상 연속될 때만 무관, 아니면 review
  let i = 0;
  while (i < tailStart) {
    if (finalLabels[i] !== 'off_topic') { i += 1; continue; }
    let j = i;
    while (j < tailStart && finalLabels[j] === 'off_topic') j += 1;
    if (j - i < opts.minMiddleRun) {
      for (let k = i; k < j; k += 1) finalLabels[k] = 'review';
    }
    i = j;
  }

  windows.forEach((w, idx) => { w.label = finalLabels[idx]; });

  // 발화 단위 라벨로 펼친다
  const segLabels = new Array(segments.length).fill('on_topic');
  const segReasons = new Array(segments.length).fill(null);
  windows.forEach((w) => {
    for (let k = w.startIndex; k <= w.endIndex; k += 1) {
      segLabels[k] = w.label;
      segReasons[k] = w.reasons;
    }
  });

  // 3) 경계 보정: 무관 꼬리 바로 앞 구간에서, 핵심 화자가 아니거나 방송 표지가 있고
  //    안건 키워드가 없는 발화가 끝까지 이어지면 그 발화부터 무관으로 당긴다
  if (tailHasOff && tailStart > 0) {
    const tailReasons = windows[tailStart].reasons;
    let k = windows[tailStart].startIndex - 1;
    const floor = windows[tailStart - 1].startIndex;
    while (k >= floor && k >= baselineCount) {
      const seg = segments[k];
      const lower = seg.text.toLowerCase();
      const hasKeyword = keywords.some((kw) => lower.includes(kw));
      const outsider = !coreSpeakers.has(seg.speaker) || countMediaCues(seg.text, mediaCues) > 0;
      if (hasKeyword || !outsider) break;
      segLabels[k] = 'off_topic';
      segReasons[k] = tailReasons;
      k -= 1;
    }
    // 경계 구간의 남은 앞부분을 다시 평가해 회의 내용이면 검토 대상에서 뺀다
    if (k >= floor && segLabels[k] === 'review') {
      const rest = evaluateWindow(segments.slice(floor, k + 1), ctx);
      if (rest.label === 'on_topic') {
        for (let m = floor; m <= k; m += 1) { segLabels[m] = 'on_topic'; segReasons[m] = []; }
      }
    }
  }

  const groupRanges = (label) => {
    const ranges = [];
    let start = null;
    let reasons = new Set();
    for (let k = 0; k <= segments.length; k += 1) {
      if (k < segments.length && segLabels[k] === label) {
        if (start === null) { start = k; reasons = new Set(); }
        (segReasons[k] || []).forEach((r) => reasons.add(r));
      } else if (start !== null) {
        ranges.push(toRange(start, k - 1, segments, [...reasons]));
        start = null;
      }
    }
    return ranges;
  };

  const offTopicRanges = groupRanges('off_topic');
  const reviewRanges = groupRanges('review');
  const offCount = offTopicRanges.reduce((sum, r) => sum + r.segmentCount, 0);
  const offTopicRatio = round(offCount / segments.length);

  let verdict = 'clean';
  if (offTopicRanges.length) verdict = offTopicRatio >= 0.7 ? 'mostly_off_topic' : 'off_topic';
  else if (reviewRanges.length) verdict = 'review';

  return {
    verdict,
    offTopicRatio,
    offTopicRanges,
    reviewRanges,
    keywords,
    coreSpeakers: [...coreSpeakers],
    windows,
    segmentCount: segments.length,
  };
}

module.exports = {
  DEFAULT_MEDIA_CUES,
  DEFAULT_OPTIONS,
  detectOffTopic,
  extractKeywords,
  formatMs,
  parseTranscript,
  tokenize,
};
