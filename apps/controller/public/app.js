// OpenRoom table controller (the "pad"). Plain ES module, no build step.
const $ = (id) => document.getElementById(id);

let state = null;
let pendingCommand = null;

const PIN_KEY = 'openroom.pin';

function pin() {
  return sessionStorage.getItem(PIN_KEY) ?? '';
}

function toast(message) {
  const el = $('toast');
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { el.hidden = true; }, 4000);
}

async function command(body) {
  const res = await fetch('/api/commands', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-OpenRoom-PIN': pin() },
    body: JSON.stringify(body),
  });
  if (res.status === 401) {
    pendingCommand = body;
    $('pin-input').value = '';
    $('pin-dialog').showModal();
    return;
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) toast(data.error ?? 'Action impossible.');
}

function formatDuration(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(s / 3600);
  const m = String(Math.floor((s % 3600) / 60)).padStart(2, '0');
  const sec = String(s % 60).padStart(2, '0');
  return h ? `${h}:${m}:${sec}` : `${m}:${sec}`;
}

const PHASE_TEXT = {
  idle: 'Disponible',
  joining: 'Connexion à la réunion…',
  'in-call': 'En réunion',
  leaving: 'Fin de la réunion…',
  error: 'Erreur',
};

function render() {
  if (!state) return;
  const { room, call } = state;
  $('room-name').textContent = room.name;
  $('status').textContent = PHASE_TEXT[call.phase] ?? call.phase;
  document.body.dataset.phase = call.phase;

  const inCall = call.phase === 'joining' || call.phase === 'in-call' || call.phase === 'leaving';
  $('home').hidden = inCall;
  $('call').hidden = !inCall;

  $('call-label').textContent = call.target?.label ?? '';
  $('mic').setAttribute('aria-pressed', String(call.micMuted));
  $('mic').querySelector('.label').textContent = call.micMuted ? 'Micro coupé' : 'Micro';
  $('camera').setAttribute('aria-pressed', String(call.cameraOff));
  $('camera').querySelector('.label').textContent = call.cameraOff ? 'Caméra coupée' : 'Caméra';
  if (document.activeElement !== $('volume')) $('volume').value = String(call.volume);
  $('volume-value').textContent = `${call.volume} %`;

  if (call.phase === 'error' && call.error) toast(call.error);
  else if (call.phase === 'idle' && call.error) toast(call.error);
}

function tick() {
  $('clock').textContent = new Date().toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  const started = state?.call.startedAt;
  $('call-timer').textContent = started && state.call.phase === 'in-call' ? formatDuration(Date.now() - Date.parse(started)) : '';
}

function connect() {
  const events = new EventSource('/api/events');
  events.addEventListener('state', (e) => {
    state = JSON.parse(e.data);
    render();
  });
  events.addEventListener('error', () => {
    $('status').textContent = 'Connexion perdue, nouvelle tentative…';
  });
}

$('join-form').addEventListener('submit', (e) => {
  e.preventDefault();
  const input = $('join-input').value.trim();
  if (input) command({ type: 'join', input }).then(() => { $('join-input').value = ''; });
});
$('mic').addEventListener('click', () => command({ type: 'set-mic', muted: !state?.call.micMuted }));
$('camera').addEventListener('click', () => command({ type: 'set-camera', off: !state?.call.cameraOff }));
$('leave').addEventListener('click', () => command({ type: 'leave' }));
$('volume').addEventListener('input', () => { $('volume-value').textContent = `${$('volume').value} %`; });
$('volume').addEventListener('change', () => command({ type: 'set-volume', volume: Number($('volume').value) }));

$('pin-form').addEventListener('submit', () => {
  sessionStorage.setItem(PIN_KEY, $('pin-input').value);
  const retry = pendingCommand;
  pendingCommand = null;
  if (retry) command(retry);
});
$('pin-cancel').addEventListener('click', () => {
  pendingCommand = null;
  $('pin-dialog').close();
});

connect();
tick();
setInterval(tick, 1000);
