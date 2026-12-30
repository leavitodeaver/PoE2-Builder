#!/usr/bin/env bash
# Start PoE2 Builder on Linux in its own window (the Linux twin of "PoE2 Builder.bat"); closing the window stops it. Where the
# window can't open, the page opens in your browser: then keep this terminal open, Ctrl+C stops it. Run ./setup-linux.sh once
# first. Options pass through to the server, e.g. ./start.sh --browser (your browser) or ./start.sh --no-browser --port 8770
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"
if [ ! -f vendor/luajit-linux/libluajit.so ] || ! command -v uv >/dev/null 2>&1; then
    echo "PoE2 Builder isn't set up yet: run ./setup-linux.sh once, then ./start.sh again."
    exit 1
fi
export POE2_TREE="${POE2_TREE:-1.0}"  # the 1.0 tree, as "PoE2 Builder.bat" sets it (POE2_TREE=0.5 ./start.sh: the 0.5 one)
start=builder.web
[ -t 1 ] || start=builder.start  # (from the applications menu there is no terminal: its messages go to a log file)
exec uv run --no-dev --python 3.14 python -m "$start" "$@"
