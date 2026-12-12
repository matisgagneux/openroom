import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { AddressInfo } from 'node:net';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import { Room } from '../src/room.ts';
import { SimulatedDriver } from '../src/drivers/simulated.ts';
import { createAgentServer, staticRootsFrom } from '../src/server.ts';

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '../../..');

function makeRoom() {
  const driver = new SimulatedDriver({ delayMs: 0 });
  const room = new Room({ id: 'test', name: 'Salle Test', version: '0.0.0' }, driver);
  return { room, driver };
}

test('join → mute → leave updates state and drives the driver', async () => {
  const { room, driver } = makeRoom();
  const joined = await room.apply({ type: 'join', input: 'https://meet.google.com/abc-defg-hij' });
  assert.ok(joined.ok);
  assert.equal(joined.state.call.phase, 'in-call');
  assert.equal(joined.state.call.target?.platform, 'meet');

  await room.apply({ type: 'set-mic', muted: true });
  assert.equal(room.getState().call.micMuted, true);

  const left = await room.apply({ type: 'leave' });
  assert.ok(left.ok);
  assert.equal(left.state.call.phase, 'idle');
  assert.equal(left.state.call.target, undefined);
  assert.deepEqual(driver.log, ['join meet https://meet.google.com/abc-defg-hij', 'mic muted', 'leave']);
});

test('cannot join twice, unknown links are refused', async () => {
  const { room } = makeRoom();
  assert.equal((await room.apply({ type: 'join', input: 'nonsense' })).ok, false);
  assert.equal(room.getState().call.phase, 'idle');
  await room.apply({ type: 'join', input: '812 3456 7890' });
  const second = await room.apply({ type: 'join', input: 'https://meet.jit.si/Other' });
  assert.equal(second.ok, false);
});

test('meeting ended remotely returns the room to idle with a reason', async () => {
  const { room, driver } = makeRoom();
  await room.apply({ type: 'join', input: 'https://meet.jit.si/Standup' });
  driver.simulateRemoteEnd('Host ended the meeting');
  const { call } = room.getState();
  assert.equal(call.phase, 'idle');
  assert.equal(call.error, 'Host ended the meeting');
});

test('concurrent commands are serialised', async () => {
  const driver = new SimulatedDriver({ delayMs: 20 });
  const room = new Room({ id: 't', name: 't', version: '0' }, driver);
  const results = await Promise.all([
    room.apply({ type: 'join', input: 'https://meet.jit.si/A' }),
    room.apply({ type: 'join', input: 'https://meet.jit.si/B' }),
  ]);
  assert.deepEqual(results.map((r) => r.ok), [true, false]);
});

async function withServer(pin: string | undefined, fn: (base: string) => Promise<void>) {
  const { room } = makeRoom();
  const server = createAgentServer({ room, staticRoots: staticRootsFrom(repoRoot), ...(pin ? { pin } : {}) });
  await new Promise<void>((r) => server.listen(0, '127.0.0.1', r));
  const { port } = server.address() as AddressInfo;
  try {
    await fn(`http://127.0.0.1:${port}`);
  } finally {
    server.closeAllConnections();
    await new Promise((r) => server.close(r));
  }
}

const post = (base: string, body: unknown, headers: Record<string, string> = {}) =>
  fetch(`${base}/api/commands`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body) });

test('HTTP API: state, commands, validation', async () => {
  await withServer(undefined, async (base) => {
    const state = await (await fetch(`${base}/api/state`)).json();
    assert.equal(state.room.name, 'Salle Test');

    const join = await post(base, { type: 'join', input: 'https://meet.jit.si/Daily' });
    assert.equal(join.status, 200);
    assert.equal((await join.json()).state.call.phase, 'in-call');

    assert.equal((await post(base, { type: 'reboot' })).status, 400);
    const wrongType = await fetch(`${base}/api/commands`, { method: 'POST', body: '{"type":"leave"}' });
    assert.equal(wrongType.status, 415);
  });
});

test('HTTP API: PIN is enforced when configured', async () => {
  await withServer('2468', async (base) => {
    assert.equal((await post(base, { type: 'leave' })).status, 401);
    assert.equal((await post(base, { type: 'leave' }, { 'X-OpenRoom-PIN': '1111' })).status, 401);
    assert.equal((await post(base, { type: 'leave' }, { 'X-OpenRoom-PIN': '2468' })).status, 200);
  });
});

test('static files are served with security headers, traversal is blocked', async () => {
  await withServer(undefined, async (base) => {
    const page = await fetch(`${base}/controller/`);
    assert.equal(page.status, 200);
    assert.match(page.headers.get('content-security-policy') ?? '', /default-src 'self'/);
    assert.match(await page.text(), /Rejoindre une réunion/);

    for (const evil of ['/controller/..%2F..%2F..%2Fpackage.json', '/controller/%2e%2e/%2e%2e/%2e%2e/package.json']) {
      assert.equal((await fetch(`${base}${evil}`)).status, 404, evil);
    }
  });
});

test('event stream pushes state changes', async () => {
  await withServer(undefined, async (base) => {
    const controller = new AbortController();
    const res = await fetch(`${base}/api/events`, { signal: controller.signal });
    const reader = res.body!.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    const readUntil = async (needle: string) => {
      while (!buffer.includes(needle)) {
        const { value, done } = await reader.read();
        if (done) throw new Error('stream closed');
        buffer += decoder.decode(value);
      }
    };
    await readUntil('"phase":"idle"');
    await post(base, { type: 'join', input: 'https://meet.jit.si/Live' });
    await readUntil('"phase":"in-call"');
    controller.abort();
  });
});
