# Architecture

## Vue d'ensemble

```
┌─────────────────────────── Appareil de salle (mini-PC / Pi 5) ───────────────────────────┐
│                                                                                            │
│   ┌──────────────┐   CDP (127.0.0.1)   ┌────────────────────────────┐   HDMI   ┌──────┐   │
│   │  Agent        │ ──────────────────▶ │ Chromium kiosque (Wayland)  │ ───────▶ │  TV  │   │
│   │  (Node.js)    │                     │ Zoom / Teams / Meet / Jitsi │          └──────┘   │
│   │               │                     └────────────────────────────┘                     │
│   │  Room (état)  │──▶ PipeWire (volume)      Caméra + micro USB (UVC / USB Audio)         │
│   │  Connecteurs  │──▶ HDMI-CEC (M1)                                                       │
│   │  HTTP + SSE   │                                                                        │
│   └──────┬───────┘                                                                         │
└──────────┼─────────────────────────────────────────────────────────────────────────────────┘
           │ HTTP(S) local : /api/state · /api/events (SSE) · /api/commands
   ┌───────┴────────┬─────────────────────┐
   ▼                ▼                     ▼
Tablette de table  Panneau de porte     Console de flotte (optionnelle, auto-hébergée)
(apps/controller)  (M2)                 (M5)
```

## Principes

1. **La salle fonctionne seule.** Aucun serveur central obligatoire. La console de flotte est un plus,
   jamais une dépendance.
2. **Un seul état, une seule porte d'entrée.** `Room` détient l'état ; tout changement passe par
   `room.apply(command)`, sérialisé. Les écrans s'abonnent au flux SSE.
3. **Multi-plateforme par les connecteurs.** Un connecteur reconnaît un lien / ID et produit une
   `MeetingTarget`. Le pilote ouvre cette cible. Ajouter une plateforme = un connecteur + ses raccourcis.
4. **Pilotes interchangeables.** `SimulatedDriver` (dev, CI, démo) et `ChromiumDriver` (production)
   implémentent la même interface `MeetingDriver`.
5. **Zéro dépendance d'exécution.** L'agent n'utilise que la bibliothèque standard de Node.js :
   surface d'attaque réduite, installation hors-ligne simple, audit facile.

## Modules

| Chemin | Rôle |
|---|---|
| `packages/protocol` | Types partagés (`RoomState`, `Command`) et validation des commandes entrantes |
| `packages/connectors` | Reconnaissance Zoom / Teams / Meet / Jitsi / Webex, normalisation des URL |
| `apps/agent` | Service de salle : état, API HTTP/SSE, pilotes |
| `apps/controller` | Interface tablette (HTML/CSS/JS sans build) |
| `apps/display` | Écran d'accueil de la TV |

## Pourquoi un navigateur plutôt que les SDK ?

Les clients web de Zoom, Teams, Meet et Jitsi tournent tous dans Chromium. Un seul moteur d'affichage
couvre les quatre plateformes, sans SDK propriétaire ni compte développeur. Limites connues :
- Zoom Web Client offre moins de fonctions que l'app native ; le **Meeting SDK** Zoom pourra être un
  second connecteur plus tard.
- Les raccourcis clavier sont des *bascules* : l'agent mémorise l'état micro/caméra ; un changement fait
  directement dans la page (ex. l'hôte coupe le micro) peut désynchroniser l'affichage. Correctif prévu :
  lire l'état réel dans la page via CDP (M1).

## Sécurité (état actuel)

- Port DevTools de Chromium lié à `127.0.0.1` uniquement.
- `OPENROOM_PIN` protège les commandes (comparaison à temps constant).
- Corps de requête limité à 16 Ko, JSON obligatoire, validation stricte des commandes.
- Seuls les liens `https://` sont acceptés ; les domaines sont vérifiés (pas de `zoom.us.evil.com`).
- En-têtes CSP stricts, pas de script inline, protection contre la traversée de répertoires.
- **À faire :** HTTPS local (autorité de certification par salle), appairage de tablette par QR code,
  utilisateur système dédié et sandbox systemd, MAJ signées.
