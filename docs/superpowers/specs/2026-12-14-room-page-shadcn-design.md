# The room page in shadcn/ui's look, light and dark

Decided by the owner on 2026-12-14, from a mockup of four screens (the idle screen, joining, the meeting, booking) in a light and a
dark version.

## What changes

- The room page (`static/index.html`, the table screen) wears shadcn/ui's **zinc** theme: white or near-black ground, cards with a
  thin border, black or near-white primary buttons, outline buttons with a hairline shadow, grey secondary text, and colour kept for
  what has a meaning (the red of Leave and of a refusal, the green of a free room, the cream of a card that waits for an answer).
- Its typeface is **Geist** (SIL Open Font License), bundled in `static/fonts/` with its licence. The TV page, the door sign and the
  guides keep Lexend and their own look: this change is the table screen's only.
- **Light** is the default. **Dark** follows the screen's own setting (`prefers-color-scheme`), and `?theme=dark`, `?theme=light` or
  `?theme=auto` on the page's address chooses for one screen, which keeps the choice in its browser (`theme.js`, loaded before the
  page is drawn, so there is no flash of the other theme).
- The layout does not change: every screen keeps its grid, its sizes and its words, so it still fits 1280 by 800 without scrolling,
  and the page's tests hold it as before.

## How it is built

- The stylesheet's source is `src/openroom/control/ui/room.css`. Its colours are shadcn's semantic tokens (`--background`,
  `--foreground`, `--card`, `--muted`, `--muted-foreground`, `--border`, `--primary`, `--primary-foreground`, and the words'
  `--error-text`, `--warn-text`, `--ok-text`), each set from Tailwind's own palette (`--color-zinc-*`) for light and for dark. The
  page's older colour names (`--surface-900`, `--blue-600`, `--periwinkle-300` and the rest) are kept and point at the tokens, so
  every rule reads as it did.
- **Tailwind CSS v4** builds `static/style.css` from it with its standalone command line (no Node.js or npm on the build machine):
  `bash tools/build_room_css.sh`. The script downloads a pinned release from Tailwind's GitHub and checks its SHA-256 first. CI's lint
  job runs it with `--check` and fails when `style.css` is not what the source builds. The built file is committed, because a room
  serves it as it is and builds nothing.
- Only Tailwind's theme layer is imported (its palette variables), not its preflight reset or its utilities: the page's markup and
  its JavaScript are unchanged, and the classes the tests and the scripts name are the same.

## Why not Basecoat or shadcn's own components

shadcn/ui is a set of React components, and the room page is plain JavaScript. Basecoat ports shadcn's look to plain HTML, but its
components are written for its own markup (`.btn`, `.card`, `.badge`): using them would mean rewriting every screen's HTML and the
scripts that draw it, and the six hundred page tests that hold its layout. The tokens give the same look with none of that. Basecoat
stays a choice for a screen written from new.

## Not done here

- No room setting for the theme yet: the choice is the screen's (its own setting, or `?theme=`). A setting in **Settings**, kept for
  the room, is the next step if rooms ask for it.
- The look is checked by the page's tests (layout, sizes, what shows) and by the screenshots the Assets workflow draws; nobody has
  looked at it on a real table screen.
