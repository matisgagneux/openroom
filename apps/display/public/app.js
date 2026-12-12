// OpenRoom TV home screen, shown in the kiosk browser when no meeting is running.
const $ = (id) => document.getElementById(id);

const PLATFORM = { zoom: 'Zoom', teams: 'Microsoft Teams', meet: 'Google Meet', jitsi: 'Jitsi Meet', webex: 'Webex' };
const STATUS = { idle: 'Disponible', joining: 'Connexion…', 'in-call': 'En réunion', leaving: 'Fin de réunion…', error: 'Disponible' };

let state = null;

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
  $('status-text').textContent = STATUS[call.phase] ?? call.phase;
  $('version').textContent = `v${room.version}`;

  const busy = call.phase === 'joining' || call.phase === 'in-call' || call.phase === 'leaving';
  $('overlay').hidden = !busy;
  if (busy && call.target) {
    $('overlay-platform').textContent = PLATFORM[call.target.platform] ?? call.target.platform;
    $('overlay-platform').dataset.platform = call.target.platform;
    $('overlay-label').textContent = call.target.label;
  }
  tick();
}

function tick() {
  const now = new Date();
  $('clock').textContent = now.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  $('date').textContent = now.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
  const call = state?.call;
  if (!call) return;
  if (call.phase === 'joining') $('overlay-text').textContent = 'Connexion à la réunion…';
  else if (call.phase === 'leaving') $('overlay-text').textContent = 'Fin de la réunion…';
  else if (call.phase === 'in-call') {
    $('overlay-text').textContent = call.startedAt ? `En réunion · ${duration(Date.now() - Date.parse(call.startedAt))}` : 'En réunion';
  }
}

$('address').textContent = `Tablette : ${location.host}/controller`;

const events = new EventSource('/api/events');
events.addEventListener('state', (e) => {
  state = JSON.parse(e.data);
  render();
});

tick();
setInterval(tick, 1000);
