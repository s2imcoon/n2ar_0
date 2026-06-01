'use strict';

const DOCS_URL = 'https://code.claude.com/docs';
const KV_KEY = 'docs_hash';

async function hashContent(text) {
  const encoder = new TextEncoder();
  const data = encoder.encode(text);
  const hashBuffer = await crypto.subtle.digest('SHA-256', data);
  return Array.from(new Uint8Array(hashBuffer))
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('');
}

async function sendTelegramNotification(env, message) {
  const url = `https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`;
  await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ chat_id: env.TELEGRAM_CHAT_ID, text: message, parse_mode: 'HTML' }),
  });
}

export default {
  async scheduled(event, env, ctx) {
    try {
      const res = await fetch(DOCS_URL);
      const html = await res.text();
      const currentHash = await hashContent(html);
      const previousHash = await env.DOCS_KV.get(KV_KEY);

      if (previousHash && previousHash !== currentHash) {
        await sendTelegramNotification(
          env,
          `📄 <b>Claude Code 문서 변경 감지</b>\n\n${DOCS_URL} 페이지가 업데이트되었습니다.`
        );
      }

      await env.DOCS_KV.put(KV_KEY, currentHash);
    } catch (err) {
      console.error('docs-monitor 오류:', err);
    }
  },
};
