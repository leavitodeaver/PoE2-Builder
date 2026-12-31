# PoE2 Builder

A Path of Exile 2 build optimizer driven by a headless Path of Building (PoB) engine. The spec
and roadmap are in [PLAN.md](PLAN.md). The old Rust attempt lives untracked in `legacy/`.

## Setup

Runs on Windows and Linux. On Windows it needs [uv](https://docs.astral.sh/uv/) and git; the
engine runs on PoB's bundled 64-bit LuaJIT DLL.

```
uv sync
uv run python scripts/fetch_pob.py
```

Its own window comes from one small package, pywebview, which shows the page in the browser part
Windows already has (Microsoft Edge WebView2). Without it the page opens in your browser.

### Run it on Linux

Tested on Ubuntu 24.04 (x86-64); Ubuntu 22.04, Debian and other apt-based systems use the same
steps. Once, in the project folder:

```
./setup-linux.sh
```

It installs what is missing (a C compiler, make, git, curl, zlib, and for the window the system's web
view WebKitGTK with its Python part: through apt, asking for your password; uv and Python 3.14 in
your home folder), puts PoE2 Builder into your applications menu, checks out the pinned Path of Building, and
builds Path of Building's own LuaJIT for Linux into `vendor/luajit-linux/` (the same LuaJIT
commit PoB's Windows DLL is built from). On a system without apt, install those packages
yourself and run it again. Then, each time, take it from the applications menu or run:

```
./start.sh
```

It opens in its own window; closing the window stops it. `./start.sh --browser` opens the page in
your browser instead (keep the terminal open; Ctrl+C stops it), and `./start.sh --no-browser --port
8770` opens nothing. Should the window stay white or black (some graphics drivers and WebKitGTK
don't get along), start it with `WEBKIT_DISABLE_DMABUF_RENDERER=1 ./start.sh`, or in your browser.

Game data: copy the `data/` folder of a Windows install of PoE2 Builder into this folder (its
`game-*`, `game-art-*`, `tree-art-*`, `prices` and `trade` folders; the `pob-*` folder can be
copied too or made on Linux with `uv run python -m builder.data dump`).

The Linux engine gives the same numbers as Windows: on the gate's reference builds and test
builds every one of PoB's 66,281 answers matched exactly (`tools/port_compare.py`, PORT1,
10 Dec 2026). The only difference found is in the last bit of a few passive tree positions
(the two systems' C math libraries round sin / cos differently), far too small to move any
node in or out of a jewel's radius.

## Use

Double-click **`PoE2 Builder.bat`** in the project folder: PoE2 Builder opens in its own window, and
closing the window stops it (it asks first while a search runs). Settings shows its log and opens the
page in your browser instead; `"PoE2 Builder.bat" --browser` starts it there. From a terminal:

```
uv run python -m builder.data dump     # export game data from the pinned PoB (after setup or a pin change)
uv run python -m builder.data prices   # refresh the poe.ninja price cache
uv run python -m builder.web           # open the local web page
uv run python -m builder.search tests/fixtures/requests/ice_shot_gemling.json --seconds 300
uv run pytest                          # request, constraint and search tests
```

The web page holds the request form and saved requests. **Optimize** runs the search on the
request in the form (progress streams into the page) and shows the result: Requested vs
Delivered, a PoB code verified by reloading it, a shopping list (every item with its target affixes,
tiers and roll ranges, an estimated price with its confidence, and the total against the budget),
skills, a test-in-game checklist for every number marked * or not modeled, the conditions the build
sustains and its campaign reward choices. Each shopping-list line has a **Trade** button that makes
an official trade-site search for it when clicked (never automatically) and opens it. For a unique
whose version the optimizer chose (Megalomaniac's notables, From Nothing's keystone, a ring size),
that click also prices the exact version, which poe.ninja can't, and the list keeps that price.

In its own window, **Check price** on an item asks the trade site what sellers want for one like it:
one search and one or two reads, sent by the trade site's own page in a second view of the window. The
lines count by what each is worth to this build. The answer is a range with how many sellers and how
old their offers are, what was asked for, and the same search on the site. When the site shows its
check for people, that view comes to the front: pass the check yourself, then click again. PoE2 Builder
never answers it, and never reads or keeps your cookies, password or account name. All its lookups
together stay under 3 in 10 seconds, 9 a minute, 15 in 5 minutes and 60 searches an hour, and stop
when the site says so.

Results are also saved under `data/results/`. The page
also checks any PoB code or poe.ninja / pobb.in share link against the current request. Optional:
set `POE2_BUILDER_CONTACT` to add a contact to the User-Agent sent to poe.ninja and the trade
site, as their API docs ask.

Beside the request form (below it on a narrow screen) is the **passive tree**: scroll to zoom, drag to
move, search for a passive by name or effect, left click a notable or keystone to require it and right
click to ban it. It edits the same Passives lists as the form and follows them (small passives share
names, so only notables and keystones can be picked). It is drawn with the game's own node art, cut
once from the sprite sheets PoB ships and cached under `data/` (Grinding Gear Games' art, for local use
only; without PoB's sheets the nodes are plain dots). Ticking an ascendancy sets the class to match
(Any class when the ticked ones span classes), and changing the class or ascendancy drops required or
banned ascendancy passives that no longer fit, saying which. A few nodes beside the class starts are a
different passive for some classes (Vile Wounds is Eagle Eye for a Huntress; PoB applies that when the
class is selected): they are marked ⇄, the tree shows the version of the chosen class (or whichever you
pick), and requiring or banning one sets the class to match. A result shows the same tree read-only,
with the passives the build allocated. While a run is going, edits to the form reach it about a second and a half
after you stop typing: the search stops, keeps its best build, and continues from that build's PoB code
with the new settings for the time left (an edit with errors is reported and changes nothing). Under the
progress, a summary of the best build found so far updates each time a search round ends.

**Calibrate rare prices** (top of the page) prices about 24 representative rares on the official
trade site, paced by its rate limits (a few minutes), and fits the rare price model to them; the
next optimizer run uses it. Slots with too little data stay labelled as estimates.

**Price unique versions** (also at the top) prices every version of From Nothing (one per keystone)
and Controlled Metamorphosis (one per ring size) on the trade site, about 7 minutes. poe.ninja has
one price for all of a unique's versions; after this, the optimizer budgets each version at its own
trade price and doesn't offer versions nobody sells. A Megalomaniac's notables are chosen at
poe.ninja's price: its Trade button in the shopping list prices that exact version.

Gear is normal bases, affordable uniques and rares built affix by affix, with runes, Soul Cores
and Idols in their sockets and jewels in the tree's sockets. Rare prices come from the calibrated
model (uncalibrated estimates until you calibrate), and flasks and charms aren't modeled yet. Any skill can be the main skill;
where PoB doesn't model a skill's trigger (e.g. Explosive Transmutation's Remnant pickups), the
result marks the assumed rate with an asterisk.

## Engine checks

```
uv run python benchmarks/make_test_builds.py   # regenerate benchmarks/builds/*.xml
uv run python benchmarks/run_gates.py          # fidelity, delta agreement, round trip, timings
uv run python benchmarks/bench_pool.py         # parallel what-if throughput by worker count
uv run python benchmarks/compare_versions.py   # dev snapshot vs PoB release, per build
uv run python benchmarks/run_optimizer.py      # optimizer vs naive baselines on four skeletons
uv run python benchmarks/fuzz_constraints.py   # gate 5: random requests, every result rechecked
```

`scripts/fetch_pob.py` checks out both the pinned dev snapshot (what the optimizer calculates
with) and the matching PoB release (what the PoB app runs, used for cross-checks).

To check fidelity against real builds, save PoB codes exported from the PoB app as
`benchmarks/reference/<name>.txt`. `run_gates.py --pob-dir vendor/PathOfBuilding-PoE2-<release>`
compares them with the release the app runs; `compare_versions.py` explains what the snapshot
changes.

## Layout

- `engine/bootstrap.lua`: boots PoB headless (mirrors PoB's HeadlessWrapper.lua)
- `engine/bridge.lua`: the only code touching PoB internals; JSON API for the Python side
- `engine/pob-pin.json`: the pinned PoB commit
- `builder/pob/`: ctypes host for PoB's LuaJIT, engine wrapper, worker pool (with a watchdog), build codes
- `builder/search/`: the optimizer: skeletons, gems, tree, gear, condition resolver, inner and outer loops
- `builder/web/`: the local web page and optimizer runs
- `benchmarks/`: test builds, gate and throughput scripts, results history
