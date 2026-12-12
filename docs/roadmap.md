# Feuille de route

Légende : ✅ fait · 🧪 écrit, non testé sur matériel · 🔜 prévu

## M0 — Fondations ✅
- ✅ Monorepo TypeScript sans dépendance d'exécution, licence Apache-2.0
- ✅ Protocole partagé + validation des commandes
- ✅ Connecteurs Zoom / Teams / Meet / Jitsi (+ Webex reconnu)
- ✅ Agent : état de salle, API HTTP + SSE, PIN, pilote simulé
- ✅ Tablette de table et écran TV
- ✅ Tests (22) et CI
- 🧪 Pilote Chromium (CDP, kiosque, raccourcis, volume PipeWire)

## M1 — Première vraie salle
- Tester le pilote Chromium sur mini-PC x86 et Raspberry Pi 5
- Automatisation « avant d'entrer » par plateforme : nom de la salle, clic sur *Rejoindre*, salle d'attente
- Lire l'état réel micro/caméra et la fin d'appel dans la page
- HDMI-CEC : allumer la TV, choisir la source (`cec-ctl`)
- Service systemd + session Wayland `cage`, script d'installation, utilisateur dédié

## M2 — Calendrier et panneau de porte
- Google Calendar, Microsoft 365 (Graph), CalDAV
- « Rejoindre » en un geste depuis la prochaine réunion
- Panneau de porte : libre / bientôt / occupé, réserver ou libérer

## M3 — Administration et sécurité
- Console d'administration locale (Wi-Fi, nom, PIN, journaux, diagnostics)
- HTTPS local, appairage de tablette par QR code
- Mises à jour signées avec retour arrière automatique

## M4 — Caméra et audio
- Contrôle PTZ UVC, préréglages
- Mode laptop (la salle comme webcam/écran USB-HDMI pour Webex et autres)
- Cadrage automatique (CPU, puis Hailo / Coral)

## M5 — Flotte
- Console multi-salles auto-hébergée : état, versions, alertes, MAJ groupées
- SSO OIDC / SAML, RBAC, journal d'audit
- Export Prometheus, MQTT / Home Assistant

## M6 — IA optionnelle
- Notes de réunion (transcription locale type Whisper), activées explicitement à chaque réunion
