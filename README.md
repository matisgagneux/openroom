# OpenRoom

**Logiciel libre de salle de réunion, multi-plateforme.**
Transformez un mini-PC ou un Raspberry Pi 5, une TV et une caméra USB en système de visioconférence
pilotable depuis une tablette — comme une Neat Bar avec Zoom Rooms ou Teams Rooms, mais ouvert,
auto-hébergé et sans abonnement.

*Open-source, multi-platform meeting room software for Linux appliances. [English below](#english).*

> ⚠️ **Statut : prototype (M0).** L'agent, l'API et l'interface tablette fonctionnent en mode simulé.
> Le pilote Chromium (vraie réunion sur la TV) est écrit mais **pas encore testé sur du vrai matériel**.
> Voir la [feuille de route](docs/roadmap.md).

## Ce que ça fait

| Élément | Équivalent Neat / Zoom Rooms | État |
|---|---|---|
| **Agent de salle** (`apps/agent`) — tourne sur l'appareil, pilote l'appel, la TV, le son | Logiciel de la Neat Bar | ✅ simulé · 🧪 Chromium non testé |
| **Contrôleur de table** (`apps/controller`) — tablette ou navigateur | Neat Pad (mode contrôleur) | ✅ |
| **Écran TV** (`apps/display`) — accueil quand la salle est libre | Écran d'accueil Zoom Rooms | ✅ |
| **Connecteurs** (`packages/connectors`) — Zoom, Teams, Meet, Jitsi | Zoom Rooms / Teams Rooms | ✅ reconnaissance des liens |
| Panneau de porte (réservation) | Neat Pad (mode planning) | 🔜 M2 |
| Console de flotte | Neat Pulse / Zoom Device Management | 🔜 M5 |

Plateformes : **Zoom**, **Microsoft Teams**, **Google Meet**, **Jitsi Meet** (public ou auto-hébergé).
Webex est reconnu mais renvoyé vers le futur « mode laptop ».

## Démarrer en 30 secondes (mode simulé)

Prérequis : Node.js ≥ 22.18. **Aucune dépendance à installer pour lancer l'agent.**

```bash
git clone https://github.com/matisgagneux/openroom.git
cd openroom
OPENROOM_ROOM_NAME="Salle Everest" npm start
```

Puis ouvrez :
- `http://127.0.0.1:8080/controller/` — la tablette
- `http://127.0.0.1:8080/display/` — l'écran TV

Collez un lien Zoom, Teams, Meet ou Jitsi dans la tablette : la salle passe « En réunion ».

## Sur une vraie salle (expérimental)

```bash
OPENROOM_DRIVER=chromium \
OPENROOM_HOST=0.0.0.0 \
OPENROOM_PIN=2468 \
OPENROOM_ROOM_NAME="Salle Everest" \
npm start
```

Chromium s'ouvre en plein écran sur la TV ; la tablette (même réseau) pilote la salle via
`http://<ip-de-la-salle>:8080/controller/`. Détails : [docs/architecture.md](docs/architecture.md).

### Configuration

| Variable | Défaut | Rôle |
|---|---|---|
| `OPENROOM_ROOM_NAME` | `Salle de réunion` | Nom affiché |
| `OPENROOM_HOST` | `127.0.0.1` | Interface d'écoute (`0.0.0.0` pour la tablette) |
| `OPENROOM_PORT` | `8080` | Port HTTP |
| `OPENROOM_PIN` | *(aucun)* | Code à 4–8 chiffres exigé pour piloter la salle |
| `OPENROOM_DRIVER` | `simulated` | `simulated` ou `chromium` |
| `OPENROOM_JITSI_DOMAINS` | *(vide)* | Domaines Jitsi auto-hébergés, séparés par des virgules |
| `OPENROOM_CHROMIUM_PATH` | `chromium` | Binaire Chromium |

## Développer

```bash
npm install        # uniquement pour TypeScript (vérification de types)
npm run check      # typecheck + tests
npm run dev        # agent simulé avec rechargement automatique
```

Le code est en TypeScript exécuté **directement par Node.js** (sans étape de build).
Lire [CONTRIBUTING.md](CONTRIBUTING.md) avant d'ouvrir une PR.

## Licence

[Apache-2.0](LICENSE). Zoom, Microsoft Teams, Google Meet, Webex et Neat sont des marques de leurs
propriétaires respectifs ; OpenRoom n'est ni affilié ni approuvé par eux.

---

## English

OpenRoom turns a mini-PC or Raspberry Pi 5, a TV and a USB camera into a meeting room you control from a
tablet — like a Neat Bar running Zoom Rooms or Teams Rooms, but open source, self-hosted and
subscription-free. It joins **Zoom, Microsoft Teams, Google Meet and Jitsi** meetings.

Quick start: `OPENROOM_ROOM_NAME="Everest" npm start`, then open `/controller/` and `/display/`.
Status: early prototype — see [docs/roadmap.md](docs/roadmap.md).
