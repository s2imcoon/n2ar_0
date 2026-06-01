'use strict';

// 매주 일요일 14:00 UTC (칠레 시간 오전 11시) 에 KPI 리포트 전송

async function collectGitHub(env) {
  try {
    const res = await fetch('https://api.github.com/repos/s2imcoon/n2ar_0', {
      headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, 'User-Agent': 'pulse-worker' },
    });
    const data = await res.json();
    return { stars: data.stargazers_count, forks: data.forks_count };
  } catch {
    return null;
  }
}

async function collectSupabase(env) {
  try {
    const res = await fetch(`${env.SUPABASE_URL}/rest/v1/component_downloads?select=count`, {
      headers: {
        apikey: env.SUPABASE_SERVICE_ROLE_KEY,
        Authorization: `Bearer ${env.SUPABASE_SERVICE_ROLE_KEY}`,
        Prefer: 'count=exact',
      },
    });
    const count = res.headers.get('content-range')?.split('/')[1] ?? '?';
    return { total_downloads: count };
  } catch {
    return null;
  }
}

function formatReport({ github, supabase, date }) {
  const lines = [`📊 <b>주간 KPI 리포트</b> — ${date}\n`];

  if (github) {
    lines.push(`⭐ GitHub Stars: ${github.stars}`);
    lines.push(`🍴 Forks: ${github.forks}`);
  } else {
    lines.push('⚠️ GitHub: 데이터 없음');
  }

  if (supabase) {
    lines.push(`📥 총 다운로드: ${supabase.total_downloads}`);
  } else {
    lines.push('⚠️ Supabase: 데이터 없음');
  }

  return lines.join('\n');
}

async function sendTelegram(env, message) {
  await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ chat_id: env.TELEGRAM_CHAT_ID, text: message, parse_mode: 'HTML' }),
  });
}

export default {
  async scheduled(event, env) {
    const [github, supabase] = await Promise.all([
      collectGitHub(env),
      collectSupabase(env),
    ]);

    const date = new Date().toISOString().split('T')[0];
    const report = formatReport({ github, supabase, date });
    await sendTelegram(env, report);
  },

  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === 'POST' && url.pathname === '/trigger') {
      const authHeader = request.headers.get('Authorization');
      if (authHeader !== `Bearer ${env.TRIGGER_SECRET}`) {
        return new Response('Unauthorized', { status: 401 });
      }
      await this.scheduled(null, env);
      return new Response('리포트 전송 완료', { status: 200 });
    }
    return new Response('Not Found', { status: 404 });
  },
};
