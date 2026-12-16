import { randomUUID } from 'node:crypto';
import { put } from '@vercel/blob';

const screens = new Set(['setup', 'tq', 'ds', 'cd', 'nk', 'ng']);
const shops = new Set(['MCH-011', 'MCH-015', 'MCH-018']);
const blocks = new Set([
  'channels','team','connect','source0','source1','source2','first-run','screen', 'assistant', 'metrics', 'next-step', 'approval-queue', 'monitoring',
  'order-list', 'order-detail', 'evidence', 'proposal', 'audit', 'sources',
]);

export default {
  async fetch(request) {
    if (request.method !== 'POST') {
      return Response.json({ error: 'Method not allowed' }, { status: 405, headers: { Allow: 'POST' } });
    }
    const origin = request.headers.get('origin');
    if (!origin || (origin !== new URL(request.url).origin && origin !== 'https://h4b-full-moon-squad.vercel.app')) {
      return Response.json({ error: 'Invalid origin' }, { status: 403 });
    }
    if (Number(request.headers.get('content-length')) > 8192) {
      return Response.json({ error: 'Submission too large' }, { status: 413 });
    }

    let payload;
    try {
      const body = await request.text();
      if (Buffer.byteLength(body) > 8192) return Response.json({ error: 'Submission too large' }, { status: 413 });
      payload = JSON.parse(body);
    } catch {
      return Response.json({ error: 'Invalid JSON' }, { status: 400 });
    }
    const { screen, block, shop, order, message } = payload ?? {};
    const note = typeof message === 'string' ? message.trim() : '';
    if (!screens.has(screen) || !blocks.has(block) || !shops.has(shop) ||
        (order !== null && (typeof order !== 'string' || !/^(?:ORD-\d{5}|MOCK-\d{3})$/.test(order))) ||
        note.length < 3 || note.length > 1000) {
      return Response.json({ error: 'Invalid feedback fields' }, { status: 400 });
    }

    const id = randomUUID();
    const createdAt = new Date().toISOString();
    try {
      await put(`feedback/${createdAt.slice(0, 10)}/${id}.json`,
        JSON.stringify({ id, createdAt, screen, block, shop, order, message: note }),
        { access: 'private', contentType: 'application/json', addRandomSuffix: false });
    } catch (error) {
      console.error('Feedback storage failed', error.name);
      return Response.json({ error: 'Storage unavailable' }, { status: 503 });
    }
    return Response.json({ id }, { status: 201, headers: { 'Cache-Control': 'no-store' } });
  },
};
