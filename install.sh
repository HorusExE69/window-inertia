#!/bin/sh
# Installe window-inertia dans le home (sans sudo) et le lance.
set -e
SRC="$(dirname "$(readlink -f "$0")")"
DEST="$HOME/.local/share/window-inertia"
mkdir -p "$DEST" "$HOME/.local/bin"
cp "$SRC/window_inertia.py" "$SRC/window-inertia" "$DEST/"
chmod +x "$DEST/window_inertia.py" "$DEST/window-inertia"
ln -sf "$DEST/window-inertia" "$HOME/.local/bin/window-inertia"
"$DEST/window-inertia" on
