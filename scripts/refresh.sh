#!/bin/zsh
# Write the latest numbers onto the card, take a picture of it, and publish it if it changed.
# The picture is taken on this Mac, because the card's font is only installed here.
# Run:  scripts/refresh.sh            new numbers, the same record
#       scripts/refresh.sh --redraw   also draw the record again, as of today
set -e
export PATH=/opt/homebrew/bin:/usr/bin:/bin
cd "$(dirname "$0")/.."

git pull -q --rebase
python3 -B scripts/render_vinyl.py "$@"
[[ -f assets/vibe-vinyl.png ]] && git diff --quiet -- assets/vibe-vinyl.svg && exit 0   # nothing new to show

"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --hide-scrollbars \
  --force-device-scale-factor=2 --window-size=980,440 --default-background-color=00000000 \
  --screenshot="$PWD/assets/vibe-vinyl.png" "file://$PWD/assets/vibe-vinyl.svg" >/dev/null 2>&1

git add assets data
git commit -q -m "Refresh Vibe Coding card"
git push -q
