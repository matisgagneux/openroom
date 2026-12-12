// OpenRoom table controller (the "pad"). Plain ES module, no build step.
const $ = (id) => document.getElementById(id);

const PIN_KEY = 'openroom.pin';
const PLATFORM = { zoom: 'Zoom', teams: 'Microsoft Teams', meet: 'Google Meet', jitsi: 'Jitsi Meet', webex: 'Webex' };
const STATUS = { idle: 'Disponible', joining: 'Connexion…', 'in-call': 'En réunion', leaving: 'Fin de réunion…', error: 'Disponible' };

let state = null;
let view = 'home';
let pendingCommand = null;
let lastError = null;

const pin = () => sessionStorage.getItem(PIN_KEY) ?? '';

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
    return false;
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) toast(data.error ?? 'Action impossible.');
  return res.ok;
}

/** Instant feedback only; the room agent makes the real decision. */
function detectPlatform(input) {
  const s = input.trim().toLowerCase();
  if (!s) return null;
  if (/(^|\.)zoom(gov)?\.(us|com)(\/|$)/.test(s.replace(/^https?:\/\//, '')) || /^\d[\d\s-]{8,13}$/.test(s)) return 'zoom';
  if (/teams\.(microsoft|live)\./.test(s)) return 'teams';
  if (/meet\.google\.com/.test(s) || /^[a-z]{3}-[a-z]{4}-[a-z]{3}$/.test(s)) return 'meet';
  if (/meet\.jit\.si/.test(s)) return 'jitsi';
  if (/webex\.com/.test(s)) return 'webex';
  return null;
}

function updateDetected() {
  const platform = detectPlatform($('join-input').value);
  const el = $('detected');
  if (platform) {
    el.dataset.platform = platform;
    el.textContent = platform === 'webex' ? 'Webex : pas encore pris en charge' : `${PLATFORM[platform]} détecté`;
  } else {
    delete el.dataset.platform;
    el.textContent = 'Zoom, Microsoft Teams, Google Meet et Jitsi sont détectés automatiquement.';
  }
}

function showView(name) {
  view = name;
  document.body.dataset.view = name;
  $('home').hidden = name !== 'home';
  $('join').hidden = name !== 'join';
  $('call').hidden = name !== 'call';
}

function duration(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(s / 3600);
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0');
  const ss = String(s % 60).padStart(2, '0');
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

function render() {
  if (!state) return;
  const { room, call } = state;
  document.body.dataset.phase = call.phase;
  $('room-name').textContent = room.name;
  $('status').textContent = STATUS[call.phase] ?? call.phase;

  const inCall = call.phase === 'joining' || call.phase === 'in-call' || call.phase === 'leaving';
  if (inCall) showView('call');
  else if (view === 'call') showView('home');

  if (call.target) {
    $('call-platform').textContent = PLATFORM[call.target.platform] ?? call.target.platform;
    $('call-platform').dataset.platform = call.target.platform;
    $('call-label').textContent = call.target.label;
  }

  $('mic').setAttribute('aria-pressed', String(call.micMuted));
  $('mic-icon').setAttribute('href', `icons.svg#${call.micMuted ? 'mic-off' : 'mic'}`);
  $('mic').querySelector('.ctrl-label').textContent = call.micMuted ? 'Réactiver' : 'Micro';
  $('camera').setAttribute('aria-pressed', String(call.cameraOff));
  $('camera-icon').setAttribute('href', `icons.svg#${call.cameraOff ? 'video-off' : 'video'}`);
  $('camera').querySelector('.ctrl-label').textContent = call.cameraOff ? 'Activer' : 'Caméra';
  if (document.activeElement !== $('volume')) $('volume').value = String(call.volume);
  $('volume-value').textContent = `${call.volume}`;

  if (call.error && call.error !== lastError) toast(call.error);
  lastError = call.error ?? null;
  tick();
}

function tick() {
  const now = new Date();
  $('clock').textContent = now.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  $('agenda-date').textContent = now.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
  const call = state?.call;
  let text = '';
  if (call?.phase === 'joining') text = 'Connexion en cours…';
  else if (call?.phase === 'leaving') text = 'Fin de la réunion…';
  else if (call?.phase === 'in-call' && call.startedAt) text = duration(Date.now() - Date.parse(call.startedAt));
  $('call-timer').textContent = text;
}

function connect() {
  const events = new EventSource('/api/events');
  events.addEventListener('state', (e) => {
    state = JSON.parse(e.data);
    render();
  });
  events.addEventListener('error', () => { $('status').textContent = 'Connexion perdue…'; });
}

// Home
$('tile-join').addEventListener('click', () => {
  showView('join');
  $('join-input').focus();
});

// Join
$('join-back').addEventListener('click', () => showView('home'));
$('join-input').addEventListener('input', updateDetected);
$('join-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const input = $('join-input').value.trim();
  if (!input) return;
  if (await command({ type: 'join', input })) {
    $('join-input').value = '';
    updateDetected();
  }
});
document.querySelector('.keypad').addEventListener('click', (e) => {
  const key = e.target.closest('button')?.dataset.key;
  if (!key) return;
  const input = $('join-input');
  input.value = key === 'del' ? input.value.slice(0, -1) : input.value + key;
  updateDetected();
});

// In call
$('mic').addEventListener('click', () => command({ type: 'set-mic', muted: !state?.call.micMuted }));
$('camera').addEventListener('click', () => command({ type: 'set-camera', off: !state?.call.cameraOff }));
$('leave').addEventListener('click', () => command({ type: 'leave' }));
$('volume').addEventListener('input', () => { $('volume-value').textContent = $('volume').value; });
$('volume').addEventListener('change', () => command({ type: 'set-volume', volume: Number($('volume').value) }));

// PIN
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
