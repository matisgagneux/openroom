# The TV's panel: a photograph and one card

Decided by the owner on 2026-12-14, from a photograph of a meeting-room TV's home screen he liked: a full-screen photograph, the
room's name and a code in the top corners, and in the middle one card, the time and today's bookings on white on the left, round
icons on frosted glass on the right.

## What the TV shows

A fifth idle style, **Panel**, chosen on the room page under **Options**, then **Screensaver**, or for a room's start with
`control.screensaver: panel`. Information stays the default, so a room that is updated shows what it showed. It shows:

- **The room's photograph**, full screen: the door sign's own (`settings.sign_background`, one of the photographs in
  `static/backgrounds/` or a picture of the room's own), under a light shade so white words read on it; with **Plain**, or while a
  photograph has not loaded, the navy gradient of the other styles.
- **The room's name** in the top left corner, and in the top right **the table screen's address** (`Table screen: 192.168.1.20:8080`),
  from `/api/setup`, asked for once a minute.
- **The card**, in the middle of the screen. On the left, on white: the clock and the date, then today's bookings that have not ended,
  five at most, each its times and its title; the one in progress, or starting within ten minutes, is picked out in the OpenRoom blue
  with **In use** or **Starting soon**. With none, the words of the Information style ("Free for the rest of the day", or "Free" when
  the room reads no calendar). On the right, on frosted glass, six round icons naming what the table screen does (Join, Meeting ID,
  Book room, Use now, Camera, TV remote), under the words "On the table screen".

The icons are not buttons: a TV has no touch, and the room is driven from the table. They say what to do there.

## What does not change

The first run's screen, the camera preview and the notes badge take the screen in every style, the panel too. The other four styles
are as they were. The words are the room's language's (i18n), the new ones in every catalog.

## Not done here

- Nobody has looked at it on a real TV; the TV page's tests and the screenshots the Assets workflow draws are what checks it.
- The icons stay the same six in every room, whether or not the room has a TV it can drive or a calendar it books in.
