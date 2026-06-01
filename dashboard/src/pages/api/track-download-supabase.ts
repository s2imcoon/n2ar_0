import type { APIRoute } from 'astro';
import { createClient } from '@supabase/supabase-js';
import { jsonResponse, corsResponse } from '../../lib/api/cors';

export const OPTIONS: APIRoute = () => corsResponse('', 204);

export const POST: APIRoute = async ({ request }) => {
  try {
    const { componentType, componentName } = await request.json();

    if (!componentType || !componentName) {
      return jsonResponse({ error: 'componentType과 componentName이 필요합니다' }, 400);
    }

    const supabase = createClient(
      process.env.SUPABASE_URL!,
      process.env.SUPABASE_SERVICE_ROLE_KEY!
    );

    const { error } = await supabase
      .from('component_downloads')
      .insert({ component_type: componentType, component_name: componentName });

    if (error) throw error;

    return jsonResponse({ success: true });
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : '알 수 없는 오류';
    return jsonResponse({ error: message }, 500);
  }
};
