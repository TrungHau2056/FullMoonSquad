// Receives tester feedback from the demo and stores each note as a private JSON file in Vercel Blob.
import { randomUUID } from 'node:crypto';
import { put } from '@vercel/blob';

const screens = new Set(['bat-dau', 'hom-nay', 'viec', 'don-hang', 'don', 'kenh', 'nhat-ky', 'cai-dat']);
const shops = new Set(['MCH-011', 'MCH-015', 'MCH-018']);
const roles = new Set(['acc', 'own', 'rm']);
const MAX = 8192;

export default {
  async fetch(request) {
    if (request.method !== 'POST') {
      return Response.json({ error: 'Method not allowed' }, { status: 405, headers: { Allow: 'POST' } });
    }
    if (request.headers.get('origin') !== new URL(request.url).origin) {
      return Response.json({ error: 'Invalid origin' }, { status: 403 });
    }
    let body;
    try {
      const text = await request.text();
      if (Buffer.byteLength(text) > MAX) return Response.json({ error: 'Too large' }, { status: 413 });
      body = JSON.parse(text);
    } catch {
      return Response.json({ error: 'Invalid JSON' }, { status: 400 });
    }
    const { screen, shop, role, order, name, message } = body ?? {};
    const note = typeof message === 'string' ? message.trim() : '';
    const who = typeof name === 'string' ? name.trim() : '';
    if (!screens.has(screen) || !shops.has(shop) || !roles.has(role) ||
        (order !== null && (typeof order !== 'string' || !/^ORD-\d{5}$/.test(order))) ||
        note.length < 3 || note.length > 2000 || who.length > 60) {
      return Response.json({ error: 'Invalid fields' }, { status: 400 });
    }
    const id = randomUUID();
    const createdAt = new Date().toISOString();
    try {
      await put(`feedback/${createdAt.slice(0, 10)}/${createdAt.slice(11, 19).replaceAll(':', '')}-${id.slice(0, 8)}.json`,
        JSON.stringify({ id, createdAt, screen, shop, role, order, name: who, message: note }),
        { access: 'private', contentType: 'application/json', addRandomSuffix: false });
    } catch (error) {
      console.error('Feedback storage failed', error?.name);
      return Response.json({ error: 'Storage unavailable' }, { status: 503 });
    }
    return Response.json({ id }, { status: 201, headers: { 'Cache-Control': 'no-store' } });
  },
};
