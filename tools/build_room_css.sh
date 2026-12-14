#!/usr/bin/env bash
# Build the room page's stylesheet (src/openroom/control/static/style.css) from its source, src/openroom/control/ui/room.css,
# with Tailwind's standalone command line (no Node.js, no npm). The command line is downloaded once from Tailwind's GitHub
# release, checked against the checksum below, and kept in .cache/ (not committed).
#
#   bash tools/build_room_css.sh          # writes style.css
#   bash tools/build_room_css.sh --check  # fails if style.css is not what the source builds (CI runs this)
#
# Spec: docs/superpowers/specs/2026-12-14-room-page-shadcn-design.md
set -euo pipefail

VERSION="v4.3.5"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOURCE="$REPO_ROOT/src/openroom/control/ui/room.css"
OUTPUT="$REPO_ROOT/src/openroom/control/static/style.css"
CACHE="$REPO_ROOT/.cache/tailwindcss"

case "$(uname -m)" in
    x86_64)
        ASSET="tailwindcss-linux-x64"
        SHA256="e47695cee3f0d90623a91f3939b08bdee610eb5ad99340adff9d4145b284d6cc" ;;
    aarch64|arm64)
        ASSET="tailwindcss-linux-arm64"
        SHA256="ffcd0d21dbd7c605dc12743ff0c0b47debc963c86b399674084c1c8f2c96ecad" ;;
    *)
        echo "build_room_css: no Tailwind command line for $(uname -m)" >&2
        exit 1 ;;
esac

BIN="$CACHE/$VERSION-$ASSET"
if [[ ! -x "$BIN" ]]; then
    mkdir -p "$CACHE"
    curl -fsSL -o "$BIN.part" "https://github.com/tailwindlabs/tailwindcss/releases/download/$VERSION/$ASSET"
    echo "$SHA256  $BIN.part" | sha256sum --check --quiet
    chmod +x "$BIN.part"
    mv "$BIN.part" "$BIN"
fi

# Tailwind's banner names its web address, and the room's pages name none (test_service): its licence is in static/LICENSES.md.
build() {
    "$BIN" --input "$SOURCE" --output "$1" >/dev/null 2>&1
    sed -i '1{/^\/\*! tailwindcss /d}' "$1"
}

if [[ "${1:-}" == "--check" ]]; then
    built="$(mktemp)"
    trap 'rm -f "$built"' EXIT
    build "$built"
    if ! cmp -s "$built" "$OUTPUT"; then
        echo "style.css is not what src/openroom/control/ui/room.css builds: run bash tools/build_room_css.sh and commit it" >&2
        diff -u "$OUTPUT" "$built" | head -40 >&2 || true
        exit 1
    fi
    echo "style.css is built from its source"
else
    build "$OUTPUT"
fi
