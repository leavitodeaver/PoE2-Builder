#!/usr/bin/env bash
# One-time setup of PoE2 Builder on Linux (Ubuntu 22.04 / 24.04, Debian and other apt-based systems; on others, install
# the packages named below yourself and run this again). Then start it with ./start.sh.
#
# What it does, all inside this folder (plus the system packages, uv in ~/.local/bin and the menu entry):
#   1. installs the build tools, git, curl and zlib (apt, with sudo) when one is missing, and on a PC with a screen what
#      PoE2 Builder's own window needs (the system's web view WebKitGTK and its Python part);
#   2. installs uv (https://docs.astral.sh/uv/), which fetches Python 3.14 and the Python packages (uv sync);
#   3. checks out the pinned Path of Building into vendor/ (scripts/fetch_pob.py, as on Windows);
#   4. builds Path of Building's own LuaJIT for Linux into vendor/luajit-linux/: upstream LuaJIT at the commit PoB's
#      Windows lua51.dll is built from (PoB's SimpleGraphic, vcpkg port luajit 2026-07-20_1; the same commit PoB's
#      Dockerfile pins), and lua-utf8 (starwing/luautf8 at SimpleGraphic's submodule commit), PoB's one native module
#      the engine needs. The Windows build adds build-flag and Windows file-name patches only, so the Lua it runs is the
#      same.
#   5. checks the game data, and puts PoE2 Builder into your applications menu.
# Running it again is harmless: finished steps are skipped (delete vendor/luajit-linux/ to rebuild).
set -euo pipefail

LUAJIT_COMMIT=2460b3ff93a1c955de3d62cfc825de7d68dc272e
LUAUTF8_COMMIT=d65ebfa4a00d6e582970ab729013bb2a629e74c9
LUAJIT_VERSION="LuaJIT 2.1.1784580905"  # jit.version of PoB's Windows lua51.dll (the commit's time)

cd "$(dirname "$0")"
ROOT="$(pwd)"
OUT="$ROOT/vendor/luajit-linux"
export PATH="$HOME/.local/bin:$PATH"

say() { printf '\n== %s\n' "$*"; }

say "1/5 system packages"
need=()
command -v cc >/dev/null 2>&1 && command -v make >/dev/null 2>&1 || need+=(build-essential)
command -v git >/dev/null 2>&1 || need+=(git)
command -v curl >/dev/null 2>&1 || need+=(curl ca-certificates)
ldconfig -p 2>/dev/null | grep -q 'libz\.so\.1 ' || need+=(zlib1g)
if [ ${#need[@]} -gt 0 ]; then
    if command -v apt-get >/dev/null 2>&1; then
        sudo_cmd=""
        [ "$(id -u)" -eq 0 ] || sudo_cmd="sudo"
        $sudo_cmd apt-get update -q
        DEBIAN_FRONTEND=noninteractive $sudo_cmd apt-get install -y -q "${need[@]}"
    else
        echo "Please install these with your package manager, then run this again: ${need[*]}"
        echo "(a C compiler and make, git, curl, and zlib)"
        exit 1
    fi
else
    echo "all present"
fi

window_ready() {
    /usr/bin/python3 -c "import gi; gi.require_version('Gtk', '3.0'); assert gi.Repository.get_default().enumerate_versions('WebKit2')" 2>/dev/null
}
if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && ! window_ready; then
    # (without these PoE2 Builder works too, in your browser)
    if command -v apt-get >/dev/null 2>&1; then
        sudo_cmd=""
        [ "$(id -u)" -eq 0 ] || sudo_cmd="sudo"
        [ ${#need[@]} -gt 0 ] || $sudo_cmd apt-get update -q
        webkit=gir1.2-webkit2-4.1
        apt-cache show "$webkit" >/dev/null 2>&1 || webkit=gir1.2-webkit2-4.0
        DEBIAN_FRONTEND=noninteractive $sudo_cmd apt-get install -y -q --no-install-recommends python3-gi "$webkit" ||
            echo "That did not work; PoE2 Builder will open in your browser instead of its own window."
    else
        echo "For PoE2 Builder's own window also install PyGObject and WebKitGTK (webkit2gtk 4.1) for the system's Python."
        echo "Without them it opens in your browser."
    fi
fi

say "2/5 uv and Python"
if ! command -v uv >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
fi
uv --version
uv sync --no-dev --python 3.14  # (the version the Windows install runs)

say "3/5 Path of Building (pinned)"
uv run --no-dev --python 3.14 python scripts/fetch_pob.py

say "4/5 PoB's LuaJIT for Linux"
build="$OUT/build"
if [ -f "$OUT/libluajit.so" ] && [ -f "$OUT/lua-utf8.so" ] && grep -q "$LUAJIT_COMMIT" "$OUT/BUILD.txt" 2>/dev/null; then
    echo "already built ($OUT)"
else
    mkdir -p "$build"
    fetch() {  # fetch <dir> <repository> <commit>
        if [ ! -d "$1/.git" ]; then
            git init -q "$1"
            git -C "$1" remote add origin "$2"
        fi
        git -C "$1" fetch -q --depth 1 origin "$3"
        git -C "$1" checkout -q --detach FETCH_HEAD
    }
    fetch "$build/LuaJIT" https://github.com/LuaJIT/LuaJIT.git "$LUAJIT_COMMIT"
    fetch "$build/luautf8" https://github.com/starwing/luautf8.git "$LUAUTF8_COMMIT"
    # LuaJIT's version string is the commit's time, read from git; a shallow fetch keeps it
    make -C "$build/LuaJIT" -j"$(nproc)" >"$build/luajit-make.log" 2>&1 || { tail -30 "$build/luajit-make.log"; exit 1; }
    cp "$build/LuaJIT/src/libluajit.so" "$OUT/libluajit.so"
    cp "$build/LuaJIT/src/luajit" "$OUT/luajit"
    # a Lua C module: its lua_* functions come from the LuaJIT the engine loads (builder/pob/lua.py, RTLD_GLOBAL)
    cc -O2 -fPIC -shared -I"$build/LuaJIT/src" "$build/luautf8/lutf8lib.c" -o "$OUT/lua-utf8.so"
    printf 'LuaJIT %s\nluautf8 %s\nbuilt %s on %s\n' "$LUAJIT_COMMIT" "$LUAUTF8_COMMIT" "$(date -u +%FT%TZ)" \
        "$(uname -srm)" >"$OUT/BUILD.txt"
fi
version="$("$OUT/luajit" -e 'local a = 1 a += 1 assert(a == 2) io.write(jit.version)')"
[ "$version" = "$LUAJIT_VERSION" ] || { echo "unexpected LuaJIT version: $version (wanted $LUAJIT_VERSION)"; exit 1; }
LUA_CPATH="$OUT/?.so" "$OUT/luajit" -e 'assert(require("lua-utf8").len("h\195\169") == 2)'
echo "$version, lua-utf8 OK"

say "5/5 game data"
if ls -d data/game-[0-9]* >/dev/null 2>&1; then
    echo "found: $(ls -d data/game-* | tr '\n' ' ')"
    # PoB's data export and the coverage audit the Mechanics page reads: made here when the copied data/ lacks them
    pob="data/pob-$(uv run --no-dev --python 3.14 python -c 'from builder.data import pin; print(pin()["commit"][:10])')"
    if [ ! -f "$pob/manifest.json" ]; then
        uv run --no-dev --python 3.14 python -m builder.data dump
    fi
    if [ ! -f "$pob/coverage-report.json" ]; then
        uv run --no-dev --python 3.14 python -m builder.ledger.coverage | tail -3
    fi
else
    echo "No game data yet (data/game-<build>/). Copy the data/ folder from a Windows install of PoE2 Builder into"
    echo "this folder (see README, 'Run it on Linux'), then run ./setup-linux.sh again."
fi

# The applications menu's entry (it holds this folder's place: after moving the folder, run this script again)
if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
    menu="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
    mkdir -p "$menu"
    cat >"$menu/poe2-builder.desktop" <<ENTRY
[Desktop Entry]
Type=Application
Name=PoE2 Builder
Comment=Path of Exile 2 build optimizer
Exec="$ROOT/start.sh"
Icon=$ROOT/builder/web/static/icon.png
Terminal=false
StartupWMClass=poe2-builder
Categories=Game;
ENTRY
    echo "PoE2 Builder is in your applications menu."
fi

say "Done. Start it with ./start.sh"
