import { createServer, type IncomingMessage, type Server, type ServerResponse } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize, resolve, sep } from 'node:path';
import { timingSafeEqual } from 'node:crypto';
import { parseCommand } from '#protocol';
import type { Room } from './room.ts';

const MAX_BODY_BYTES = 16 * 1024;

const MIME: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.json': 'application/json',
  '.png': 'image/png',
  '.webmanifest': 'application/manifest+json',
};

const SECURITY_HEADERS = {
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer',
  'X-Frame-Options': 'DENY',
  'Content-Security-Policy':
    "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'",
};

export interface ServerOptions {
  room: Room;
  /** Folder name → absolute path of static files, e.g. { controller: '/…/public' } */
  staticRoots: Record<string, string>;
  pin?: string;
}

function send(res: ServerResponse, status: number, body: unknown) {
  res.writeHead(status, { ...SECURITY_HEADERS, 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
  res.end(JSON.stringify(body));
}

function pinMatches(expected: string | undefined, given: string | string[] | undefined): boolean {
  if (!expected) return true;
  if (typeof given !== 'string') return false;
  const a = Buffer.from(expected);
  const b = Buffer.from(given);
  return a.length === b.length && timingSafeEqual(a, b);
}

async function readJson(req: IncomingMessage): Promise<unknown> {
  const type = req.headers['content-type'] ?? '';
  if (!type.startsWith('application/json')) throw new HttpError(415, 'Content-Type must be application/json.');
  let size = 0;
  const chunks: Buffer[] = [];
  for await (const chunk of req) {
    size += (chunk as Buffer).length;
    if (size > MAX_BODY_BYTES) throw new HttpError(413, 'Request body too large.');
    chunks.push(chunk as Buffer);
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch {
    throw new HttpError(400, 'Invalid JSON.');
  }
}

class HttpError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function serveStatic(res: ServerResponse, root: string, relPath: string) {
  const base = resolve(root);
  const file = resolve(base, normalize(relPath === '' || relPath.endsWith('/') ? `${relPath}index.html` : relPath));
  if (file !== base && !file.startsWith(base + sep)) return send(res, 404, { error: 'Not found' });
  try {
    const data = await readFile(file);
    res.writeHead(200, { ...SECURITY_HEADERS, 'Content-Type': MIME[extname(file)] ?? 'application/octet-stream' });
    res.end(data);
  } catch {
    send(res, 404, { error: 'Not found' });
  }
}

export function createAgentServer({ room, staticRoots, pin }: ServerOptions): Server {
  const subscribers = new Set<ServerResponse>();

  room.on('change', (state) => {
    const frame = `event: state\ndata: ${JSON.stringify(state)}\n\n`;
    for (const res of subscribers) res.write(frame);
  });

  // Keep idle proxies and tablets from closing the event stream.
  const heartbeat = setInterval(() => {
    for (const res of subscribers) res.write(': ping\n\n');
  }, 20_000);
  heartbeat.unref();

  const server = createServer(async (req, res) => {
    try {
      const url = new URL(req.url ?? '/', 'http://localhost');
      const path = url.pathname;

      if (req.method === 'GET' && path === '/') {
        res.writeHead(302, { Location: '/controller/' });
        return res.end();
      }
      if (req.method === 'GET' && path === '/healthz') return send(res, 200, { ok: true });
      if (req.method === 'GET' && path === '/api/state') return send(res, 200, room.getState());

      if (req.method === 'GET' && path === '/api/events') {
        res.writeHead(200, {
          ...SECURITY_HEADERS,
          'Content-Type': 'text/event-stream',
          'Cache-Control': 'no-store',
          Connection: 'keep-alive',
        });
        res.write(`event: state\ndata: ${JSON.stringify(room.getState())}\n\n`);
        subscribers.add(res);
        req.on('close', () => subscribers.delete(res));
        return;
      }

      if (path === '/api/commands') {
        if (req.method !== 'POST') return send(res, 405, { error: 'Use POST.' });
        if (!pinMatches(pin, req.headers['x-openroom-pin'])) return send(res, 401, { error: 'Wrong or missing PIN.' });
        const parsed = parseCommand(await readJson(req));
        if (!parsed.ok) return send(res, 400, { error: parsed.error });
        const result = await room.apply(parsed.command);
        return send(res, result.ok ? 200 : 409, result);
      }

      if (req.method === 'GET') {
        const [, folder, ...rest] = path.split('/');
        const root = folder ? staticRoots[folder] : undefined;
        if (root) {
          if (rest.length === 0) {
            res.writeHead(301, { Location: `/${folder}/` });
            return res.end();
          }
          return serveStatic(res, root, decodeURIComponent(rest.join('/')));
        }
      }
      send(res, 404, { error: 'Not found' });
    } catch (err) {
      if (err instanceof HttpError) return send(res, err.status, { error: err.message });
      console.error(err);
      send(res, 500, { error: 'Internal error' });
    }
  });

  server.on('close', () => {
    clearInterval(heartbeat);
    for (const res of subscribers) res.end();
  });
  return server;
}

export function staticRootsFrom(repoRoot: string): Record<string, string> {
  return {
    controller: join(repoRoot, 'apps/controller/public'),
    display: join(repoRoot, 'apps/display/public'),
  };
}
