import { test } from 'node:test';
import assert from 'node:assert/strict';
import { resolveMeeting } from '#connectors';

function target(input: string, options = {}) {
  const result = resolveMeeting(input, options);
  assert.ok(result.ok, `expected ${input} to resolve, got ${JSON.stringify(result)}`);
  return result.target;
}

test('Zoom link with password goes to the web client', () => {
  const t = target('https://us02web.zoom.us/j/81234567890?pwd=abc123');
  assert.equal(t.platform, 'zoom');
  assert.equal(t.meetingId, '81234567890');
  assert.equal(t.joinUrl, 'https://app.zoom.us/wc/join/81234567890?pwd=abc123');
  assert.equal(t.label, 'Zoom 812 3456 7890');
});

test('bare Zoom meeting ID with spaces', () => {
  const t = target('812 3456 7890');
  assert.equal(t.platform, 'zoom');
  assert.equal(t.meetingId, '81234567890');
});

test('Zoom personal link is opened as-is', () => {
  assert.equal(target('https://zoom.us/my/alice').joinUrl, 'https://zoom.us/my/alice');
});

test('Teams meetup-join link', () => {
  const link = 'https://teams.microsoft.com/l/meetup-join/19%3ameeting_abc%40thread.v2/0?context=%7b%7d';
  const t = target(link);
  assert.equal(t.platform, 'teams');
  assert.equal(t.joinUrl, link);
});

test('Teams short meet link exposes the meeting ID', () => {
  const t = target('https://teams.microsoft.com/meet/123456789012?p=xyz');
  assert.equal(t.platform, 'teams');
  assert.equal(t.meetingId, '123456789012');
});

test('Google Meet link and bare code', () => {
  assert.equal(target('https://meet.google.com/abc-defg-hij?authuser=1').joinUrl, 'https://meet.google.com/abc-defg-hij');
  assert.equal(target('ABC-DEFG-HIJ').joinUrl, 'https://meet.google.com/abc-defg-hij');
});

test('link typed without https:// still works', () => {
  assert.equal(target('meet.google.com/abc-defg-hij').platform, 'meet');
});

test('public Jitsi and self-hosted Jitsi domains', () => {
  assert.equal(target('https://meet.jit.si/MyTeamStandup').meetingId, 'MyTeamStandup');
  assert.equal(target('https://visio.example.fr/Comite', { jitsiDomains: ['visio.example.fr'] }).platform, 'jitsi');
  assert.equal(resolveMeeting('https://visio.example.fr/Comite').ok, false);
});

test('Webex is recognised but sent to laptop mode', () => {
  const r = resolveMeeting('https://acme.webex.com/meet/bob');
  assert.equal(r.ok, false);
  assert.equal(!r.ok && r.reason, 'unsupported');
});

test('insecure and dangerous schemes are refused', () => {
  for (const bad of ['http://meet.google.com/abc-defg-hij', 'javascript:alert(1)', 'file:///etc/passwd']) {
    const r = resolveMeeting(bad);
    assert.equal(r.ok, false, bad);
    assert.equal(!r.ok && r.reason, 'insecure', bad);
  }
});

test('look-alike hosts are not trusted', () => {
  assert.equal(resolveMeeting('https://zoom.us.evil.com/j/81234567890').ok, false);
  assert.equal(resolveMeeting('https://evilzoom.us/j/81234567890').ok, false);
});

test('random text is unrecognised', () => {
  const r = resolveMeeting('hello');
  assert.equal(!r.ok && r.reason, 'unrecognised');
});
