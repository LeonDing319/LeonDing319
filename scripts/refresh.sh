#!/bin/zsh
# Upload this Mac's newest usage, write the numbers onto the card, take a picture of it, and publish it.
# The picture is taken on this Mac, because the card's font is only installed here.
# Run:  scripts/refresh.sh            new numbers, the same record
#       scripts/refresh.sh --redraw   also draw the record again, as of today
export PATH=/opt/homebrew/bin:/usr/bin:/bin
cd "$(dirname "$0")/.."

refresh() {
  tokscale submit --no-spinner >/dev/null || return 1
  git pull -q --rebase --autostash || return 1
  python3 -B scripts/render_vinyl.py "$@" || return 1

  # Take a new picture only when the numbers changed.
  if [[ ! -f assets/vibe-vinyl.png ]] || ! git diff --quiet -- assets/vibe-vinyl.svg; then
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --hide-scrollbars \
      --force-device-scale-factor=2 --window-size=980,440 --default-background-color=00000000 \
      --screenshot="$PWD/assets/vibe-vinyl.png" "file://$PWD/assets/vibe-vinyl.svg" >/dev/null 2>&1 || return 1
    git add assets data
    git commit -q -m "Refresh Vibe Coding card" || return 1
  fi
  git push -q   # also sends a commit that an earlier try made but could not push
}

# The network can drop for a moment, or not be up yet when the Mac wakes: try three times.
for try in 1 2 3; do
  refresh "$@" && exit 0
  echo "$(date '+%m-%d %H:%M') try $try failed"
  sleep 60
done
exit 1
