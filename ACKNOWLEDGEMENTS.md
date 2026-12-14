# Thanks and acknowledgements

**Thank you, Ben.** Most of what a room does today was built by Ben ([ben-abeo](https://github.com/ben-abeo)) in
his fork, [ben-abeo/croom.to](https://github.com/ben-abeo/croom.to), while he ran it in real conference rooms:
close to five hundred commits in two months, each feature designed in a spec, built test-first, and tried in a room
before the next one began.

What came from that fork:

- the room page for the table screen, with the meeting's controls, its own on-screen keyboard and room booking;
- the door sign, and the Android app that turns a wall panel into one, light bar and camera included;
- joining Zoom through the Meeting SDK and Google Meet as a signed-in room, in place of a disguised browser;
- TV control for LG and Samsung sets, the remote, the touchpad and the screensaver;
- camera framing, speaker and microphone control;
- **Settings** on the table screen, the root helper, software updates that roll back, and Wi-Fi changes that undo
  themselves;
- the dashboard's production setup on a Raspberry Pi;
- ten guides and manuals, the reference, more than five thousand tests, and a design spec for every feature in
  [docs/superpowers](docs/superpowers).

OpenRoom also stands on:

- **[PiMeet](https://github.com/pmansour/pimeet)** by Peter Mansour, which first showed that a Raspberry Pi could be
  a meeting-room appliance;
- **John MacFadyen** ([johnmacfadyen](https://github.com/johnmacfadyen)), whose fork read a Microsoft 365 room mailbox
  through Microsoft Graph and tried Teams in a real room. The
  [Microsoft 365 calendar](docs/reference.md#read-a-microsoft-365-room-calendar) follows his design, and what he found on
  Teams' pre-join screen is kept as [research](docs/superpowers/research/2026-11-29-teams-join-findings.md);
- **Raphaël Tiphonet** ([Raphitpt](https://github.com/Raphitpt)), whose fork first controlled a Fire TV over ADB and
  woke the TV before a meeting; Fire TV support follows his commands for power and for choosing an input;
- the projects whose reading of real TVs the TV adapters are built from:
  [samsung-tv-ws-api](https://github.com/xchwarze/samsung-tv-ws-api), [pybravia](https://github.com/Drafteed/pybravia),
  [python-rokuecp](https://github.com/ctalkington/python-rokuecp), [adb-shell](https://github.com/JeffLIrion/adb_shell)
  and [python-androidtv](https://github.com/JeffLIrion/python-androidtv), and the libraries that speak to an LG and to a
  Google TV, [aiowebostv](https://github.com/home-assistant-libs/aiowebostv) and
  [androidtvremote2](https://github.com/tronikos/androidtvremote2);
- **[Inflection-Space-Systems/croom.to](https://github.com/Inflection-Space-Systems/croom.to)** by Matt Hanley, the
  fork where the way a room proves itself to the dashboard was designed: a key of its own for every room, enrollment
  tokens that work once and are kept only as hashes, and commands that wait for the room's answer;
- everyone who has opened an issue, sent a fix or tried this software on hardware we do not have;
- [Lucide](https://lucide.dev) for the icons (ISC license), [Lexend](https://www.lexend.com) and [Geist](https://vercel.com/font) for the typefaces,
  [Inter](https://rsms.me/inter/) for the logo's lettering (SIL Open Font License), [shadcn/ui](https://ui.shadcn.com) for the room page's
  look and [Tailwind CSS](https://tailwindcss.com) (MIT License) for building its stylesheet, and the photographers credited in
  [CREDITS.md](src/openroom/control/static/backgrounds/CREDITS.md) for the door sign's backgrounds;
- [Silero VAD](https://github.com/snakers4/silero-vad) (MIT License), the model that tells speech from silence before
  meeting notes are sent ([CREDITS.md](src/openroom/notes/models/CREDITS.md)).
