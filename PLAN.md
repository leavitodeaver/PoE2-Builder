# PoE2 Build Optimizer: rebuild plan

Written 2026-10-22. This replaces the old Rust optimizer (`legacy/` once Phase 0 runs). It is the
spec future work sessions build from. Update it when a decision changes.

## 1. What it does

You describe a build: a skill or concept, ascendancy, bans, button cap, defence style and floors,
divine budget plus gear-tier ceiling, and boss, mapping or balanced focus. Optionally you paste a PoB code
to start from. The tool searches for the highest-damage build that satisfies every hard
requirement. It returns:

- a PoB import code (verified by loading it back in the engine)
- the build: ascendancy and points, skills and supports, passive tree, every item including rares
  with target affixes, jewels, runes / Soul Cores / Idols / Augments, flasks / charms
- DPS shown twice: **PoB-calculated** and **ledger-adjusted**, with an asterisk on every number a
  correction or exploit touches, each with a confidence level
- a **Requested vs Delivered** table: every requirement, the value delivered, pass/fail
- a shopping list with estimated prices and official-trade-site search links
- a "test in game" checklist for the asterisked items

If a request can't be satisfied, it says so. It names the conflicting requirements and the
cheapest relaxation. It never relaxes a hard requirement silently.

### Decisions made (2026-10-22)

| Topic | Decision |
|---|---|
| Interface | Local web page served from your PC, opened in a browser |
| Budget | Divine cap (live prices) **and** a gear-tier ceiling |
| Starting point | From scratch by default; optionally a pasted PoB code |
| Combat assumptions | Only buffs and debuffs the build itself can sustain |
| Objective | Balanced (boss DPS and clear speed) by default; per-request boss-only or mapping/clear mode (changed 2026-10-24 at the user's request) |
| Exploits | Included when known to work, marked with an asterisk and a confidence level |
| PoB trust | PoB is the core calculator only. A correction ledger fixes its known gaps |
| PoB version | Newest dev snapshot (0.5.5 data), cross-checked against the latest PoB release; disagreements are explained and flagged |
| Ledger upkeep | Each patch, Claude researches and proposes entries; you approve them in the web page |
| Timeline | Build on 0.5 now; refresh for 1.0 (Dec 11, 2026) once PoB2 ships 1.0 support |
| Old code | Delete build output (done: ~262 GB freed); archive source and docs into `legacy/` |

## 2. Why the old tool failed (do not repeat)

These findings come from auditing the old source. Each one is a rule for the new tool.

1. **It evaluated almost nothing.** Every candidate rebuilt a full PoB XML and reloaded it from
   scratch, often 3–15 times per candidate. Result: about 14 worker-seconds per build and only
   ~50 complete builds tested in a 3-minute run. Everything else was ranked by keyword guesses
   from mod text. → **Rule: keep the build loaded in memory and change it in place. Use PoB's own
   incremental calculators (the ones behind node-power and item-compare tooltips). Measure
   throughput continuously.**
2. **It started from bad seeds and only climbed locally.** The first tree ignored the chosen skill.
   Its baseline gear had no damage stats. No search move could change ascendancy. → **Rule:
   seed from the skill, explore ascendancies as separate skeletons, and use restarts/kicks.**
3. **Constraints were weakened.** It treated "Require skill X" as "X appears somewhere", and sorted
   the required skill last among main-skill candidates. Required supports were relaxed during the
   search. Defence focus passed if any item had more than 0 of that defence. Unpriced items cost 0
   against the budget. Minimum-life floors were wiped on load. → **Rule: hard constraints are
   enforced at the source, so the generators never propose a violating move. They are rechecked
   at the end and reported line by line. Unpriced items get an estimated price, never 0.**
4. **It reimplemented mechanics in code.** About 1,500 scenario adapters and dozens of mechanic
   modules (200k lines of Rust) sat on top of PoB, and starved the search of time. It also patched
   15 PoB source files at load time, which made PoB upgrades very hard. → **Rule: corrections are
   data (the ledger, §6), not code. Zero edits to PoB files. Everything that touches PoB internals
   lives in one small bridge file with upgrade tests.**
5. **Conservative config killed the damage.** Charges, shock, onslaught and similar were off
   unless a separate simulated pass turned them on. Failed passes silently counted as zero.
   → **Rule: a condition resolver turns each condition on whenever the build has a real source for
   it (§5.4). Errors are surfaced, never treated as zero.**
6. **Data could not be rebuilt.** The build depended on files inside `target-*` folders, the price
   feed was a frozen August snapshot, and any revision mismatch dropped every skill. → **Rule:
   game data is dumped from the pinned PoB runtime with one command, and prices refresh on
   demand.**

What is worth salvaging from `legacy/`: the poe.ninja and poe2scout endpoint list
(`feed_builder.rs`), the passive-graph lessons (PoB group IDs are 1-based; filter ascendancy and
mastery links before treating edges as undirected), the official `.build` export format, and the
three Custom builds docs as acceptance specs.

## 3. Architecture

```
Browser UI  ──HTTP/WebSocket──  Python orchestrator (FastAPI)
                                   │  search control, constraints, budget, ledger, reporting
                                   ├── worker pool: N processes, each one LuaJIT + PoB2 headless
                                   │     (build kept loaded in memory; batch delta evaluation)
                                   └── data: PoB data dump · prices · rare price model · ledger · SQLite
```

- **Orchestrator: Python 3.14 managed by `uv`.** Fast to iterate on, good for web UI and data
  work. Ship it as a single folder or a PyInstaller .exe later if wanted.
- **Workers: PoB2 headless on PoB's own LuaJIT** (`vendor/.../runtime/lua51.dll`), hosted in each
  Python worker process through a small ctypes binding (`builder/pob/lua.py`). Decided in
  Phase 0: `lupa`'s stock LuaJIT can't run PoB, because PoB's source uses `+=`-style operators
  that only PoB's patched LuaJIT accepts. Using PoB's own DLL also means the same interpreter as
  the GUI, and PoB's native modules (lua-utf8, zlib) load as-is. Windows-only as a result.
  Worker count is a per-machine setting (page: "CPU workers"; `builder/settings.py`), default half
  the CPU threads (8 on the 9800X3D). Workers run at below-normal priority.
- **PoB2 is pinned as a git checkout** in `vendor/PathOfBuilding-PoE2` (not a re-zipped copy).
  The pin is in `engine/pob-pin.json` (dev branch, 2026-10-01, includes 0.5.5 data);
  `scripts/fetch_pob.py` checks it out. Upgrading means moving the pin, running the data dump,
  and running the gates.
- **Bootstrap:** `engine/bootstrap.lua` mirrors PoB's `HeadlessWrapper.lua` with what embedding
  needs (absolute paths, real clock, zlib through FFI, no stdin reads). No PoB file is edited.
- **Bridge:** `engine/bridge.lua` is the only code that touches PoB internals: one
  `bridge_dispatch(method, json)` entry point. Phase 0 methods: build setup (class, level, skill
  groups, items), `loadXml`/`exportXml`, `stats`, `recalc`, `frontier`/`allocatedNodes`,
  what-ifs (`nodeDeltas`, `itemDeltas`), and commits (`allocate`, `equip`).

### Measured performance (Phase 0, 2026-10-22)

Four generated level-90 test builds (spell, bow attack, melee, minion), Full DPS enabled:

| Operation | Measured |
|---|---|
| Engine boot | 0.8–2.1 s |
| Load a build from XML | 60–330 ms |
| Full recalculation through PoB's normal path | 10–45 ms |
| What-if: node / path / removal (PoB's misc calculator) | 1–6 ms; ~2× cheaper without Full DPS |
| What-if: item swap | 1.4–10 ms |
| Aggregate what-ifs, 14 workers (Boneshatter build) | **~3,200/s** (380/s on 1 worker) |
| Memory per worker | ~0.5–0.6 GB |
| Old tool, for comparison | ~0.3 complete builds/s |

Scaling is linear to 4 workers and flattens past the 8 physical cores. Results history is in
`benchmarks/results/`.

## 4. Requirements model

One JSON request schema (`builder/request/schema.py`), saved per request, editable in the web UI.

- **Identity:** class/ascendancy (any, one, or a shortlist); **main skill** (the skill whose DPS is
  maximized, which is different from "include somewhere"); other required/forbidden skills.
- **Buttons:** maximum player-pressed active skills. Persistent, meta, triggered and item-granted
  skills don't count.
- **Bans and requirements:** skills, supports, keystones, notables, uniques, item classes, mechanic
  families (e.g. no Skeletons/Companions), specific augments. Each entry is Require / Forbid /
  Optimize.
- **Weapons:** type or specific unique, handedness, offhand, weapon-swap policy (must/may/never).
- **Defence:** style (Armour, Evasion, ES, hybrids, CI, MoM, etc.). Numeric floors for: life, ES,
  EHP, max hit per damage type, each resistance including chaos, block/evade/suppression, spare
  Spirit, and (7 Nov 2026, the user's choice) recovery against a boss: sustained regeneration, leech,
  on-hit recovery, flasks and recoup, less skill costs, as a % of the boss's damage per second after
  mitigation (`objective.boss_recovery`; Mana only for damage Mind over Matter sends to it, Energy
  Shield recharge not counted). It's reported in every result, required or not. Every floor is
  optional and none is silently overridden.
- **Item rarity** (18 Dec 2026, the user: "we need to add item rarity as an optional requirement"):
  `floors.item_rarity`, off by default, a minimum % increased Rarity of Items found (Min item
  rarity % on the Build page). Read from PoB's own total of every source it applies
  (`EffectiveLootRarityMod`: gear, passives, jewels, flasks and charms as configured), with the
  two lines PoB leaves unparsed applied by the bridge (`bridge.setItemRarity`): "Your other
  Modifiers to Rarity of Items found do not apply" (Gravebind, Loreweave's Andvarius rolls: only
  that item's rarity counts) and "You cannot increase the Rarity of Items found". A hard floor
  like the others: the search's what-ifs score its deficit, so affixes, runes and passives with
  rarity rise when it's short, and the closing step can buy rarity lines with DPS. Its result
  row says met, or short by how much.
- **Budget:** divine cap plus gear tier (League start / Mid / Endgame / Mirror). The tier caps
  affix tiers, the number of premium affixes per rare, unique price, and whether corruption,
  desecration or omens are allowed. SSF mode ignores prices and uses the tier only.
- **Objective:** what the search maximizes. **Balanced** (default): the geometric mean of boss
  DPS and the clear-speed estimate. **Boss:** single-target boss DPS (on-death damage left out).
  **Mapping:** the clear-speed estimate alone (§5.5). Feasibility penalties are identical in every
  mode. The result shows boss DPS and the clear score separately, the clear score marked
  approximate. Optional **DPS acceptance gate** (on PoB's DPS, whatever the mode): if it isn't
  met, the build is reported as infeasible along with the closest result.
- **Exploits:** allowed by default. Can be forbidden per request, or per individual ledger entry.
- **Level / points / league flags:** character level, passive points, weapon-set points,
  hardcore, SSF.
- **Seed:** optional PoB code. **Effort:** time limit (default 10 min). A first result streams
  within about 1–2 minutes, then keeps improving.

Constraints compile into three layers:
1. **Generator filters.** Banned or illegal things are never proposed.
2. **Feasibility penalties.** Deficits such as missing resistance, attributes, Spirit or a floor
   shape the score, so the search moves toward feasible builds.
3. **Final hard check.** Produces the Requested vs Delivered table. Anything failing is reported
   as infeasible with the cheapest relaxation.

## 5. Search design

### 5.1 Outer loop: skeletons

A **skeleton** is ascendancy + main skill + weapon archetype (main hand + off hand: Shield, Focus,
Quiver or a second weapon) (+ weapon set 2) (+ seed). A pasted PoB code is one more skeleton whose
searches start from it and never end below it. The tool enumerates every
skeleton the request allows, gives each a short **probe** (about 20–40 s of inner optimization),
then puts the remaining time into the best K, in parallel across workers. If no main skill is
given, it shortlists skills by probe first. Ascendancy is never fixed by accident: every legal one
gets a probe. In balanced mode a third of each skeleton's searches maximize boss DPS (§5.5).

### 5.2 Inner loop: block coordinate ascent with kicks

Repeat until no block improves, then **kick** and re-optimize (iterated local search). A kick
removes a tree branch, swaps a unique or reshuffles supports. A kicked build is kept only if it
ends better.

1. **Gems.** Swap rounds over the main skill's support slots, each candidate scored with real PoB
   numbers. Then persistent/meta skills under the Spirit budget and the button cap.
2. **Passive tree:**
   - **Grow:** for each reachable notable, keystone or small cluster, take the cheapest connecting
     path and score the whole path as one delta. Add the best value per point.
   - **Prune and regrow:** score removing each leaf branch, swap in better paths, repeat.
   - Multi-target Steiner heuristic for clusters reached through shared travel nodes.
   - Exact enumeration of ascendancy allocations (the space is small).
   - Attribute-node stat choices. (Weapon-set passive points: not modeled, see the Phase 3
     follow-up findings.)
3. **Gear.** For each slot the candidates are:
   - affordable uniques from the price feed
   - **rare templates** built affix by affix: pick a base, then add the affix with the best score
     gain. Respects prefix/suffix limits, mod groups, item level and tier caps.

   Budget is spread across slots with a Lagrangian: maximize DPS − λ·cost, with λ bisected until
   total cost fits the divine cap. Flasks (Life in Flask 1, Mana in Flask 2) and charms are slots
   too (normal bases, priced uniques, magic items with one prefix and one suffix), switched on only
   while a boss fight sustains them. With a weapon set 2, its weapons are slots of their own and
   a weapon-set block tries the other active skills on set 2.
4. **Sockets.** Runes, Soul Cores, Idols, Ancient Augments and jewels, assigned to compatible
   sockets. Bonded and one-per-character rules are enforced. Jewels that change the tree
   (Time-Lost radius mods, Megalomaniac, Controlled Metamorphosis and From Nothing freeing nodes
   from the connection rule) are scored in their socket, and the ones that free nodes are grown
   for real. Every result's tree is checked against the game's allocation rules (§9,
   "Radius jewels and other tree-changing items").
5. **Repair.** Fix any remaining deficit at the smallest DPS loss.

### 5.3 Guarding against PoB miscalculations

An optimizer gravitates toward whatever PoB overestimates. The defenses:
- A **suspicious-gain detector.** Any single change worth more than about 40% is checked against
  the ledger's known-overcalc entries and flagged in the result.
- A **damage-contribution breakdown** in the result, so a bogus source is visible.
- Ledger entries can **ban or discount** a known overcalc.

### 5.4 Condition resolver ("only what the build sustains")

A data table maps each DPS-relevant PoB config condition (frenzy/power/endurance charges,
onslaught, shocked/chilled/electrocuted/exposure, curses, rage, and so on) to the evidence that
justifies it, e.g. "has a frenzy charge generator" or "chance to shock ≥ X%". The resolver
re-runs whenever the build changes. This lets the search discover that adding a shock source is
worth it. The table is extendable through the ledger. The boss config uses PoB's pinnacle preset.

Stat sets follow the same rule: one that consumes a charge (Explosive Spear's "Frenzy-Charged"
explosion) is calculated only while the resolver has evidence for that charge, since PoB calculates
it either way (`conditions.STAT_SET_NEEDS`). The main skill's stat set is chosen again on every pass,
each option scored with conditions resolved for it (a stat set can itself be a source: the
Frenzy-Charged explosion ignites). A **condition-source block** (`builder/search/sources.py`) looks
for sources on purpose: each condition that is off is valued with a what-if (the option on, and
any stat set it allows), and for each one worth ≥1% the cheapest untried source of each kind
(persistent skill, main-tree passive, rare affix, rare jewel) is committed and resolved for real;
the best one that switched the condition on is kept if the build gains. Supports get the same trial
in the supports block. Commits in the gear, jewel and prune-and-regrow blocks re-resolve before
deciding, and passives kept as sources are protected from pruning, since a what-if can't see a
condition go.

**Usage requirements** (`builder/search/usage.py`) apply the same rule to gems that can't be used at
will. PoB marks them itself: the HasUsageCondition skill type (on a skill, or added by a support to
the skills it supports) and constant stats naming what a use needs (`active_skill_requires_X_glory`,
`..._required_number_of_combo_stacks`, charges, flask charges consumed), read from its gem data by the
bridge (`usageRules`), so no gem is listed by hand. PoB calculates such a skill as if used at will.
A support or persistent skill with one is a candidate only while the build sustains what a use
needs: charges with resolver evidence; Glory a support builds from Life spent (Zerphi's Infamy, 50
per use from 5% of Life spent) only while the main skill's Life spending pays for 90% of its uses;
flask charges only while generation pays for them. The rest (Combo from other skills, distance
moved, standing still, recent blocks, Volatility, a skill's own Glory) is never sustained at the
calculated rate. Gems that lose their source are dropped on the next pass, and unrequested main
skills with such a condition are left out of the skill screen.

### 5.5 Clear speed (mapping and balanced modes)

PoB doesn't model clear speed, so it is estimated (`builder/search/objective.py`, `clear_estimate`)
and the result calls it approximate (confidence: low). The **clear score** is the monster life a
build clears per second in a typical map pack:

    clear = LIFE × PACK / ( PACK / targets × (LIFE / damage + 1 / uses per second) + TRAVEL / movement )

- **damage:** the boss objective's damage, except that on-death effects (Fiery Death's
  explosions, `ON_DEATH`) count, since clearing kills enemies and sets them off.
- **targets:** the enemies one use reaches, from the main skill's PoB output: `ProjectileCount` ×
  (1 + `ChainMax` + ½ × `PierceCount` + `ForkCountMax`) × (1 + (PACK − 1) × (`AreaOfEffectRadius` /
  40)²). That raw reach saturates smoothly at the pack size: 1 + (PACK − 1)(1 − e^−(reach − 1)/(PACK − 1)).
  A pierce counts half (only enemies behind the first); a fork counts one (its two projectiles
  leave at an angle). Minion skills read the `Minion.` fields. A skill whose area PoB doesn't report
  (Boneshatter's strike) counts as single-target.
- **uses per second:** PoB's `Speed` (the minion's for minion skills), 1 if PoB gives none.
  **movement:** `EffectiveMovementSpeedMod` (movement × action speed).
- **Constants (guesses):** a pack of 8 within a 4 m radius; 70,000 life per member (level-80
  base life 31,065 from PoB's table, ×1.75 for two magic and one rare among eight, +30% map
  modifiers); 2 s of walking between packs at base speed.

While damage is the limit, this reduces to the original formula, hit DPS × effective targets.
Once each use kills what it reaches, more damage hardly helps, and use speed, area and movement
speed set the pace, as they do in maps. The constants mostly decide where that switch happens.

**Balanced mode maximizes √(boss DPS × clear score)**, not a sum. The reasons:
- **Neither half can be traded to zero.** log √(B·C) = ½ log B + ½ log C, which falls without
  bound as either half nears 0. A sum would accept a build that clears well and can't kill a
  boss, or the reverse.
- **No unit problem.** The two numbers differ in size (a pack clearer's clear score can be several
  times its boss DPS). In a sum the bigger term, and with it the guessed constants, would decide
  the build. In a product, a constant factor on either half moves every build's score alike and
  changes no choice.
- **Equal value per percent:** +10% boss DPS is worth exactly +10% clear score. Scores stay
  logarithmic, so the feasibility weights keep their meaning (e^3 is still 20× the goal).

The skill screen, probe ranking and finalist all rank on the request's goal. Requirements first,
as before (`rank_key`).

**Measured (2026-10-24):** Lightning Arrow Deadeye with a bow, 20 divine, 240 s on 14 workers:

| Goal | Boss DPS | Clear (approx.) | √(boss × clear) | Uses/s | Movement | What changed |
|---|---|---|---|---|---|---|
| boss | 814,744 | 251,329 | 452,514 | 2.81 | ×1.12 | Wake of Destruction, Inexorable Critical I, Minion Pact II |
| mapping | 329,225 | 339,780 | 334,461 | 5.06 | ×1.65 | Voltaxic Rift, Rapid Attacks II, 35% movement-speed boots |
| balanced | 535,133 | 311,727 | 408,430 | 4.00 | ×1.45 | Inexorable Critical I, Lightning Attunement, the same boots |

Boss and mapping each won on their own goal. Balanced didn't: a second run found the same build
(406,723), but the boss build scores 452,514 on the balanced goal, 11% higher. The balanced search
settles among fast, lighter-hitting builds (attack speed pays twice there: damage and use time;
movement speed pays in clear). Boss DPS builds only pull ahead late: in the boss run, probes
ended at 118k DPS and the focus stage took one to 891k.

**So balanced mode runs a portfolio** (`run.py`, `replica_goals`): every third search of a
skeleton (5 of 14 here) maximizes boss DPS. Each goal keeps its own line through probes and
focus: boss searches continue from the best boss-DPS state, balanced searches from the best
state on the balanced value (which may be a boss search's). Every result is ranked on the
balanced value, recomputed from its boss DPS and clear score, so the finalist can be a boss
search's build, and the finalize polish then runs on the balanced goal. Starting every search
from the probe winner was tried first and changed nothing: the boss searches inherited the fast
build.

| Balanced run, same request | Boss DPS | Clear (approx.) | √(boss × clear) | Uses/s | Movement |
|---|---|---|---|---|---|
| before the portfolio | 535,133 | 311,727 | 408,430 | 4.00 | ×1.45 |
| with the portfolio | 849,693 | 299,077 | 504,106 | 2.86 | ×1.42 |
| (a fresh boss-mode run) | 897,135 | 247,517 | 471,228 | 2.80 | ×1.12 |

With the portfolio, a boss search found 890,871 DPS; the polish on the balanced goal swapped Wake
of Destruction for the 35% movement-speed boots. The result keeps 95% of boss mode's damage and
88% of mapping mode's clear, and beats the boss build on the balanced goal by 7%. Mapping mode
has no portfolio yet: it won on its own goal here.

## 6. Correction ledger (PoB gaps and exploits)

The ledger lives in `ledger/entries/*.yaml`, one entry per known PoB mistake or exploit:

```yaml
id: weapon-set-disabled-grant
title: Disabled weapon set still grants item skill/buff
kind: exploit            # pob_gap | pob_overcalc | exploit | game_bug
patches: ["0.5.4"]       # removed by GGG in 0.5.5
when:                    # predicate over the build
  item_in_inactive_weapon_set: { grants_skill: true }
effect:
  inject_mods: ["..."]   # PoB custom-modifier lines, so it interacts with the rest of the math
  # or: set_config / dps_multiplier / extra_damage_source / ban / discount
confidence: verified_by_you   # verified_by_you | datamined (game files) | community_confirmed | reported | theory
sources: ["user, 2026-10-22: removed in 0.5.5"]
test_in_game: "Equip X in weapon set 2, swap to set 1, check the buff icon persists."
status: retired          # proposed | approved | rejected | retired
reviewed_for: "0.5.5"
```

- **Effects are calculated inside PoB where possible.** Most entries inject custom modifier lines
  or config, so they stack correctly with everything else. A post-calculation multiplier or a
  separately computed damage source is the fallback.
- **Every number an entry touches gets an asterisk** in the result, along with the entry's
  confidence and its in-game test.
- **Calibration form:** after trying a build in game, you enter what the character sheet shows.
  The tool compares that with its prediction and proposes a new or adjusted entry.
- **Patch research workflow:** a repo skill (`/ledger-research`). For a patch, Claude reads patch
  notes, PoB2 bug reports and changelog, and community exploit threads. It writes proposed entries
  into `ledger/proposed/` and re-reviews existing entries, proposing to retire ones a patch fixed.
  You approve or reject each one in the web page's queue.

**As built (Phase 4, first pass).** Entries are `ledger/entries/*.yaml` lists. A `pob_gap` entry
has a regex `match` on a line PoB ignores and `replace` lines PoB parses (`{1}` = group 1,
`{g1*0.9}` = arithmetic, rounded; a unique's rolled range stays a range). On passives the bridge
adds the parsed modifiers to the tree node (and re-adds them whenever PoB re-parses an
ascendancy node); on uniques the lines are added to the item text with the original line's
variant tags. `flag:Name` / `if:Name <line>` make a correction conditional: a passive switches
Name on, or a `condition` entry names the skills that do (e.g. a skill that requires Glory). Every
correction a build uses is listed in its result with the entry's confidence; uncorrected ignored
lines are listed as "not modeled".

**Custom models (2026-10-24)** for mechanics a single modifier line can't express
(`builder/search/models.py`, inputs in `ledger/entries/custom-models.yaml`, tests in
`tests/test_models.py`). Each is a pure function of the build's lines, skills and a few PoB stats;
its effect goes to PoB as assumption lines (bridge `setAssumptions` kind `Line`: a parsed modifier
line, scaled, with ledger conditions, a model-input multiplier and a skill tag) or trigger rates,
and every effect is listed in the result with its basis and confidence:
- **Inputs inside PoB, so what-ifs see them.** The ledger turns each input line on a passive into
  `flag:Name` (a ledger condition) or `mult:Name N` (PoB multiplier `LedgerName`). The model's lines
  are linear in those multipliers around the current build (exact for the build, first order for
  a change: "more" lines as one factor per input, "increased" lines as value + slope), with one
  block of lines per on/off state of its conditions. Allocating Archon of the Storm or an Energy
  node shows its worth in a plain node what-if (Stormweaver Spark: what-if and commit agree
  exactly). Inputs on items count from the next resolve.
- **Inputs the bridge works out per calculation** (2026-11-07, the what-if limit): a model input
  that follows the build's items or own numbers goes to the bridge as kind `Derived` (name, how,
  the build's value; `models.derived`), PoB multiplier `Ledger<name>` set on every calculation
  (`engine/bridge.lua` DERIVED, a `calcs.perform` wrapper). Item counts (Safrin's Resolve and its
  kin: items with a resistance modifier of the element) come from the calculation's own items;
  output-derived inputs (Mana Tempest and Lunar Blessing uptimes, Sanguine Tides' gain, Guided
  Hand's boosted share, Harmony Within's Mana > Life, Melting Maelstrom's pulses as
  `LedgerAddedDPS`) are worked out from a what-if's own output, and the what-if calculates once
  more when they moved. Item, node and gem what-ifs all see them; the real trials are left for
  items that carry a model themselves (a resistance ring, Melting Maelstrom, model inputs on
  their lines: `Build.item_deltas`, top 3). Measured: 113 item what-ifs/s against 32/s with
  the trials (Spark Stormweaver + Mana Tempest, same score, `tests/test_engine_whatif.py`); a
  10-minute run of that request made 355 evaluations/s against 310/s with the trials (+14%),
  2.08M against 2.19M DPS (one run each; both ended with the storm at 0% uptime, so the model
  barely moved the score and the gap is run-to-run noise: `benchmarks/rescore_cost.py`).
- **Scored on Full DPS, the main group counts in it** (2026-11-07): with extra groups the
  objective scores Full DPS, and the main skill's group is now flagged for it too. A loaded
  build's own flags didn't promise that: gate 4's 2b75d reference scored Living Lightning
  alone (3,538) instead of 340,503, so its earlier ratios (x60) were inflated.
- **Elemental Archon:** 25% more Elemental spell damage × effect × uptime, and Exhaust All Power's
  crit grants × effect × uptime; uptime = D / (D + R + wait), D = 10 s × duration, R = 20 s /
  recovery speed (0 with Dominion), wait by source (Seething Body 0; Archon of the Storm half the
  time to spend maximum Mana; Archon of the Blizzard twice the Energy Shield recharge delay;
  Arbiter's Ignition one ignite). Spells with physical or chaos damage lose it while it lasts.
  Not counted for attack main skills. `theory` (durations datamined, regain timing assumed).
- **Meta-skill Energy:** a required meta gem that gains Energy (Cast on Critical, Cast on
  Elemental Ailment, Elemental Invocation) gets the other required spells socketed. Triggers per
  second = Energy per second from the main skill (crits × Power 20 × share of the boss's Ailment
  Threshold the crit deals; or shocks and ignites × 20) × Energy modifiers (gem 57/72/68%,
  increased, more, doubled, after a crit, refunds, half-cost Invocations) / (10 Energy per 0.1 s of
  the socketed spells' base cast times); Cast on Critical's 20% less damage, which PoB ignores, is
  added. PoB alone counts these spells at their full self-cast rate. Other metas' spells count 0.
- **Darkness:** added to every maximum-hit pool (objective `prepare`, also on final facts; PoB's
  own value kept as `PoB<Type>MaximumHitTaken`); PoB already removes Spirit ("You have no
  Spirit"), and the persistent-skill block skips adding skills without Spirit. `reported`.
- **Traveller's Wisdom:** attribute options 4-6 in the bridge (5% increased Damage, defences, Cost
  Efficiency), counted only while the notable is allocated; the attribute round scores them like
  Str/Dex/Int (falling back to the best half when switching all at once breaks a requirement), and
  the ascendancy round tries an allocation with it for real. PoB can't store the choice: the code
  shows those passives as Strength and carries the choice in a `<BuilderTraveller>` element the
  engine reads back; the result says which to pick in game.
- **Larger Time-Lost radius** (Baryanic Leylines): in the bridge, not in models.py. The jewel's
  socket gets its radius's node set made N% longer for each calculation while the passive is
  allocated, so PoB applies the jewel's lines to the extra passives. See "Radius jewels and other
  tree-changing items" (§9). `theory`.
- **Elemental Expression:** rate = min(main skill's melee crits per second, cooldown cap 4/s),
  counted as the most likely of its three effects (from Strength/Dexterity/Intelligence).
- **Iron Ward** (2026-10-25; the user's Iron Ward build calculated 0): PoB has the buff and its nova
  but reads none of the `warding_steel_*` stats, so the nova had no base damage. The model gives
  the nova the full store as base Physical damage (PoB skill data `PhysicalMin/Max`, so PoB scales
  it through the nova's own hit) and a use rate (`timeOverride`): the store (480% of the Physical
  damage prevented, up to 22,886 at gem level 20, read from PoB's level stats) refills at the
  boss's hit rate in PoB's boss config (one 979-Physical hit every 0.7 s at the Pinnacle preset,
  less evaded and blocked hits) × the % the build prevents, and the nova is released whenever full,
  at most once per 1 s use time; 200% more area when released full. Two "more damage" lines
  linear in Armour and flat physical reduction (PoB `PerStat`, exact at the build) let what-ifs see
  how Armour speeds it up. Iron Ward (with Plague Bearer and Savage Fury, buffs released by
  pressing them) counts as a button and is never added as a spare-Spirit filler. `theory`; forbid
  ledger entry `iron-ward-store` to switch it off. Tests: `tests/test_models.py`,
  `tests/test_engine_models.py`.
- **Extra damage sources count during the search:** while a build has spells a meta gem triggers
  or Elemental Expression, their groups are in Full DPS and the objective scores Full DPS.

**Coverage audit (2026-11-06; `builder/ledger/coverage.py`, `python -m builder.ledger.coverage
[--refresh]`).** PoB's gap list only holds lines its parser admits it ignores, so the audit checks
every mechanic source itself and gives each line one status: counted by PoB, a ledger entry
(translated, or recorded as no effect on what's calculated), a custom model or the condition
resolver, or not counted. Sources: passive and unique lines PoB ignores (gaps.json); every affix,
rune, Soul Core, Idol and jewel line through PoB's parser; every gem stat against its stat set's
stat map (PoB's skills tab uses the same test; monster skills left out); and lines PoB parses into
modifier names no calculation queries (the names PoB's Calc modules and classes pass to Sum, More,
Flag, Override, List, Max, Tabulate, HasMod, calcLib.mod/val and Item.lua's calcLocal, read from its
source as text; concatenated names count as wildcards). The PoB side is bridge `auditCoverage`
(one engine, ~10 s, `coverage.json` in the data dump). What isn't counted is ranked by mechanic
(damage, defence, speed, recovery, then flavour; behaviour stats such as projectile paths rank as
flavour), source (keystones, ascendancy passives, notables before small passives; uniques by
poe.ninja listings), and how many sources share the line.

| Not counted | Before (2026-11-06) | After the first batch |
|---|---|---|
| Passive lines PoB ignores | 711 (184 on notables, 99 ascendancy, 21 keystones) | 677 (164 notable, 89 ascendancy, 19 keystone) |
| Unique lines PoB ignores | 422 | 349 |
| Affix, rune, jewel lines PoB ignores | not measured | 1,459 of 10,958 (1,071 of them unique-only "exclusive" mods) |
| Lines PoB parses into nothing a calculation reads | not measured | 159 (51 passive, 18 unique, 90 affix; e.g. increased Presence Area) |
| Player gem stats PoB never reads or maps to nothing | not measured | 5,566 of 9,305 (493 about damage, 77 speed, 44 defence, 21 recovery; the rest behaviour or display) |

"Before" counts what the ledger translated then; "after" also counts the condition resolver's
evidence lines (it reads ignored lines too) and unique roll ranges that only fail as range text.
The first batch: 23 ledger entries (`ledger/entries/coverage-batch1.yaml`, the end of
`pob-gaps-no-effect.yaml`) and a new ledger kind `gem_stat` (`models.gem_stat_model`): a stat no
stat map reads becomes modifier lines scaled by its value at the gem's level × an uptime factor,
for the skill or (a buff) the whole build. Mana Tempest's gain as Lightning alone takes Spark
from 179 to 305 DPS on the bare test skeleton. Every result's "not modeled" list now also shows
the build's no-op lines and unread gem stats, with the reason. `tests/test_engine_ledger.py`
parses every ledger replacement line in PoB.

**Second pass (6-7 Nov 2026, after the user: "make damn sure you're not taking its word on anything").** The audit now
also covers (e) every active skill alone on a plain character (bridge `auditSkills`), (f) lines whose condition can never
switch on (`builder/ledger/parse_audit.py`: who sets each condition and multiplier: lines, skills, PoB's calculations,
Configuration options and whether the optimizer turns them on), (g) lines whose parse lost part of the text (more read
as increased, a lost sign, number, condition or restriction), every current variant of every unique (905 lines the item
parse didn't select: Megalomaniac, Grip of Kulemak, flasks and charms) and Timeless jewel passives (431). Every passive,
affix and rune line in the data dump goes through the checks (checked against tree.json and mods.json). (h) Spot-check
of PoB's data against poe2db: Spark, Fireball, Ice Nova, Arc, Lightning Arrow, Boneshatter, Iron Ward and Frostflame
Nova at level 20, Feathered Raiment, Sapphire Ring, Astramentis, Headhunter and Ingenuity: all match.

| Not counted (after the second pass) | Count |
|---|---|
| Lines whose condition never switches on (f) | 386 (431 before the condition resolver's new boss-fight rules) |
| Lines whose parse looks wrong (g) | 87, to check by hand |
| Damaging non-attack skills that calculate 0 alone (e) | 23 (+1 counted by a custom model) |
| Unique lines PoB ignores, every current variant | 378 |
| Timeless jewel lines PoB ignores | 36 |

A result's not-modeled list adds, per build, lines whose condition is off in that build and lines PoB gates by an
uptime it never works out (Guided Hand's Ancestral Boost). The condition resolver now turns on "been Hit / Blocked
Recently" from the boss's hit rate and the build's evade and block, "Have Energy Shield", "used a Skill Recently", and
"Melee Hit Recently" / "at Close Range" for a melee main skill. One-off and partial effects count against the fight
(the manager's rule, 6 Nov): Decimating Strike as x1/(1 - f); entries an assumption already counts at its maximum say
`absorbed_by`, not "no effect". Harmony Within is a model (only while unreserved Mana is above Life); Now and Again's
Repeat and Echo come from the main skill's skill types; a flask that applies its effect constantly is up all the time.

Not modeled yet: other Archons (Undeath, Nature's; Archon of Chayula is a PoB skill), Seething
Body's hold at High Infernal Flame, Ritual Cadence, other meta gems, supports for spells a meta gem
triggers, a meta gem the optimizer picks by itself, and hits per use (Spark's projectiles) for
Energy. Invocations count as buttons (you press them to release their Energy); the spells a meta
gem triggers don't. Still needing a custom model: Blood Mage's Sanguine Tides, Thorns on melee hit,
Endurance-charge consumption, Empowered-attack extra damage.

## 7. Data and prices

- **Game data:** `uv run builder data dump` boots the pinned PoB and serializes its loaded tables
  (gems, skills, tree, bases, mods, uniques, runes, augments) to JSON. There is no regex parsing
  of Lua.
- **Prices:** documented poe.ninja PoE2 economy endpoints (`builder/data/prices.py`). Cached with
  timestamps and ETags, refreshed on demand at most hourly. poe.ninja's build/character endpoints are **not**
  used (their policy forbids third-party use), which is why seeds come from pasted PoB codes.
- **Rare price model** (`builder/data/rare_prices.py`): log price = base[slot] + Σ factor[tier] over
  the affixes + stack × (tier-1 affixes beyond the second, counting groups with lower tiers) (tier 1 = the best the base can roll,
  4 = lower; the base type isn't a term yet, too few samples). The Phase 3 estimate is the prior
  (stack 0). **Calibrate rare prices** on the web page
  (`builder/report/calibrate.py`) prices 24 representative packages on the official trade site: the
  latest result's rares (two per slot at most) and a generic set per slot (life, resistances,
  damage, speed). Each is one search (instant buyout, every affix at or above its tier's floor,
  cheapest first) and one fetch of the ten cheapest; the package's price is the median of the five
  cheapest, converted with poe.ninja's currency rates. A ridge regression in log space toward the
  prior fits the model (thin data stays near the prior; a sample backed by under five listings
  weighs in proportion). It's stored per league with the fit date
  and its samples (`data/prices/<league>/rare_model.json`), reaches the workers in the payload, and
  labels each rare "calibrated DATE (n trade samples)" or, under three samples for that slot,
  "estimate (thin data …)". Prices have a floor (0.002 divine), so **nothing is ever priced at 0**.
- **Trade API** (`builder/data/trade.py`): used only when the user clicks (a trade link, or the
  calibration job); never polled. It follows GGG's rate-limit headers (X-Rate-Limit-Rules, the
  limits and their -State), keeps one request per window spare for the user's own trade tabs,
  pads each window (arrivals jitter), honors Retry-After, keeps its history on disk across
  restarts, sends a descriptive User-Agent (no email; `POE2_BUILDER_CONTACT` adds a contact), and
  caches searches (a day) and calibration samples (six hours).
- **Unique versions** (`builder/data/unique_versions.py`): poe.ninja prices a unique once, whatever
  its variants. When the user clicks Trade on a unique whose variants the search chose, the search for
  that exact version and the median of its five cheapest asks are kept per (unique, variants) in
  `data/prices/<league>/unique_versions.json`. From then on the shopping list prices that version with
  the date, for up to a week. A version with no listings keeps the feed's price, labelled "this
  version isn't listed", with what copies sharing all but one of its lines ask. **Price unique
  versions** on the web page (`builder/report/version_prices.py`, user-started, like calibration)
  fills the same table for every From Nothing keystone and Controlled Metamorphosis ring: 41
  searches, and a fetch for each listed version, about 7 minutes at the site's pace. The search
  budgets those versions at their trade price and doesn't offer versions nobody lists (§9 "Radius
  jewels").
- **Trade links** (`builder/report/shopping.py`): one per shopping-list line, made when clicked. A
  rare's search starts strict and loosens only when nothing is listed: exact base and modeled rolls,
  then any base of the class at each tier's floor (weapons, jewels and flasks keep their base), then
  all but one affix. Stat ids come from the trade hashes PoB exports with every mod
  (`explicit.stat_<hash>`, checked against `/api/trade2/data/stats`, cached a week, or PoB's copy).

## 8. Quality gates (the old tool had none that mattered)

1. **Engine fidelity.** Reference PoB codes loaded headless must reproduce the PoB GUI's DPS and
   defences exactly.
2. **Delta agreement.** A random delta evaluation must match a full recalculation within 0.1%.
3. **Round trip.** Every exported code reloads to the same numbers.
4. **Optimizer quality.** For each reference build (PoB codes you paste from strong builds), run
   the same skeleton at a similar budget. The target is ≥ reference DPS with equal-or-better
   defences within 10 minutes. Re-optimizing a seeded reference must never make it worse.
5. **Constraint compliance.** Randomized request fuzzing: every result passes every hard
   constraint, or is reported infeasible with a reason. 100%, no exceptions.
   (`benchmarks/fuzz_constraints.py`: each result's PoB code is reloaded and rechecked
   independently; bans, button cap and budget must hold even in infeasible results.)
6. **Acceptance specs.** The three `Custom builds` concepts (Ice Shot Gemling pure-Armour MoM with
   3 buttons; Little Minions Disciple of Varashta with 2 buttons and its ban list; Explosive
   Transmutation ascendancy comparison) are re-expressed as requests and must produce results that
   honor every stated requirement.
7. **Throughput dashboard.** Evaluations per second, tracked per release.
8. **Version cross-check.** `benchmarks/compare_versions.py` on the reference builds after every
   PoB pin change; every difference is either explained (new data, newly supported modifier) or
   recorded as a suspected PoB bug in `ledger/proposed/`.

## 9. Phases

| Phase | Work | Exit criteria |
|---|---|---|
| **0. Cleanup + engine spike** ✅ 2026-10-22 | Deleted `target*`, `dist`, stray `--help` (~262 GB freed); old source/docs in `legacy/`; `git init`; PoB2 dev pinned; headless boot on PoB's LuaJIT; bridge; test builds; gates; worker pool; release cross-check tool | Gates 1–3 pass on 4 generated builds and 5 of the user's builds; the release reproduces the PoB app's numbers exactly on all 5; ~3,200 what-ifs/s measured |
| **1. Data, requests, UI shell** ✅ 2026-10-22 | Data dump (`python -m builder.data dump`); poe.ninja price feed; request schema + constraint compiler with tests; local web page (`python -m builder.web`): request form, saved requests, paste a code or share link → stats + Requested vs Delivered | Done. The progress stream moves to Phase 2 with the optimizer it reports on |
| **2. Optimizer core** ✅ 2026-10-23 | Skeletons + probes (successive halving, replicas); gems (accelerated gem what-ifs, persistent skills under Spirit); tree (lazy-greedy paths, Steiner pairs, prune/regrow, attribute choices, exact ascendancy enumeration); uniques-only gear with budget at the source; condition resolver + quest rewards; feasibility penalties; kicks; Full DPS finalize with reload check; web page runs (`Optimize`, streamed progress, result + code); CLI `python -m builder.search` | Done. Beats naive baselines on all four benchmark skeletons in 2 minutes: Ice Shot Deadeye ×3.2, Spark Stormweaver ×8.5, Boneshatter Titan ×3.6, Raise Zombie Infernalist ×9.7 Full DPS vs greedy + uniques (`benchmarks/results/optimizer-20261023-023030.json`), all feasible, code verified, independent recheck agrees. Gate 5: 30/30 random requests over three seeds. Gates 1–3 still pass, fidelity exact on the release |
| **3. Rares, budget, sockets** ✅ 2026-10-23 (partly) | Done: rares built affix by affix with tier/roll caps per gear tier; a rare price model (uncalibrated until the user calibrates it); λ budget allocation; runes/Soul Cores/Idols in sockets with per-character limits; rare and unique jewels in tree sockets; skill-cost sustain floor; every skill as a main skill (granted skills, trigger-rate assumptions, stat sets); rare price calibration against the official trade site ✅ 2026-10-24 (§7, Phase 5 findings); dual wielding, weapon swap, flasks and charms, seed codes and the Ritualist's third ring ✅ 2026-10-24 (Phase 3 follow-up findings). radius and Time-Lost jewels, Megalomaniac, jewels that free nodes from the connection rule, and a tree validity check ✅ 2026-10-24 ("Radius jewels and other tree-changing items"). Not yet: timeless jewels, corruption/desecration, weapon-set passive points | Gate 4: 3 of 4 usable reference builds beaten at their own defences (Explosive Transmutation ×14, Resonating Shield ×4.4, Ice Nova ×24; `benchmarks/results/gate4-20261023-155225.json`). The miss: Ritualist Explosive Spear ×0.11, built on dual wielding and an item-granted keystone, neither modeled then; now dual wielding and the Ritualist's third ring are modeled, and the stat set and condition sources are searched on purpose (Gate 4's Ritualist swing, below): ×0.55, ×0.60 and ×0.34 on three consecutive 10-minute runs of the committed code (`benchmarks/results/gate4-20261024-192040.json`, `-193046`, `-194050`; ×0.47, ×0.60 and ×0.53 before `c02c380`, `-175338`, `-180401`, `-181427`), every floor met, up from ×0.05 or ×0.23 by luck of the stat set (`gate4-20261024-162050.json`, `-153535`). The rest of the gap: an item-granted keystone (Black Scythe Training) and Megalomaniac and Heart of the Well, which the search doesn't propose; the reference loaded as a seed starts at 608K and short of Spirit, with its code's own config switches reset (2.42M with them: enemy resistances at -100, six Frenzy Charges). The user's 4,000-Mana Gemling request is met; Little Minions meets its 1.5M DPS gate (1.92M) |
| **4. Ledger + exploits** (started 2026-10-24) | Done: PoB's own gap list (885 passive, 454 unique lines it ignores); per-build blind spots in every result; ledger kinds `pob_gap` (translate an ignored line into lines PoB calculates), `pob_wrong` (replace a unique line PoB miscalculates) and `condition` (skills that switch a correction on); first research pass over 30 high-impact mechanics (43 ledger entries in all); custom models for Elemental Archon, meta-skill Energy, Darkness, Traveller's Wisdom, Elemental Expression and Baryanic Leylines' larger Time-Lost radius (§6). Not yet: approval queue, calibration form, exploits, the remaining custom models | Asterisked results; at least one exploit that works on the current patch modeled end to end |
| **5. Results polish** (started 2026-10-24) | Done: Requested vs Delivered; shopping list in every result (slot, base, a rare's target affixes with tier and roll range, a unique's name and variant, runes and lineage gems, price with its confidence, total against the budget) with official trade-site links made on click; a chosen unique version priced from the trade site on click, and a Price unique versions job whose prices the search budgets From Nothing and Controlled Metamorphosis with; test-in-game checklist for every asterisked or not-modeled line. Not yet: saved history | Gate 6 |
| **6. 1.0 refresh** | After PoB2 ships 1.0 support: move pin, dump data, rerun benchmarks, ledger review + research; recheck the 0.5 jewel craft (`JEWEL_CRAFTS`: four mods plus the effect line) and the tier-1 cap; recalibrate rare prices | All gates green on 1.0 data |

A usable MVP (real builds with uniques and simple rares, constraints honored) arrives at the end
of Phase 2. Full v1 arrives at the end of Phase 5.

### Still missing (collected 2026-10-25)

One list of every open item; the findings sections below have the details. Remove items here as
they land.

**Builds the optimizer can't make yet**
- Meta gems, all of them (plan rewritten 2026-11-07 by MECH2; the earlier one assumed most metas were item-only, which
  was wrong). The 0.5 game files (docs/GAMEFILES.md) have 25 live Meta gems: 17 socketable, 4 from uniques or a base
  item (Cast on Block: Svalinn, Thundergod's Wrath: Mjolner, Cast on Charm Use: Bijouborne, Spirit Vessel: Forgotten
  Warden, Spellslinger: Dueling Wand), 4 from ascendancy notables (Called Shots, Mirage Deadeye, Hollow Form, Fire Spell
  on Hit). Curse on Block, Cast on Melee Stun and Cast on Melee Kill are gone (the files and poe2db agree). The meta
  round takes its candidates from the gem data (`Gems.meta_candidates`), and every Meta gem it can't propose yet goes
  into the result with the reason (`models.meta_handling`; a test checks each live one has a model or a reason).
  Slices, one per turn:
  1. *(done)* Energy metas triggered by what the build already does, one spell each: Cast on Critical, Cast on
     Elemental Ailment, Cast on Dodge (4.6 m rolls at the user's one per 2 s; a build counting on it loses the 0.75 s each roll takes).
  2. *(done)* Supports for the meta group: the supports step sweeps the meta group too (its own shortlist; PoB's
     `supportCandidates` for the group; the meta gem and spell keep their levels), after the main group.
  3. *(done)* Several spells per meta: step "meta spells" tries one more spell for real (a round triggers every spell
     and costs all their Energy), up to 3 spells; a meta gem's spells and supports share its 5 sockets (assumed, the
     cautious reading). Boundless Energy I/II (+35/45% Energy) and Energy Retention (35% chance to refund half) are read
     from the meta group's supports (game files; PoB reads neither) and tried for real in the meta group's sweep.
  4. *(done for Elemental and Barrier)* Invocations within the button cap: the meta round offers an Invocation only
     while the build's buttons (`Gems.buttons`, constraints' rule) leave room, else it's left out with that reason.
     Invocations are instant (game files), so pressing costs no time; assumed pressed before the 500 Energy store fills.
     Still open: Feral Invocation (a clone uses its socketed Attacks, Energy cost per 10 ms of base attack time, 1 Energy
     per 20 Mana spent): the Energy model prices triggered Spells only. Reaper's Invocation and Cast on Minion Death gain
     nothing on a boss; they stay labelled.
     Barrier Invocation's Energy now counts only the Energy Shield that returns between landed hits (regeneration,
     recharge after the delay): it used to count a full hit every time, so a bare 40 ES Titan kept it.
  5. Totems. *(done for Spell Totem)* PoB counts one totem casting the spell at 25% less cast speed, fixes the limit
     at 2 and reads none of the charges. Step "totems" sockets the main spell in Spell Totem (a Totemable Spell, no
     Cooldown) and keeps it if the build scores better; `models.totem_model` prices it from the game files: 3 charges
     per totem, 8 s (+20% per Endurance Charge), 10% more damage per Power Charge, 1/2/3 totems at gem levels 1/14/23.
     Totems up = charges made per second x duration / 3, capped at the limit; the extra totems count as cast speed (an
     ignite doesn't add up across totems). The totem's hits and casts are not yours (assumed): they make no charges and
     feed no meta's Energy. Totem metas count as buttons. Still open: Ancestral Warrior Totem (Attacks, 3 Endurance
     Charges; needs attacks priced, as Feral Invocation) and Mortar Cannon (Grenade skills). Conditions the resolver
     turns on from the main skill's hits (crit recently, etc.) still read the totem's hits as yours.
  6. Marks and strikes: Pounce (Werewolf slam), Hand of Chayula and Called Shots trigger socketed Marks. *(the Mark
     model done)* PoB keeps any enabled Mark up and unconsumed, its buff part always yours. `models.mark_model` scales
     the Mark's effect (a skill-scoped "more Effect of your Curses" line) to what consumption leaves on a boss (game
     files: 8 s Marks, 0.5 s casts, Sniper's 6 s cooldown, the others 0.5 s): Sniper's Mark lands on one crit per Mark;
     Voltaic / Freezing Mark's 10 s buff comes once per 30 s Electrocute / Freeze of the boss (assumed; none if the main
     skill can't inflict it), times the share of time the boss is marked. A Mark you cast takes 0.5 s per application
     from the main skill. Triggered Marks run at the trigger's cooldown (Pounce) or 5 s (Called Shots); Hand of Chayula's
     rate isn't read yet (used when the Mark is needed, labelled). The skill you press for a Mark (the Mark, Pounce on its
     cooldown, Hand of Chayula) costs its use time. Freeze and Electrocute are read from PoB's FreezeBuildupAvg /
     ElectrocuteBuildupAvg (its ...ChanceOnHit outputs are Ignite and Shock only). Step "marks" (gems.mark_round) tries
     each Mark the model gives something (Sniper's with crits, Voltaic / Freezing when the main skill builds the
     ailment; not Bloodhound's) cast by you, in Pounce or Hand of Chayula, or in a Called Shots group the build has, and
     keeps the best if the build scores better and its buttons fit the cap. Hand of Chayula's increased Mark effect and
     Pounce's own damage aren't read.
  7. Blasphemy in the Spirit round (curses as auras, 60 Spirit each). *(Blasphemy done)* PoB prices it as the game
     files do (60 Spirit per socketed Curse; the support's Curse effect -50% at gem level 1 to -41% at 20) and keeps the
     aura's Curse on the boss. The search had never proposed a Curse: the Spirit step (gems.blasphemy_option) now offers
     the best live Curse in Blasphemy when the Spirit left meets the floor (one Curse: the enemy's limit), and takes the
     whole group out if that scores better (its Curse alone would be a button). Raised later to a higher gem level, as
     every skill and meta gem the search adds is (gems.relevel_added: persistent, Blasphemy, meta, Mark, Mirage and roar
     groups and a totem meta; supports keep theirs). *(Mirages done)* PoB counts an Attack socketed in
     Mirage Archer / Mirage Deadeye as always used by you at the support's 30% / 50% less damage (its mirage code is PoE1's
     and never runs). `models.mirage_model` scales it to the share of time a Mirage is up (game files: the spawn skills'
     10 s cooldown, in one cooldown group for both, assumed shared, so Deadeye's, firing on every shot, takes it; 5000 /
     4000 ms + 50 per gem level and per quality %; duration modifiers not read), counts the group in the score, and
     takes one 0.75 s dodge roll per 10 s from the main skill for Mirage Archer unless Cast on Dodge already rolls. Step
     "mirages" (gems.mirage_round) tries the best ranged Attacks the build doesn't use (ranked by PoB's Full DPS, top 3
     for real) in a Mirage Deadeye group the build has, else in a new Mirage Archer group within the spare-Spirit
     floor. *(Ferocious Roar done)* PoB reads none of the roar's own stats and counts Rage only for builds that can
     gain it. `models.roar_model`: a roar on its 8 s cooldown gains 2 Rage per boss Power (40, capped at 30), held 4 s,
     then 5 lost per second (game files' Rage keyword): 25 Rage on average, as 1% more Attack damage each (skipped if
     PoB already counts Rage); the 1.1 s roar takes its share of the main skill's time. Its two Empowered hits (20 Power
     / 8) Break 6147 Armour each at gem level 20: when that covers the boss's base Armour (PoB's preset, 8063 at
     Pinnacle) the "Armour Broken" condition goes on (Fully Broken 12 s per 8 s; conditions.roar_evidence). Needs a
     Talisman (PoB disables only Attacks for a wrong weapon: the bridge's wrongWeapon). Step "roar" (gems.roar_round)
     tries it for an Attack main skill within the button cap. Not counted: loss paused by boss hits, Rage-per lines,
     Bear-form changes, the Endurance Charge cooldown bypass (raised to higher gem levels later: gems.relevel_added). A
     socketed human-form Warcry (PoB prices the support) isn't proposed: the search has no Warcries yet.
  8. Granted metas when the build has their source: the item ones as unique proposals (Svalinn, Mjolner, Bijouborne,
     Forgotten Warden, a Dueling Wand base), the ascendancy ones with their notable (Fire Spell on Hit's Energy as
     Thundergod's Wrath's, at the notable's level). Hollow Form (Martial Artist) uses Power Charges. *(Deadeye's done)* A notable granting
     a meta adds nothing until its group holds what it uses, so the ascendancy round tries the best allocation with each
     such notable (tree.GRANTED_METAS: Called Shots, Mirage Deadeye) with its group filled by the marks / mirages round
     (gems.fill_granted), kept if it beats the best allocation without it (tree.granted_trial). PoB gives a granted group
     a source (it reads as fromItem) and doesn't flag a Mark in Called Shots as triggered: the marks round now finds that
     group, and models.mark_use prices its Mark at one per 5 s, no button, no time taken from the main skill (it had
     been priced as self-cast). Gems in those groups are raised later (gems.relevel_added). *(Item metas done)* Step
     "granted metas" (gems.granted_meta_round) puts a spell in each empty meta group an item grants that has an Energy
     model (Thundergod's Wrath, Cast on Block, Spellslinger), the group counting in Full DPS (PoB's what-if ranks its
     spells only then). Full gear rounds try each affordable unique granting one (gear.GRANTS_META: Mjolner, Svalinn)
     for real with its group filled (gear.granted_meta_trials). The meta round no longer stops because an item or notable
     grants a meta, so Cast on Critical can join Thundergod's Wrath as in 2b75d. Mjolner had never been offered: the
     trade feed names it Mjölner (the payload now keys prices by the accent-free name too). *(MECH10)* A unique's trial
     first re-routes the tree to its attribute requirements (tree.fit_requirements): 2b75d's free search now takes
     Mjolner (gate 4 x1.36, was x0.80). *(MECH13, gate 4 on 44b1f06)* 2b75d x0.41, FAILS: Mjolner not found this run
     (every 2b75d pass had it: x1.18 to x1.90; every miss failed: x0.80, x0.41); 2b75b x2.81 (was x6.06: no Three
     Dragons this time); 2b75e x24.54. 44b1f06 offers 24 more uniques and tries Forgotten Warden, which takes trial time. Every Energy meta's own Energy comes from its gem level (game files: 3% per
     level above 1, Elemental Invocation 3.6%; no quality bonus), read from the bridge: the fixed 72% (PoB's data) had
     counted Mjolner's level-11 Thundergod's Wrath (30%) more than twice over. *(Fire Spell on Hit done)* Smith of
     Kitava's Heat of the Forge is in tree.GRANTED_METAS; its group (PoB's skill: Fire Spell on Melee Hit, at PoB's level 20
     for the notable) is filled by the granted-meta round and priced as Thundergod's Wrath. *(Hollow Form done, MECH11)*
     Hollow Form Technique is Martial Artist's (Monk), not Chayula's. Its trial moves the main melee Attack and its
     supports into the Hollow Form group, the old group switched off (gems.hollow_round), kept if it scores better
     within the cap. You press Hollow Form (a pressed meta in a granted group with something in it is now a button), and
     PoB prices the Attack at the support's 30% less attack speed and 15% less damage. models.hollow_model adds 2 images
     per use that finds a Power Charge (game files, poe2db); one image per use without one is assumed (no stat gives
     it), and Hollow Form is a Power Charge consumer at the Attack's speed, so those charges aren't held
     (conditions). Not counted: the Attack's own attack-time modifier (Hollow Form channels at 70% of the weapon's), a
     skill part on the moved Attack (reset), supports added later (the support rounds skip a granted main group). Not
     yet: a second spell in a granted group. *(Spirit Vessel priced by PoB, MECH12; not proposed by the search yet)* engine/bridge.lua installSpiritVessel adds the monster below as a PoB minion, gives Spirit Vessel a minion list, makes the socketed Bear/Werewolf/Wyvern skills its skills (with 20% more damage per different one, nothing when empty) and disables them for you; models.spirit_vessel_notes puts the assumptions in the guide. The bridge's activeSkills `disabled` had always read false on current PoB (it read v0.23's activeSkill.skillFlags; the flags are on the stat set now): fixed, so skills PoB disables (wrong weapon, a shield missing, ...) now leave the models too. Still to do: the search proposing Forgotten Warden with its group filled. First prices, at gem level 16 (minion level 32 by PoB's rule) on a bare level 90: Cross Slash about 21 DPS, so the companion's level is the assumption that matters most. Spirit Vessel (Forgotten Warden's Level 16 skill) summons a companion that uses copies of the socketed Bear, Werewolf and Wyvern skills, 20% more damage per different socketed skill; its hidden support makes them unusable for you (game files, poe2db agree). The monster (MonsterVarieties Metadata/Monsters/Companions/SpiritVessel: DamageMultiplier 210, LifeMultiplier 210, AttackSpeed 1000 ms, AttackCrit 5%, mod UniqueSpiritVesselMonsterModAttackSpeed1 +25% attack speed) has no PoB minion entry, so PoB prices nothing for it. To price it: the bridge adds a minions entry with those numbers and the socketed skills as its skill list, and gives SpiritVesselPlayer a minionList (PoB's minion maths at the monster ally damage table), plus the 20% more per skill. Not checked: whether the copies keep their supports, the companion's level (16 or the player's), whether PoB's player shapeshift skills work as minion skills. MonsterVarieties needs a per-column skip in tools/datamine/export.mjs (one array column fails to read). *(Bijouborne done, MECH11)* Cast on Charm Use
     gains 2 Energy per charm charge used (game files: cast_on_using_charm_gain_X_centienergy_per_charm_charge_used 200),
     at the charges the equipped charms spend against a boss (flasks.charm_charges_used: each used as its generated
     charges allow, not again while its effect lasts, never when it waits for a kill; assumptions.charm_stats). Like the
     flask model, a charm is assumed used as soon as it can be, whatever its trigger (Frozen, Stunned, ...): its trigger
     on a boss isn't checked. Bijouborne is tried by the gear round's granted-meta trials (GRANTS_META, now that the
     meta has a model); no gate build has charms that generate charges, so it brings no spell there yet. *(Dueling Wand done, MECH11)*
     The gear round's granted-meta trials also build a rare on each base whose implicit grants a meta (a Dueling Wand's
     Spellslinger: its bare base scores nothing for the meta, so the rare builder's base ranking never chose it) and
     try it with its group filled (gear.build_rare's base_name). Rares all read "Rare Wand": the trial tells them apart
     by base. Spellslinger is an Invocation, so a button. Not yet: a base whose implicit is one of several variants
     (Absent Amulet: Cast on Elemental Ailment / Critical / Dodge, Archmage, ...): the rare text would carry every
     variant line, and which one PoB applies isn't checked.
  9. *(done, MECH12)* The meta round in kicks and seeds. The meta round adds a group only when the build has none, so
     the first meta it kept (or a seed's) stayed for the whole search, though later gear and tree change which meta
     the build feeds most. Kicks now include "meta" (Search.kick_meta) while the build has a meta group the search
     may take out: its own, or a seed's whose meta isn't required; never one an item or notable grants. The meta
     steps then run in that same pass rather than at the next sweep; the run keeps the best build seen.
- Unresolved gems: 37 gems PoB carries but whose source the game-file rules don't read yet (0.5 league content such
  as Explosive Transmutation, Detonate Living and the Runic and Verisium skills; Grenade, Requiem, Gelid Palm and
  others). They stay usable. Find their sources (league tables, uniques whose PoB text names them differently).
- Weapon-set passive points.
- Timeless jewels (need PoB's seed tables), Voices' Sinister sockets, Split Personality (unpriced),
  Pathfinder's alternate starts (PoB doesn't path them), corrupted jewel implicits.
- Corruption and desecration as crafting steps.
- Raising attributes on purpose for higher Spirit-gem levels; valuing Spirit on gear before a skill
  can use it.
- Ascendancy passives as condition sources.

**Damage PoB ignores that needs a custom model** (§6)
- Undeath and Nature's Archons, Seething Body at High Infernal Flame, Ritual Cadence, Blood Mage's
  Sanguine Tides, Thorns on melee hit, Endurance-charge consumption, Empowered-attack extra damage,
  hits per use (e.g. Spark's projectiles) for meta-gem Energy.

**Rules that are still assumed rather than checked**
- Charge rates: once a generator exists, charges count as always up (overestimates builds that
  consume them, e.g. Frenzy-charged Explosive Spear).
- Life sacrificed on use (Extraction, Guatelitzi's Ablation) isn't checked against recovery.
- Infused and Empowered stat sets are chosen by score, without checking for an infusion or
  empowering source.
- A requested main skill with a usage condition is still calculated as if usable at will.

**Prices**
- Non-jewel rares aren't priced as crafts when nobody sells them; strict trade searches rarely match.
- Megalomaniac and Against the Darkness versions are budgeted at poe.ninja's single price.
- "Calibrate rare prices" and "Price unique versions" are user-started jobs; until they've run,
  those prices are rough.

**The mechanics catalog (7 Nov 2026; the user: "we NEED an exhaustive list, so you can start planning how to model and
plan for those missing mechanics when making a build")**: `uv run python -m builder.ledger.mechanics` groups the coverage
audit's lines under the mechanic they depend on (`data/pob-*/mechanics.json`, `docs/MECHANICS.md`, and the web page's
Mechanics page at /mechanics: search and filters). 899 mechanics from four sources: 27 reviewed systemic mechanics with
plans (`ledger/mechanics/catalog.yaml`), poe2db's keyword glossary (766 keywords, `ledger/mechanics/keywords_poe2db.json`),
capitalised game terms in every line and gem description, and PoB's 547 Configuration options (each linked to its
mechanic, with whether the optimizer turns it on). PoB's status per mechanic comes from the audit's evidence: 134 none, 9
wrong, 24 config-only, 258 partial, 95 full (379 keywords have no lines in the data). The catalog decides the order of the
modeling work from now on; highest first: ailment uptimes, minions and totems, triggered skills, meta Energy, Infusions,
'Recently' conditions, buildup ailments, charges, flasks and charms, Withered and curses, Presence, Glory, Heavy Stun.

| Line-level holes closed (7 Nov) | Before | After |
|---|---|---|
| Attacks in the zero-damage sweep | not checked (no weapon) | 152 checked with a plain weapon of their kind |
| Minion skills in the sweep | not read | 42 checked by their minion's damage |
| Skills that calculate 0 alone | 23 (non-attack only) | 40 (attacks and minions included) |
| Gem stats sorted as flavour | 4,931 | 4,516 (539 re-sorted as behaviour that changes damage) |
| Base items' implicit lines | not read | 601 read, 135 PoB ignores |

**Mechanics nothing counts (coverage audit, §6; ranked list in `data/pob-*/coverage-report.json`, split by area with
`python -m builder.ledger.coverage --areas FILE`)**
- PoB ignores: keystones and ascendancy passives (Ritual Cadence, Resonance, Necromantic Talisman, Elemental
  Equilibrium, Ancestral Bond, Sanguine Tides), Blackflame's Withered stacks, Thorns on melee hit, Safrin's / Eshtera's /
  Zaida's resistances per equipped item (an item-counting model; whether all-resistance mods count is unknown).
- Never switches on (item f, 386 lines): conditions set only by a Configuration option the optimizer leaves off.
  Biggest: Immobilised, Killed Recently, Moving / Stationary (one or the other, part of a fight: a line can't say how
  much), Frozen, Ignited (yourself), Missing Runic Ward, Dazed, Mana Spent Recently. They need uptime rules in the
  condition resolver (or a correction that scales the parsed line), each labelled.
- Parsed but lost part (item g, 87 to check by hand), e.g. "25% chance on Shocking Enemies to create Shocked Ground"
  parsed as 20%.
- Damaging skills that calculate 0 alone (item e, 23): Bitter Dead / Volatile Dead (corpses), Elemental Storm,
  Valako's Charge, Abyssal Apparition, the ballistas and Shockwave Totem, Dark Effigy, the empowering warcries. Attacks
  weren't checked (they need a weapon), nor minions (their damage isn't read by the sweep yet).
- The user's examples still open: Melting Maelstrom (damage pulses of Mana spent; self-damage when it ends),
  Arakaali's Gift (a charm used when you're Poisoned; recovery from the other flask), Bastion of Light (Blind every
  0.25 s with a shield raised; Parried, which poe2db gives no number for), Undying Hate's Tribute passives (Grand
  Tribute: remnant range; Twice Bled: 20% of prevented Physical recouped as Life at 100 Tribute). Guided Hand: shown
  per build as "condition off" (PoB has no uptime for "the next Attack after Heavy Stunning"); a heavy-stun rate model
  would count it.
- Increased / reduced Presence Area: PoB parses it and nothing reads it (only "in your Presence" conditions).
- Gem stats: Ember Fusillade per ember, Toxic Growth / Toxic Domain pustules, plant skills when Wet, hazards, Flame Wall
  / Incinerate Energy, Tornado Shot's copied projectiles (PoB has no copies at all), and support gems' stats
  (gem_stat covers active skills only).
- Affix lines aren't corrected in items yet: a ledger entry only labels them.

**Ledger and exploits (Phase 4)**
- The approval queue for proposed ledger entries, the calibration form for in-game numbers, and any
  exploit that works on the current patch.
- Clear speed (mapping and balanced goals) is our own estimate, not PoB's.

**Web page**
- Saved history of past results.
- Small passives can't be required or banned by name (they share names); class starts aren't drawn
  with the game's art; the best-so-far summary can lag during long search stages.

**PoE2 1.0 (Dec 11, 2026)**
- After PoB ships 1.0: move the pin, re-dump data, rerun every gate, review the ledger, recheck the
  jewel craft rules and the tier-1 cap, recalibrate rare prices.

### Radius jewels and other tree-changing items (2026-10-24)

The user asked (2026-10-24) that passive choices take into account every jewel and item that lets
the tree allocate inside a radius, start from elsewhere, transform nodes in a radius or add effects
to them, and that every allocated node has a valid path. The inventory below comes from the pinned
PoB's data and code, not from memory. Paths are relative to `vendor/PathOfBuilding-PoE2/src`.

**Radii** (`Modules/Data.lua:668`): Small 1000, Medium 1150, Large 1300, Very Large 1500, and eight
"Variable" rings (650–950 up to 1800–2100) for Controlled Metamorphosis. The values are tree units ×
1.2 (`PassiveTreeJewelDistanceMultiplier`). An item gets its radius from its `Radius:` line, or from
"Only affects Passives in X Ring" or "Upgrades Radius to ...". `PassiveTree.lua:369` precomputes
`nodesInRadius[index]` for every socket, and `:399` does the same for every keystone (used by
From Nothing and Entwined Realities).

| Source | What it does | PoB calculates | PoB enforces the allocation rule | Here |
|---|---|---|---|---|
| Controlled Metamorphosis (Diamond, 8 ring variants) | Passives in its ring can be allocated without being connected; −res | yes | yes: `jewelData.intuitiveLeapLike` (`PassiveSpec.lua:1536`) | screened and grown for real (below) |
| From Nothing (Diamond, one variant per keystone) | Passives in a Small radius of that keystone can be allocated without a connection | n/a | yes: `fromNothingKeystones` (`PassiveSpec.lua:1549`) | same; PoB's "Everything (QoL Test Variant)" is never used |
| Entwined Realities (Oracle notable) | Non-keystones in Medium radius of allocated keystones, no connection needed | n/a | yes: `AllocateFromNodeRadius` (`PassiveSpec.lua:1496`) | priced right by `frontier` once allocated; checked |
| Split Personality (Ruby) | Allocate from another class's start | n/a | yes, socketed only: `alternateClassStart` | not priced in the feed; checked |
| Pathfinder's "Path of the Warrior/Sorceress" | Same text, on ascendancy nodes | parsed | **no**: PassiveSpec reads it only from jewels | gap: PoB prunes such trees |
| Voices (Sapphire) | Allocates 2–4 Sinister jewel sockets | yes | yes: free sockets as path roots | not proposed (its sockets aren't filled) |
| Megalomaniac (Diamond, 874 notables × 3) | Allocates 3 notables | yes, as granted passives (`CalcSetup.lua:1761`) | n/a (not in the tree) | best three notables by what-if |
| Time-Lost rares (Ruby/Emerald/Sapphire) and Against the Darkness (Time-Lost Diamond, 23 variants × 2) | Small / Notable Passive Skills in Radius also grant ... (180 rare mods: 86 small, 94 notable) | yes (`ModParser.lua:7170`, `CalcSetup.lua:219`) | n/a | rares built affix by affix, scored in their socket; best variants by what-if |
| Time-Lost "of Potency" / "of Supremacy" | (15–25)% increased effect of Small / Notable passives in radius | yes | n/a | in the Time-Lost pools |
| Heroic Tragedy, Undying Hate (Timeless, Very Large) | Conquer passives in radius by seed and conqueror | **partly**: keystones and abyss small nodes only; no seed tables (`DataLegionLookUpTableHelper` isn't loaded), so notables keep their stats | n/a | never proposed (`miscalculated`); not in the item options anyway |
| Baryanic Leylines (Disciple of Varashta) | Non-unique Time-Lost jewels have 40% increased radius | **no** (unsupported line) | n/a | custom model (below and §6) |
| The Adorned; a rare mod "N% increased effect per allocated passive between it and class start" | Socket effect | yes | n/a | as before |

PoB also carries PoE1 radius handlers that no PoE2 unique uses: attribute transforms, "Notable
Passive Skills in Radius grant nothing", per-attribute-in-radius and threshold jewels. They are
inert unless 1.0 brings such items. When jewels overlap, PoB applies only the first Time-Lost or
Timeless jewel to a node (`CalcSetup.lua:235`). That undercounts, so it errs safe.

**How PoB paths (`PassiveSpec.lua:1475` BuildAllDependsAndPaths).** A node in a no-connection radius
gets `intuitiveLeapLikesAffecting`, and `AllocNode` then allocates it alone, without its path. Such
nodes are not path roots unless they are also connected, so paths don't grow out of them. Orphans are
pruned, except those a jewel holds. Removing the socket (or the keystone) removes what it held, and
loading a code prunes any passive nothing reaches. PoB's `node.path` for a freed node is still the
long connected path, so the bridge's `frontier` and `nodeDeltas` used to price such nodes at their
full path. Now they cost one point.

**What changed here:**
- Bridge: `frontier` and `nodeDeltas` take a jewel-freed node alone (distance 1). `jewelTraits` reads
  what a jewel does from PoB's parse (radius, no-connection rules, granted passives, conquest, seed
  data), so the search classifies jewels without a name list. `radiusJewels` lists each socketed
  radius jewel with its radius, the allocated passives in it, and the ones held through it.
- **Tree validity check** (bridge `treeCheck`). Every allocated passive must be reachable through
  allocated passives from the class start, the ascendancy start, a class start a jewel adds, or an
  item-granted node. Otherwise it must be a node a socketed jewel frees, a rule re-derived from the
  jewels rather than read from PassiveSpec's flags. Freed nodes don't carry a path on. Finalize
  checks the reloaded code; a break makes the result infeasible, with the passives named. Points are
  reported, not failed: three of the user's five reference builds hold one passive more than level
  and quests give in PoB (2b75a: 117 at level 93), with no PoB warning.
- Search (`builder/search/jewels.py`, `radius.py`):
  - Time-Lost rares get `Radius: Small` in their text (PoB applies "in Radius" lines only with a
    radius) and are built like the other rare jewels, with the plain two-and-two shape and no 0.5
    craft.
  - Uniques with a radius or a granted passive get their best variants: each selection in turn,
    the others held, all different, every usable variant scored, then the first one's best 24 for
    the later selections. The scoring uses a compact text with only the chosen lines (Megalomaniac:
    16 s down to 3 s per full round), rescored once per full round, per socket when the jewel has a
    radius.
  - Jewels that free nodes are screened in full rounds, 12 socket and variant pairs at a time and
    every pair before any again. Candidate sockets are allocated sockets the tree holds nothing
    through, plus the nearest free socket with its path. The screen sockets the jewel for real and
    scores each freed node alone at one point. The best two are tried: the weakest branches make
    room, the tree regrows, and the change is kept only if the build ends better.
  - Replacing a jewel the tree holds nodes through is reverted by a reload, since PoB prunes those
    nodes and re-equipping doesn't bring them back.
  - A From Nothing or Controlled Metamorphosis version costs its trade price from the Price unique
    versions job, and a version nobody lists isn't offered (`unlock_versions`); one the job hasn't
    priced costs the feed's price for any version, with low confidence. Megalomaniac's and Against
    the Darkness's chosen versions always cost the feed's price, with low confidence: they have too
    many versions for a table (the user's call, 2026-10-24). The shopping list names the version to
    buy, and its Trade button prices that exact version (Phase 5 findings, "Unique versions").
- Result tree: each socketed radius jewel's radius (a ring for Controlled Metamorphosis, around the
  keystone for From Nothing) is drawn in gold. The passives in it get gold rings and the ones held
  through it dashed rings, with a legend line and tooltip lines.
- First measurements, Ice Shot Abyssal Lich at 50 divines after a 7 s tree: a full jewel round took
  Megalomaniac (Volcanic Skin, All Natural, Spiral into Mania) and Against the Darkness (chaos and
  lightning resistance, which the floors wanted). From Nothing around Hollow Palm Technique, in the
  nearest free socket, raised the score from −18.4 to −14.4 with a valid tree. A 3-minute Ice Shot
  Deadeye run at 50 divines ended feasible at 1.34M boss DPS for 23.17 divines. It took Megalomaniac
  with Dimensional Weakspot, Throatseeker and Direct Approach, and its tree check passed.
- Gates on the committed code: gate 5 is 30/30 over seeds 1–3 (`benchmarks/results/gate5-20261024-221726.json`,
  `-222318`, `-222635`). Gates 2 and 3 pass on all five references (`gates-20261024-221457.json`).
  Gate 1 on the release (`gates-20261024-221511.json`) differs only where it already did before this
  work: 2b75e by 0.6% (the GlobalCache wipe, above) and lightning_arrow_deadeye's 11 lines
  (`gates-20261024-155405.json`). The 40-second gate 5 searches still leave most sockets empty, as
  they did before.
- **Prices of chosen versions are optimistic.** poe.ninja has one price per unique, so a Megalomaniac
  with three chosen notables counts as the cheapest copy (0.1 divine). The shopping list now prices
  the exact version from the trade site when its Trade button is clicked (Phase 5 findings, "Unique
  versions"). The first prices are far above the feed's. The search budgets From Nothing and
  Controlled Metamorphosis versions at the job's trade prices, but Megalomaniac and Against the
  Darkness at the feed's price.
- **Baryanic Leylines, a custom model** (the user, 2026-10-25: "i definitely want that included").
  - The bridge wraps `calcs.initEnv`. While a passive with "Non-Unique Time-Lost Jewels have N%
    increased radius" is allocated, in the build or in a what-if, each socketed non-unique Time-Lost
    jewel's socket gets the node set of that jewel's radius made N% longer, for that one
    calculation.
  - The set uses PassiveTree.lua's own distance rule; at 0% it equals PoB's set for all 12 radii.
    PoB then applies the jewel's "in Radius" lines to the extra passives, stacked with everything
    else. Small goes from 43 to 78 passives in reach on 2b75b's first socket.
  - Unique Time-Lost jewels (Against the Darkness) keep their radius.
  - The wrapper is reinstalled before every bridge call and recalculation, since PoB defines
    `calcs.initEnv` again whenever it loads its calculation modules.
  - Ledger entry `baryanic-leylines` (confidence: theory, because "increased radius" is taken to
    lengthen the radius, not grow its area). A request that forbids it switches the model off.
    Results list it as an asterisked assumption.
  - The result tree draws the larger radius dashed; the passives only it reaches say so in their
    tooltips.
  - The search: Leylines is worth nothing without a Time-Lost jewel, and a Time-Lost jewel is scored
    without Leylines. So every other full jewel round of a Disciple of Varashta tries the pair: the
    ascendancy round with Leylines required, a Time-Lost rare built per socket with the larger radius
    in effect (the nearest free socket when none is allocated), then regrow. The pair is kept only
    when an enlarged jewel is socketed and the build ends better. Once both are in, ordinary
    what-ifs value Leylines.
  - On a Spark Disciple of Varashta at 50 divines, the best Time-Lost rare with Leylines (crit
    notables, spell and elemental damage on small passives) added +0.03 to the score where Grand
    Spectrum added +1.44, so the search rightly declined the pair. Without Leylines no Time-Lost rare
    paid at all. A test with a strong Time-Lost jewel checks that the pair is found and that Leylines
    then pulls its weight.
  - Gates with the model: gate 5 30/30 over seeds 1–3 (`gate5-20261024-232304.json`, `-232856`,
    `-233215`); gates 2 and 3 pass on all five references (`gates-20261024-232110.json`).
- **Not done:** timeless jewels (need PoB's seed tables; a specific seed isn't the feed's price
  either), Voices' Sinister sockets, Split Personality (not priced), Pathfinder's alternate starts
  (PoB doesn't path them), corrupted implicits on jewels. Recheck all of it at 1.0.

### Phase 5 findings: shopping list, trade links, rare price calibration (2026-10-24)

- **The trade API answers anonymous searches and fetches** (lower limits than logged in). Limits seen:
  search 5/10 s, 15/60 s, 30/300 s, 600/6 h (lockouts 60 s, 300 s, 1,800 s, 1 h); fetch 12/4 s,
  16/12 s, 50/300 s, 1,000/6 h. The trade *pages* sit behind a Cloudflare check (the built-in
  browser pane loops on it; the user's Chrome passes) and show a search only to a signed-in Path of
  Exile account; the API needs neither. The page says so beside the Trade buttons.
- **Count windows by arrival, not by send time.** Three searches sent just as a 60 s window rolled
  over landed inside it on the server (network jitter) and earned a 10-minute lockout. The limiter
  now pads every window (1 s, or 5% of the period) and still keeps one request spare for the user.
- **Background jobs spread their requests evenly** (`RateLimiter.even_delay`, `even=True` from the
  calibration and version pricing jobs). The first version pricing run went in bursts the limiter
  allowed: 14 searches in 34 s, then two more as the first aged out of the 60 s window. That earned
  another 10-minute lockout, whether from jitter or another search from this IP. A job's total time is
  set by the 5-minute window anyway (29 searches), so jobs now space their searches about 11 s apart
  (fetches about 6 s), which takes no longer. Trade clicks keep the plain limiter.
- **Unexplained 10-minute pauses.** Even spread out, the version pricing job was paused twice for
  exactly 600 s on fetches, each after 11 to 14 fetches about 11 s apart (and 10 to 14 searches).
  That's well inside every announced window (fetch 12/4 s, 16/12 s, 50/300 s), and the site's own
  hit counts never exceeded ours, so no other client on this IP was counted either. The pause matches
  no announced penalty (10, 300, 300 or 1,800 s), so it may be a rule the headers don't list, such as
  an edge limit. The limiter now keeps each imposed pause with its rate-limit headers in
  `data/trade/limits.json` (`events`). Read them after the next pause before changing the pacing.
  With the pauses, the 41-version job took 32 minutes instead of 7.
- **A trade query id is the query itself**, gzipped and base64url-encoded (`H4sI…`), so a link can be
  checked offline by decoding it.
- **The market is convex in top tiers** (Forbidden Rites, 24 packages, 20 priced): one or two
  tier-1 affixes sell at the 1-Exalted floor (0.0014 divine) on helmets, gloves, body armours,
  amulets, rings and off-hands; belts, jewels and weapons a little more (0.1 to 0.4); a 4×T1
  resistance and accuracy helmet 19 divines (4 listed); a 5×T1 ring had two listings, at 4,000 and
  11,504. The uncalibrated ×4 per tier-1 affix from 0.02 divines was 10 to 50 times too dear for
  ordinary rares and far too cheap for stacked tier 1s. Fitted: tier 1 ×2.7, tier 2 ×1.7, tier 3
  ×1.1, ×16 for each tier-1 affix beyond the second, slot bases 0.0006 (helmet) to 0.17 (weapon),
  typical error ×3.3. Helmets, boots and rings have three samples each and count as calibrated;
  the other slots stay labelled "estimate (thin data)". Samples with few listings weigh less.
- **The optimizer builds rares nobody sells.** Four of the ten rares in the 2026-10-23 Infernalist
  result had no listings at all (6×T1 gloves, a 3×T1 amulet, two 4×T1 jewels): the endgame gear
  tier allows every affix at tier 1 with 70% rolls. The stack term now prices those out (the gloves
  near 19,500 divines, the jewels near 220).
- **Rares weigh tier 1 against tier 2** (`builder/search/rares.py`). Each pick offers a tier-1 affix
  and its tier 2, and the budget weight decides between them under the calibrated prices. A rare
  takes at most four tier-1 affixes (counting groups with lower tiers) below mirror tier, then only
  tier 2s (`BUY_RULES`). Four came from the user's knowledge of the market (rares with four tier-1
  rolls sell well below mirror prices). The calibration's "nobody sells four" was an artifact:
  instant-buyout-only searches for one exact stat combination each undercount supply. A live
  listing check during the search was rejected, since it would query the trade site without a
  click. On the same Deadeye request (4 minutes each, single runs, so noisy):
  - uncapped, tier 1 only: 796k Full DPS (8.9 of 20 divines on a 4×T1 helmet; rares of two or
    three affixes);
  - two tier-1s, tier 2 only as the fallback: 1.24M;
  - four tier-1s, tier 2 only as the fallback: 552k (back to dear stacks);
  - four tier-1s, tier 1 or 2 by price, crafted jewels: **1.20M** for 19.67 divines
    (`data/results/20261024-152053-run1.json`), but its three crafted jewels were priced at 2.2
    divines each; at their crafting cost (next bullets) the same request reaches 635k.

  Offering tier 2 at every pick is what matters: under calibrated prices, 2–3 tier-1s plus tier 2s
  cost cents and fill six affixes.
- **0.5 jewel crafting** (the user, 2026-10-24; `JEWEL_CRAFTS` in `builder/search/rares.py`):
  craft "+1 Prefix Modifier allowed" (a suffix), add a third prefix, then replace the +1 with
  "(40–60)% increased Effect of Prefixes" (also a suffix), or the same on the suffix side. The
  finished jewel has three boosted mods of one kind, one of the other kind and the effect line. The
  jewel builder tries that shape both ways beside the usual two prefixes and two suffixes. PoB
  ignores the effect line, so the boosted values go into the item text, as the game shows them. The
  shopping list marks the boosted and crafted lines, gives the crafting steps, and its trade search
  looks for the unboosted mods. The Deadeye run took 5-line crafted jewels in two of three sockets.
  **Likely to change in 1.0: recheck at the refresh.** The price model's stack term counts only
  tier 1s of groups with lower tiers, so single-tier jewel mods carry no stacking premium.
- **Jewels are priced at what crafting them costs** (`jewel_craft` in `builder/data/rare_prices.py`),
  after the user saw 5-line crafted jewels listed at 2.2 divines that sell for far more. The
  estimate is the jewel bought to start from (its two hardest-to-roll mods, from the market model)
  plus materials at poe.ninja prices:
  - Chaos Orbs for each missing mod at 1/odds. The odds come from spawn weights: an Emerald's 74
    mods all weigh 1, matching the guides' "1 in 73".
  - For the 5-line craft (steps from community 0.5 guides): Exalted Orb plus Potent Liquid Contempt
    twice (a 50/50) with a chaos re-roll for the mod a loss removes, the Sinistral or Dextral
    Erasure omen plus a Chaos Orb to remove the +1 line, chaos for the other side, then Potent
    Liquid Ferocity twice (a 50/50) plus a re-roll.

  It's shown as the expected cost with a lucky-to-unlucky range (0.4× to 2.3× the random part).
  The Divine Orbs to reach the modeled roll are listed apart (412 for five lines at 70%), since
  every rare's price is for any roll within its tiers. While jewel market data is thin (under
  three samples) the budget uses the crafting estimate, otherwise the cheaper of market and
  crafting. On 2026-10-24 a 5-line crafted jewel came to about 61 divines (37 to 114), a 4-mod
  about 15, a 2-mod about 0.1 (its market price); one guide puts a from-scratch 5-line near 150
  with luck-dependent divines and a desecration step. Trade now also fetches the ten cheapest
  listings and shows what they ask: the base to craft from had 6,168 listed from 0.003 divines,
  the finished 5-line jewel one listing at 2,000. With jewels at crafting cost the 20-divine
  Deadeye took no rare jewels: 635k Full DPS for 14.87 divines
  (`data/results/20261024-182447-run1.json`). Saved results show their shopping list at today's
  prices.
- **Mods can forbid each other through tags** (the user's 2026-10-24 Antler Focus, which no search
  found). A caster weapon's spell-damage prefix adds tags such as "no_cold_spell_mods" and
  "no_lightning_spell_mods", and the other elements' prefixes have spawn weight 0 for them, so a
  focus, wand or staff takes one element. 160 Item mods add such tags. The rare builder ignored
  them and put fire, cold and lightning damage on one focus. `AffixPools.choices` now never offers
  an affix whose spawn weights put a 0 on a tag an affix already chosen adds. The shopping list
  flags such combinations in saved results as impossible. When even the loosest Trade search finds
  nothing, the page now calls the item likely craft-only and its price only the model's estimate;
  pricing non-jewel rares as crafts is not modeled.
- **Strict searches rarely match.** A rare's exact base with every modeled roll usually finds
  nothing, so links loosen to any base at each tier's floor (the Deadeye ring below: 0 → 753).
  96% of item affix stat lines map to explicit trade stats; the rest (essence-only, a few shield
  and jewel lines) are listed as "check by eye".
- **A real result** (Ice Shot Deadeye, 20 divines, endgame, 4 minutes: `data/results/20261024-144446-run1.json`):
  feasible, 796k Full DPS, 15.84 divines. The shopping list has nine rares, two uniques, a unique
  jewel and seven runes, and sums to the spend. The checklist has 14 lines. Trade links checked:
  Original Sin (831 listed) and the 3×T1 added-damage ring (753 listed, loosened to tier floors).
  Both decode to the intended query, and both were checked by hand on the trade site in the user's
  Chrome (signed in): the item, league, buyout status and stat filters match, with 839 and 758
  listings later that day.
- The built-in browser pane blocks the page's pop-up tab, so a Trade button there only fills in
  the row's "open" link; in a normal browser it opens the search directly.
- **Unique versions** (2026-10-24, `builder/data/unique_versions.py`, `version_entry`/`unique_ladder`
  in shopping.py). The search chooses variants of tree-changing jewels, but poe.ninja's price is the
  cheapest copy of any version. What the trade site lists:
  - Megalomaniac's "Allocates <notable>" lines are **enchantments** on trade
    (`enchant.stat_2954116742|<node id>`), not explicits, though PoB keeps them among the implicits.
    From Nothing's keystone is `explicit.stat_2422708892|<keystone node id>`. Controlled
    Metamorphosis's ring is `explicit.stat_3642528642|<1–8>`. Against the Darkness's lines are
    ordinary explicit stats. An option stat's option is part of the filter id.
  - A variant's lines match trade stats by text: values become #, and signs, case, line breaks and
    the site's `[tag|text]` markup are ignored. The match keeps the line's own kind: {enchant},
    implicit, or explicit. Every usable variant of Megalomaniac (874), From Nothing (33), Controlled
    Metamorphosis (8) and Against the Darkness (23) matches. So does every other jewel unique's,
    except one Heart of the Well line, 27 newer skills on Prism of Belief and the timeless jewels'
    seed lines. A line with no trade stat is listed as "check by eye", and the search label says how
    many lines it covers.
  - The search for a version filters on every line the chosen variants add, at any roll. A version
    of several lines also gets a looser search, all but one of them. It's shown with its asking
    prices but never used as the version's price.
  - A positive control (a listed Megalomaniac's three notables) found exactly that copy, so the filter
    form works.
  - First prices, 2026-10-24, Forbidden Rites. The feed has any Megalomaniac or From Nothing at
    0.097 divine. The 3-minute Ice Shot Deadeye run at 50 divines
    (`data/results/20261024-230617-run1.json`) took Megalomaniac with All Natural, Dimensional
    Weakspot and Throatseeker. No copy of that version is listed; two copies have two of the three,
    asking 100 and 148 divines. From Nothing around Hollow Palm Technique: 86 listed, one at 1
    divine, then 29 to 30 (priced at 29). So the search's budget check for these versions is off by
    a factor of 300 to over 1,000.
  - A specific Megalomaniac is rarely for sale: three of 874 notables make about 111 million
    versions. A trade table refreshed by a job could price every From Nothing keystone and
    Controlled Metamorphosis ring (41 versions, about 8 minutes at the site's pace), and Against the
    Darkness's 253 pairs in most of an hour, but not Megalomaniac's combinations.
  - **The first full job** (2026-10-24/25, all 41 versions listed): Controlled Metamorphosis rings
    cost 3 to 17 divines (feed: 4 for any). From Nothing keystones run from 0.044 (Avatar of Fire)
    through 0.2 to 1 for most, to 25 (Chaos Inoculation), 28 (Blackflame Covenant), 29 (Hollow Palm
    Technique), 90 (Eldritch Battery) and 395 (Resonance), against the feed's 0.097 for any. Conduit
    came out at 5,727 divines: of 141 listed, one asks 1 divine and the next nine 1 Mirror each, so
    the median of the five cheapest is a Mirror. That's honest by the rule (one cheap copy may be
    gone or bait), and the search won't take it. Its shopping-list line shows both numbers.
  - **The user's decision (2026-10-24):** a user-started job prices every From Nothing keystone and
    Controlled Metamorphosis ring; the search budgets each at its trade price and skips unlisted
    ones. Megalomaniac keeps being chosen at the feed's price, flagged low-confidence; the shopping
    list prices that exact version on a Trade click and warns when the list goes over budget.
    Against the Darkness stays like Megalomaniac.

### Usage requirements and class-variant passives (2026-10-24)

- **Gems that can't be used at will were scored as if they could** (the user, 2026-10-24: Zerphi's
  Infamy on a CI build). PoB treats Zerphi's Infamy's "requires 50 Glory" as text and adds its 50%
  more damage at full attack speed, though a build with 1 Life never builds Glory. Hit and Run
  ("can only be used after you have moved a certain distance") was in every gate 4 Explosive Spear
  build the same way. PoB's own markers find 34 such gems, plus four flask-charge consumers (§5.4,
  `builder/search/usage.py`): Glory (Zerphi's Infamy, the banners, the Glory skills), Combo (Combo
  Finisher, Culmination, Mantra of Destruction, Tempest Bell), charges (Charged Staff, Spell Totem,
  Ancestral Warrior Totem, Wind Serpent's Fury) and conditions (Hit and Run, Dauntless, Echoing Cry,
  Ancestral Aid, Catharsis, ...). On the same code otherwise, gate 4 on 2b75c went from 3.60M with
  both supports (on 1 Life, spending none) to 2.11M without them (`gate4-20261024-201650.json`,
  `-200527`); both runs ended short of resistances, trapped by Veil of the Night ("You have no
  Elemental Resistances"; fixed in 9364667, below).
- **Not done:** Life sacrificed on use (Extraction, Guatelitzi's Ablation) isn't checked against
  recovery; "if possible" consumption bonuses (Ferocity, Abiding Hex) and infusion-consuming stat
  sets rely on how PoB conditions them; a requested main skill with a usage condition is still
  calculated at will (only unrequested ones leave the screen).
- **Class-variant passives.** 59 start-area nodes are another passive for some classes (PoB's
  PassiveSpec takes the node's option for the class, else for the ascendancy): node 30695 is Eagle
  Eye for a Huntress and Vile Wounds otherwise. Required and banned passives, and the condition
  sources' node lines, now use the names and stats the skeleton's class sees (`Context.node_as`,
  `Tree.forbidden`); before, a Huntress requiring Eagle Eye got node 19104, her Reflex Action.
- **Radius jewels** (allocating in a radius without a path, transforming nodes, adding effects to
  them, the paths they need): see "Radius jewels and other tree-changing items" above.

### Gate 4's Ritualist swing: stat sets and condition sources (2026-10-24)

- **The swing wasn't the ignite condition.** Gate 4 on 2b75c gave ×0.23 or ×0.05 with the same
  tree and gear. The two codes differ only in Explosive Spear's stat set (3, "Frenzy-Charged", against
  the default 1, "Spear") and `conditionEnemyIgnited`. With ignite forced off, stat set 3 still
  scores the full ×0.23 (858k): the ignite is a side effect of that stat set (its explosion converts
  to fire and has 100% ignite chance), not the cause. The stat set was chosen only at setup and when
  an assumption changed, and every support swap quietly reset it to set 1 (the bridge rebuilt gem
  instances; fixed in `c02c380`), so a run kept whichever it last landed on. On the ×0.05 build,
  set 2 ("Explosion") scores 579k and set 1 166k.
- **Frenzy-Charged needs a Frenzy Charge, and the ×0.23 build had none.** The explosion consumes one
  per throw; PoB calculates it with or without charges. Stat sets that consume a charge are now
  chosen only while the resolver has evidence for that charge (`STAT_SET_NEEDS`; "Vs Frozen" never).
  The stat set is chosen again every pass, each option resolved for itself (§5.4).
- **The resolver's charge rule was too loose.** Prize of the Hunt ("if you would gain Frenzy Charges,
  you instead gain up to your maximum") and Resonance ("Gain Power Charges instead of Frenzy
  Charges") counted as Frenzy Charge generators. Neither generates charges, so neither counts now.
  For an attack that leaves one source in the game data: Combat Frenzy (persistent, 30 Spirit).
- **A condition-source block** (§5.4, `builder/search/sources.py`) values each condition that is
  off with a what-if and tries the cheapest source of each kind for real. On 2b75c it adds Combat
  Frenzy (Frenzy Charges, which allow the Frenzy-Charged stat set) and Lingering Illusion (Power
  Charges), and Savage Fury (Onslaught) in some runs: gate 4 lands at ×0.55, ×0.60 and ×0.34 (2.02M,
  2.19M, 1.23M) on three consecutive runs of the committed code, every floor met, all on the
  Frenzy-Charged stat set with Combat Frenzy as its evidence. The ×0.34 run has no Power Charge source
  and so no Charge Regulation, the persistent skill that turns charges into buffs; the other two
  have both. That pair is the remaining spread: a Power Charge source is worth little until Charge
  Regulation is in, and Charge Regulation is worth nothing without charges. The block costs about 7%
  of a search's time.
- **Commits re-resolve.** Gear, jewel and prune-and-regrow commits now re-resolve conditions before
  deciding, persistent removals too, and a restored snapshot re-reads its conditions from the config
  (`Conditions.sync`), so a condition can't outlive its source unnoticed.
- **Charge rates aren't modeled.** Once a generator exists, the resolver counts the charges as
  always there, so the Frenzy-Charged explosion counts on every throw, although Combat Frenzy grants
  one "once every few seconds" (and only on Freeze, Electrocute or Pin). The reference build makes the
  same assumption in PoB. A rate model (charges gained per second against consumed per second, like
  the trigger-rate assumptions) would cap it.
- **Gate 5** stays 30/30 over seeds 1–3 on the committed code (`benchmarks/results/gate5-20261024-190113.json`,
  `-190710`, `-191034`).
- **A crafted-jewel price crash** (from `8af8bd6`, fixed in `580faea`): the jewel crafting cost took a
  mean over the jewel's mods of the boosted kind, which a part-built jewel in the search can lack, so
  every search task of an endgame request failed.
- **Not done:** "Cold-Infused" and "Fire-Infused" stat sets need an infusion and "Empowered" ones an
  empowering source; they're still chosen by score alone. Ascendancy passives aren't proposed as
  condition sources (the ascendancy round scores allocations by what-if only).

### Phase 3 follow-up findings: dual wielding, weapon swap, flasks and charms, seeds (2026-10-24)

- **Off hands follow the game's rules, not PoB's** (`builder/data/game_rules.yaml`, read by
  `builder/data/rules.py`; corrected 2026-10-24 after the user spotted "Spear + off-hand weapon").
  PoB's slot check lets almost any one-hander go beside another. The game's rules for 0.5.5:
  martial weapons dual wield only with the same item class, so the only real dual wield is One Hand
  Mace + One Hand Mace; spears and wands never go in the off hand; a sceptre goes beside a mace,
  spear or wand, but two sceptres can't be held together. The off hand is a concrete item class in
  the skeleton ("Spear + Sceptre"); "any" gives a skeleton per legal off hand. The same table says
  which weapon classes are in the game (claws, daggers, flails, axes and swords have bases in PoB's
  data but don't drop; swords come with the Duelist in 1.0), so they're never a skeleton's weapon
  or a normal/rare item, and which bases only uniques use (the Golden "demigod" bases: rares had
  landed on Golden Visage and Golden Mantle). Sources and confidence per rule are in the table.
  Spear + Sceptre is contested (the wiki's spear page allows it, its dual-wield page doesn't); PoB
  and the user's Ritualist reference allow it, so it stays until an in-game test says otherwise.
  Gate 4 maps a reference's Sceptre or one-handed off hand to "weapon".
- **Weapon swap is PoB's weapon-set model.** A skill group is on set 1, set 2 or both; PoB
  calculates a set-2-only group in a second environment with set 2's weapons and carries its buffs
  and debuffs to the main skill (what-ifs on the swap slots match commits; codes reload exactly).
  A skeleton gets a weapon set 2 when a required skill can't use set 1's weapons (Ice Shot beside an
  Explosive Spear: swap Bow + Quiver, its group on set 2 only) or when swap is a must (a copy of set
  1's weapon types). A weapon-set block tries each other active group on set 2 alone and keeps what
  scores better; under a must, the cheapest one goes there if none pays. Persistent skills never go
  on set 2: their Spirit and buffs would come from the set not in use (the disabled-weapon-set
  grant, removed in 0.5.5). The check wants a non-item group on set 2 and gear in the swap slots.
- **Weapon-set passive points aren't worth modeling yet.** In PoB's accounting, allocated passives
  minus min(set-1 points, set-2 points) must fit the normal budget and each set's points are capped
  at the quest points, so each set sees as many passives as it would without them. They only let set
  2's passives differ from set 1's, which pays only through set-2 skills' buffs; a build that never
  swaps gains nothing.
- **Flasks and charms, in a boss fight** (`builder/search/flasks.py`). Nothing dies, so charges come
  only from generation (passives, gear, a flask's own "gains charges per second"). An effect counts
  only while generation keeps it up 90% of the fight; otherwise its slot stays switched off in the
  code and the result says why. Life and Mana flask recovery counts toward the sustain floor at the
  rate generated charges pay for (one use per duration at most). Charms triggered by killing a Rare
  or Unique never count; charms beyond the belt's charm limit are dropped. So most builds carry none:
  without charge generation they're worth nothing, and the Ritualist reference's two unique flasks
  and three charms count nothing here (no generation, uptime 0).
- **Seed codes** (`seed_task`, `Search.setup_seed`): the code's ascendancy, main skill (the
  request's, if the code has it) and weapons make one more skeleton, first in line. Its search loads
  the code, takes out what the request doesn't allow (banned gems, uniques, item classes and
  passives; buttons over the cap; weapons the skeleton doesn't hold, swap gear included when no skill
  uses set 2; the dearest priced items while over budget; passives over the request level's points,
  weakest branches first), adds what it requires, resolves conditions from evidence and switches
  flasks by the uptime rule. The code's own configuration isn't trusted: right after loading, the
  bridge's `resetConfig` puts back a new build's (PoB's new-set defaults, the boss preset included,
  no custom modifiers), keeping only the quest choices, so every condition on is one the resolver
  found. That start is a snapshot the search never ends below (gate 4's "never worse"). Uniques are
  priced from the table; the code's rares and magic items count as the user's own (no price). Share
  links are resolved as on the web page, and the result reports the code's own numbers under the
  request. The Ritualist reference starts at 608K under gate 4's request (2.42M before the reset:
  its code had the boss frozen, shocked and maimed at -100% elemental resistances with six Frenzy
  and three Power Charges), short of Spirit once its weapon-set-2 items go (they fed set 1 through
  the removed grant), so its line trades damage for a legal build.
- **A third ring.** Ritualist's Unfurled Finger adds Ring 3, which PoB ignores until the passive is
  allocated, and the ascendancy round valued the passive at nothing while the slot was empty. Such
  skeletons now start with a free normal ring there.
- **Gate 5** also draws dual wielding, weapon swap (must and never), a required second attack,
  Flask/Charm/Sceptre bans and seed codes now: 30/30 over seeds 1–3 (`benchmarks/results/gate5-20261024-160117.json`, `-160710`, `-161031`). Two fixes came out of it: finalize adds PoB's warnings from a plain reload of the exported code to the checks, and the bridge wipes PoB's skill cache before every load. PoB keys that cache by skill name and slot and kept it across loads, so a build loaded after another with a weapon-set-2 Ice Shot was flagged "not enough Mana" (`ledger/proposed/pob-skill-cache-survives-build-load.yaml`). The same cache explains gate 1 on the release for reference 2b75e: the PoB app saved its stats with 2b75d's cache, so a clean load is 0.6% higher there; the other four references stay exact, and gates 2–3 pass on all nine builds.
- **A skill's chosen stat set survived nothing** (fixed 2026-10-24, c02c380). PoB keeps the skill part
  and stat set it calculates on the gem instance, and the bridge's setGroup built new instances
  whenever it rewrote a group's gems, so every support swap, and every undo of one, reset the main
  skill to its first stat set. The user's Abyssal Lich Glacial Lance run showed 1M+ while searching
  (Explosion stat set, 1,021,145) and delivered 612,931 (Spear) after finalize's support polish.
  setGroup now carries each gem's part and stat set over. Search.run also keeps a snapshot of where
  it started and never ends below it: a pass the deadline cuts short can stop inside a block, and
  before any pass had finished without improving there was nothing to go back to. The run's last
  "best" event is the delivered build.
- **Spirit skills were never usable at the level offered.** The persistent block offered every
  Spirit skill at gem level 20, which needs character level 90 and up to 157 of an attribute
  (bridge `gemRequirements`, PoB's own numbers). On the user's Abyssal Lich every candidate came with
  an attribute deficit (a game limit, about −18 in score), so none was taken, although Elemental
  Conflux alone was worth +23%. Spirit skills now go in at the highest level the build's attributes
  and character level allow and are raised as attributes grow: the same request now reserves 90 of
  100 Spirit (Elemental Conflux 8, Overwhelming Presence 4). Not yet: raising attributes on purpose
  for a higher gem level, valuing Spirit on gear before a skill can use it.
- **Veil of the Night trapped gate 4** (fixed 9364667). After 13a053c every gate 4 run on the
  Ritualist ended short on all elemental resistances wearing it: "You have no Elemental
  Resistances" lifts a build at -50% to 0 in one move, after which no resistance affix anywhere is
  worth anything. game_rules.yaml now lists such stat-pinning lines (no elemental resistances,
  cannot have Energy Shield, no Spirit) and they're never proposed under a floor on that stat. The
  start floor of 13a053c also undid every deliberate trade of score for requirements at the
  deadline; raising requirement weights now releases it, finalize's polish no longer raises
  weights, and a search that raised them before keeping a snapshot no longer crashes. Gate 4 then:
  x0.31 with every floor met (`benchmarks/results/gate4-20261024-211532.json`); gate 5 seed 2 10/10.

### Phase 3 findings that shape later phases

- **Rares are built, not looked up** (`builder/search/rares.py`): PoB's "Item" modifier pool, filtered
  by the base's tags and each mod's spawn weights, one mod per group, three prefixes and three
  suffixes. Each affix is first scored alone, then the best gain is added until nothing pays. The
  gear tier sets item level, the best tier allowed and the roll: league start ilvl 68, tier ≥ 4,
  30% rolls; mid 78, tier ≥ 2, 50%; endgame 82, any tier, 70%; mirror 86, any, 100%. Rares took
  Ice Shot Deadeye from 446k to 1.28M DPS on the same 20 divines, and the user's first request
  (Gemling Glacial Lance, MoM, 4,000 Mana, 75% all resistances) from infeasible to met: 4,006 Mana,
  77% everywhere, 314k DPS.
- **Rare prices are an uncalibrated estimate**: 0.02 divine × 4 per tier-1 affix, × 1.8 per tier 2,
  × 1.25 per tier 3, × 1.05 otherwise, × 2 for the main weapon, labelled as such in the result.
  The trade-API calibration job isn't built yet.
- **Budget**: a weight λ (score per divine) makes every gear choice pay for its price once spending
  presses on the cap (doubled while above 90%, halved below 50%); the cap itself still holds at the
  source.
- **Sockets**: runes, Soul Cores and Idols per item category, priced from poe.ninja (231 of 305;
  the rest are left out), two sockets on body armours and two-handers and one elsewhere (no
  corruption). 211 augments have a per-character limit; the first gate 4 run broke one ("exceeding
  augment limit"), so limits are now enforced across all items.
- **Jewels**: rare jewels (two prefixes, two suffixes from the Jewel pool, on a Ruby, Emerald or
  Sapphire) and affordable uniques in the tree's sockets; each full round also tries taking one
  more socket nearby. Radius and Time-Lost jewels came later ("Radius jewels and other
  tree-changing items").
- **PoB doesn't add base implicits**: a normal base written without its implicit line has none, so
  every normal base before Phase 3 was missing it (e.g. Gemini Bow's extra-arrow chance).
- **Sustained damage needs sustained costs.** PoB's DPS assumes every cost is paid. A gate 4 Ice Nova
  reached "2.4M" while spending 3,263 Mana/s against 114 regeneration and 1,166 Life/s with no
  recovery. Recovery (regeneration, leech, on-hit) covering under 10% of the per-second cost is now a
  requirement-style shortfall, and the result shows the share. Flasks weren't modeled then (they
  now count at the rate their charges are sustained), so the bar is set from the user's own builds: their endgame references sustain 19% (Ritualist, 3.66M), 47% and
  71%; a 25% bar rejected the strongest of them and halved an Ice Shot build's attack speed.
- **Every skill is a candidate.** Skills a passive or unique grants become skeletons that require
  their source; the skill screen no longer filters by skill type; the main skill's stat set (e.g.
  the Fire, Cold or Lightning storm) is chosen by score. Where PoB has no trigger for a skill, an
  assumption supplies its rate, shown with an asterisk: Explosive Transmutation explodes at
  min(Remnants per second from the build's sources × additional-Remnant chance, cooldown cap), with
  source rates from the user's 0.5.4 audit (0 → 100k DPS on Acolyte with uniques); other triggered
  skills with a cooldown fire whenever it allows (low confidence). Exported codes don't carry
  assumptions, so PoB itself shows less for those skills.
- **Not done in Phase 3:** the trade-API price calibration, radius/Time-Lost jewels, corruption and
  desecration, weapon-set passive points. (Flasks and charms came in the follow-up above.)

### Phase 2 findings that shape later phases

- **PoB's `copyTableSafe` corrupted the shared passive tree.** It gives a copy its metatable
  before filling it, and PoB class objects keep parent-class proxies whose metatable `__newindex`
  points at the object, so deep-copying one wrote every field into the *original*. Each build load
  deep-copies tree nodes to switch attribute nodes, so the shared tree grew with every load
  (linearly or doubling, depending on table addresses) until loads took seconds and a worker hit
  20 GB. Intermittent, independent of the JIT, and present in the committed Phase 0 bridge too.
  The bridge now installs a corrected `copyTableSafe` (fields written with `rawset`; copies are
  identical) at runtime, no PoB file edited; gates 1–3 still pass exactly, including fidelity
  against the PoB app's release on all five reference builds. A watchdog in the worker pool also
  replaces any worker over 4 GB or silent for 3 minutes and reports its task as failed, so one
  runaway can't take a run down. Worth reporting upstream.
- **Gem what-ifs must recompute gem requirements.** PoB's GUI path keeps the replaced gem's
  attribute requirements (it accelerates requirement checks). The bridge's `gemDeltas` sets them
  like `ProcessSocketGroup` does; before that, persistent skills looked free and were reverted on
  commit. Every block now verifies each commit and reverts it if the score fell.
- **PoB's Full DPS counts on-death damage as sustained** (the §5.3 risk, seen at once): Fiery
  Death ("ignited enemies explode on death") was 920k of a Spark build's 1.12M Full DPS, against
  54k from Spark, and the Full DPS polish chose it on three builds. The boss objective now
  subtracts Full DPS entries from gems whose description needs enemies to die, and the result
  names what was left out (`ledger/proposed/pob-full-dps-on-death-damage.yaml`). Expect more of
  these; the result's per-skill breakdown is where they show up.
- **Explosive Transmutation isn't calculated by PoB.** Its "Transmutation Explosion" has no
  trigger rate (remnant pickups aren't modeled), so PoB gives 0 DPS on every skeleton and the
  search has nothing to climb. Results now say so (infeasible: damage not modeled) instead of
  returning a 0-DPS build. The Explosive Transmutation acceptance spec needs a ledger entry or a
  remnant pickup-rate model in Phase 4.
- **Skill costs are a game limit too.** A CI build (1 Life) happily took supports with Life
  costs; PoB only warns ("not enough Life to use ..."). The bridge reports PoB's cost-warning
  lists as counts and the score treats each as a hard deficit.
- **Feasibility comes first.** The score is log DPS minus weighted deficits plus a fixed cost for
  being short at all (3 for request floors, 8 for game limits: attributes, Spirit). Fixed weights
  weren't enough: in the user's first test (Gemling, Glacial Lance, MoM, pure Armour, 75% all
  resistances incl. chaos, 4,000 Mana) the search stopped at 1,758–2,165 Mana, because closing a
  big gap takes several moves that each lose a lot of DPS. Now a requirement still short after a
  pass, and no closer than before, gets its weight ×4 (up to ×64); on the second raise the tree is
  cleared and regrown; results are ranked by shortfall first, then DPS. That run then reached 3,560
  Mana with everything else met (with a Focus; 1H weapons now get Shield and Focus skeletons). Experiments put the ceiling there: ~2,900–3,100 Mana with the
  other requirements held (4,777 with Mana alone), so the request needs rare gear (Phase 3). The
  cost of a hard floor that can't be met is damage: the closest build had 8.5k DPS. The relaxation
  hint says so.
- **Where the time goes** (one worker, ~250 what-ifs/s): full support sweeps (5 slots × ~250
  candidates), full gear sweeps (~350 items) and ascendancy enumeration are the expensive blocks,
  so they run every third pass or after a kick that touched them; passes in between rescore
  shortlists. Tree growth is lazy greedy (top few and changed paths rechecked, full recheck every
  12 allocations). A level-95 tree fills in ~10 s.
- **Ascendancy enumeration** scores every maximal connected allocation exactly (with
  multiple-choice options) when there are at most 1,500; Smith of Kitava has ~52k connected
  allocations, so large ascendancies are first narrowed to their strongest notables (each scored
  alone).
- **Conditions:** evidence rules are data (`builder/search/conditions.py`); lines limited to a
  skill kind ("on Melee Hit", "Spells", "Minions") only count when the main skill is that kind.
  Stun, freeze, electrocute, daze and pin are never assumed on a boss. Supports that would be the
  first source of a condition get a real commit-and-resolve trial in the support rounds.
- **No main skill given:** every allowed skill is screened (starting weapon, greedy supports, no
  tree) within a quarter of the run, in shuffled order, then the top four go to probes. The
  Little Minions request (no main skill, minion bans) shortlisted Detonate Dead, Flame Breath,
  Oil Barrage and Hammer of the Gods; it doesn't require a minion skill, so none was chosen.
- **Campaign reward choices** (e.g. +5% Cold Resistance vs +5 Intelligence) are free stats and
  are chosen by score.
- **Not modeled yet:** meta gems (Cast on X) and supports on persistent skills; weapon-set passive
  points. (Dual wielding, weapon swap and seed codes followed in the Phase 3 follow-up.) Unique
  prices: a gear-tier cap per unique (league start 1,
  mid 20, endgame 300 divine) on top of the divine cap; unpriced uniques and lineage supports are
  left out rather than treated as free.

### Phase 1 findings that shape later phases

- **The game enforces limits PoB only warns about:** negative unreserved Spirit, more than 9
  non-item gem groups, unmet attribute requirements. They're always-on checks in the compiler,
  and the Phase 2 generators must treat them as hard limits (one of the user's own builds
  breaks two of them).
- **Button counting is a heuristic** from skill types: persistent, meta, triggered (by a meta gem
  in the same group or inbuilt) and item-granted skills don't count, except Invocations, which
  are pressed (2026-10-24; `constraints.presses`, shared by skeletons, setup and the final check).
  Results label it approximate; the user can correct it per build if it misjudges a skill.
- **Prices:** poe.ninja now covers runes, Soul Cores and Idols, so the poe2scout fallback was
  dropped (revisit only if poe.ninja has outages). 427 of PoB's 441 uniques have a price; the
  rest need Phase 3's estimate (never 0). Single-listing troll prices exist (38M divine), so
  every price carries a listing-count confidence.
- **PoB loads uniques a slice per frame;** the bootstrap now finishes that load, so boot is
  ~1.6–2 s.
- **Ascendancy notables resolve as passives** (e.g. "Advanced Thaumaturgy"), so requests can
  require them alongside keystones.

### Phase 0 findings that shape later phases

- **Attribute nodes are a decision, not travel.** Unallocated attribute nodes have no stats until
  Str/Dex/Int is chosen, so PoB's own node-power numbers undercount any path through them. The
  bridge applies the same choice to what-ifs and commits (default Strength, as PoB does). The
  tree optimizer in Phase 2 should choose the attribute per node.
- **Full DPS needs opting in.** Only socket groups flagged `includeInFullDPS` count, and Full DPS
  roughly doubles what-if cost. Use main-skill DPS for broad screening, Full DPS for finalists.
- **PoB has an accelerated path for gem swaps** (`fastCalcOptions`: reuse tree/item state, skip
  EHP). This is how the GUI sorts gems by DPS. Phase 2 should use it for support-gem search;
  node what-ifs must not use its `nodeAlloc` flag.
- **Commits cost 10–45 ms; what-ifs cost 1–6 ms.** Search loops should screen with what-ifs and
  commit only the winner of each round, as `benchmarks/make_test_builds.py` already does.
- **PoB warns but still calculates** when requirements aren't met (e.g. "You do not meet the
  Intelligence requirement"). The constraint layer must check requirements itself rather than
  rely on PoB rejecting the build.
- **Real endgame builds are much heavier than test builds.** On the user's 27-group Ritualist:
  load 1 s, full recalculation 0.4 s, what-if 100 ms with Full DPS vs 4.6 ms main-skill only.
  Main-skill screening is mandatory, not optional.

### Engine accuracy and the PoB version (verified 2026-10-22)

- **The engine is exact.** Running the PoB app's own version (release v0.23.1), all five of the
  user's builds reproduce the numbers the app saved in their codes.
- **The dev snapshot differs from the release, mostly for real reasons**, found with
  `benchmarks/compare_versions.py` (stat diff plus item modifier lines read differently):
  - newly supported mechanics: Abyssal Wasting (debuff, resistance reduction; the main cause of
    +19% DPS on the Ritualist and +6% on the Oracle), Runic Ward regeneration, more Bonded rune
    lines, Iron Reflexes and Meta reservation effects;
  - 0.5.5 data: rune values changed (e.g. Bonded +20 → +40 Life, chaos res rune 11% → 13%);
  - granted and weapon-set skills are resolved differently (duplicates removed, an item-granted
    Spear Throw dropped). Numbers unaffected on that build, and consistent with 0.5.5 removing
    the disabled-weapon-set grant exploit (confirmed by the user)
    (`ledger/proposed/pob-snapshot-weapon-set-granted-skills.yaml`).
- **One probable snapshot bug:** a Blood Mage's TotalEHP rises 13× (hits to die 3.1 → 41)
  while pools, max hit, block and evade barely change
  (`ledger/proposed/pob-snapshot-ehp-hits-inflated.yaml`). Consequence: **defence floors use
  maximum hit taken and pools, not TotalEHP alone**, and an optimizer must not be allowed to
  chase EHP from this.
- **Process going forward:** the optimizer calculates with the snapshot. Every finalist is
  recomputed on the release; where DPS, max hit or pools disagree by more than ~5%, the result
  lists the responsible modifier lines (newly supported vs changed) and flags anything
  unexplained as a suspected PoB bug for the ledger.

## 10. Risks

- **Rare pricing** will always be the roughest number. It is mitigated by confidence labels,
  calibration, and the gear-tier ceiling.
- **"Global optimum"** can't be proven for a space this large. The measurable promise is gate 4:
  match or beat strong reference builds under the same constraints.
- **PoB coverage:** mechanics PoB can't calculate depend on ledger entries. Until an entry exists,
  the tool says the mechanic isn't modeled instead of guessing.
- **1.0 timing:** the refresh waits on PoB2's 1.0 release. The game's launch date alone doesn't
  make it possible.
- **PoB internals change between versions.** All contact with them is confined to
  `engine/bridge.lua`, and gates 1–3 catch breakage on every upgrade.

## 11. Repo layout

```
PLAN.md
pyproject.toml                 uv project
vendor/PathOfBuilding-PoE2/    pinned checkout, never edited (scripts/fetch_pob.py)
engine/bootstrap.lua           boots PoB headless
engine/bridge.lua              only file touching PoB internals
engine/pob-pin.json            pinned PoB commit
builder/
  pob/      LuaJIT host (ctypes), engine, worker pool, build codes
  data/     data dump loader, prices, rare price model, trade API (rate limits, cache)
  request/  schema, constraint compiler
  search/   context, objective, skeletons, gems, tree, gear, conditions, inner + outer loop,
            baselines (sockets and budget allocation arrive in Phase 3)
  ledger/   schema, predicates, injection
  report/   shopping list + trade searches, rare price calibration job, test-in-game checklist
  web/      FastAPI app + static UI
ledger/entries/  ledger/proposed/
benchmarks/    test builds, reference PoB codes, gate/throughput/optimizer/fuzz scripts, results history
scripts/
tests/
legacy/        old Rust source and docs, read-only reference (only docs tracked in git)
```
