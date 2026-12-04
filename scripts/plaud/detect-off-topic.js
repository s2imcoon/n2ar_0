#!/usr/bin/env node
'use strict';

/**
 * 사용법:
 *   node scripts/plaud/detect-off-topic.js <전사 파일(.json|.txt)> [--keywords "행사,예산"] [--window 12] [--summary]
 *   cat transcript.json | node scripts/plaud/detect-off-topic.js - --keywords "행사"
 *
 * 결과는 JSON 으로 표준출력에 쓴다. --summary 를 주면 구간 목록만 사람이 읽기 쉽게 출력한다.
 */

const fs = require('fs');
const { detectOffTopic } = require('./off-topic-detector');

function parseArgs(argv) {
  const args = { file: null, keywords: [], windowSize: undefined, summary: false };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--keywords') args.keywords = (argv[++i] || '').split(',').map((k) => k.trim()).filter(Boolean);
    else if (a === '--window') args.windowSize = Number(argv[++i]);
    else if (a === '--summary') args.summary = true;
    else if (a === '-h' || a === '--help') args.help = true;
    else if (!args.file) args.file = a;
  }
  return args;
}

function summarize(result) {
  const lines = [`판정: ${result.verdict} (무관 비율 ${Math.round(result.offTopicRatio * 100)}%, 발화 ${result.segmentCount}개)`];
  const describe = (r) => `${r.startTime ?? `#${r.startIndex}`} ~ ${r.endTime ?? `#${r.endIndex}`} (발화 ${r.segmentCount}개, 근거: ${r.reasons.join(', ')})`;
  result.offTopicRanges.forEach((r) => lines.push(`  무관: ${describe(r)}`));
  result.reviewRanges.forEach((r) => lines.push(`  검토 필요: ${describe(r)}`));
  return lines.join('\n');
}

function main(argv = process.argv.slice(2)) {
  const args = parseArgs(argv);
  if (args.help || !args.file) {
    process.stderr.write('사용법: detect-off-topic.js <전사 파일|-> [--keywords "a,b"] [--window 12] [--summary]\n');
    return args.help ? 0 : 1;
  }
  const raw = args.file === '-' ? fs.readFileSync(0, 'utf-8') : fs.readFileSync(args.file, 'utf-8');
  const result = detectOffTopic(raw, { keywords: args.keywords, windowSize: args.windowSize || undefined });
  if (args.summary) {
    process.stdout.write(`${summarize(result)}\n`);
  } else {
    process.stdout.write(`${JSON.stringify(result, null, 2)}\n`);
  }
  return 0;
}

if (require.main === module) {
  process.exitCode = main();
}

module.exports = { main, parseArgs, summarize };
