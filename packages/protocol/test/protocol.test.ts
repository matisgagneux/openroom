import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseCommand } from '#protocol';

test('accepts valid commands', () => {
  assert.deepEqual(parseCommand({ type: 'join', input: '  https://meet.jit.si/x ' }), {
    ok: true,
    command: { type: 'join', input: 'https://meet.jit.si/x' },
  });
  assert.deepEqual(parseCommand({ type: 'set-volume', volume: 42.6 }), {
    ok: true,
    command: { type: 'set-volume', volume: 43 },
  });
  assert.equal(parseCommand({ type: 'leave' }).ok, true);
});

test('rejects malformed commands', () => {
  for (const bad of [null, [], 'join', {}, { type: 'join' }, { type: 'join', input: '' }, { type: 'set-mic', muted: 'yes' },
    { type: 'set-volume', volume: 101 }, { type: 'set-volume', volume: Number.NaN }, { type: 'reboot' },
    { type: 'join', input: 'x'.repeat(5000) }]) {
    assert.equal(parseCommand(bad).ok, false, JSON.stringify(bad));
  }
});
