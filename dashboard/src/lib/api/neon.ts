import { neon } from '@neondatabase/serverless';

export function getNeonClient() {
  const url = process.env.NEON_DATABASE_URL;
  if (!url) throw new Error('NEON_DATABASE_URL 환경 변수가 설정되지 않았습니다');
  return neon(url);
}
