// OpenRoom TV home screen, shown in the kiosk browser when no meeting is running.
const $ = (id) => document.getElementById(id);

function tick() {
  const now = new Date();
  $('clock').textContent = now.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  $('date').textContent = now.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
}

const events = new EventSource('/api/events');
events.addEventListener('state', (e) => {
  const { room, call } = JSON.parse(e.data);
  $('room-name').textContent = room.name;
  $('footer').textContent = `${location.host} · v${room.version}`;
  const busy = call.phase !== 'idle' && call.phase !== 'error';
  $('hint').hidden = busy;
  $('call').hidden = !busy;
  $('call').textContent = busy ? `Connexion à ${call.target?.label ?? 'la réunion'}…` : '';
});

tick();
setInterval(tick, 1000);
