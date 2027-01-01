"""Path of Building (PoE2) running headless inside this process, on PoB's own LuaJIT.

PoB reads its modules and data through relative paths, so creating an engine changes the
process working directory to PoB's src/ folder. Run one engine per process; the worker pool
gives each worker process its own.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from builder import ENGINE_DIR, POB_DIR
from builder.pob import slots
from builder.pob.lua import LuaError, LuaState, bootstrap_args


class PobError(RuntimeError):
    pass


GC_PAUSE_VARIABLE = "POE2_LUA_GC_PAUSE"
GC_PAUSE_DEFAULT = 200  # the user's decision, 13 Nov 2026 ("Yes, use 200"); POE2_LUA_GC_PAUSE=400 is the way back


def gc_pause() -> int:
    """The Lua collector's pause this process's engines run with: 200 unless POE2_LUA_GC_PAUSE says otherwise
    (PERF3's switch, 13 Nov 2026; 200 the default since PERF7, the user's decision the same day).

    PoB sets `collectgarbage("setpause", 400)` for its desktop program (Launch.lua 20): its memory may grow to 4x
    what is alive before a collection starts, which trades memory for a smoother window. We set the pause again after
    boot: 200 (Lua's own default) when the variable is unset or empty, else POE2_LUA_GC_PAUSE=<100..400>.
    **POE2_LUA_GC_PAUSE=400 is the way back to PoB's own.** Pool workers inherit the variable.
    It decides only WHEN dead memory is freed, never a number. The evidence:
    - PERF2 read 7,920 bridge answers at 200 and at 150 byte-identical to 400's in one engine (360 builds x 22
      read-only methods, one of which, flaskData, is a constant error text there: 21 real answers per build); PoB's
      own code has no finalizers and walks no weak table (PERF2.report.md section 2). PERF6 compared 400 against 200
      across two processes: 2,200 answers, every one identical but for exportXml's line order, which differs as much
      between two processes at 400 (PERF6.report.md section 6).
    - PERF3 ran the full suite on real PoB under each: unset (400) 674 passed, 200: 674 passed, 150: 674 passed, 0
      failed in each (POE2T2609); processor time 1,623 s at 400 against 1,055 s at 200.
    - PERF6's timed searches (gate build 2b75e, 400 s, 4 workers, order 400 / 200 / 200 / 400): 48,101 and 55,458
      builds scored at 400, 51,460 and 51,475 at 200 (the same speed within what four runs on a shared PC can show);
      all processes together peaked at 4.2-5.3 GB at 400 against 3.1-3.2 GB at 200 (POE2T2617-2620).
    A value that isn't a whole number in 100..400 is an error, never a silent fallback."""
    text = os.environ.get(GC_PAUSE_VARIABLE, "").strip()
    if not text:
        return GC_PAUSE_DEFAULT
    try:
        pause = int(text)
    except ValueError:
        pause = -1
    if not 100 <= pause <= 400:
        raise PobError(f"{GC_PAUSE_VARIABLE}={text!r}: a whole number from 100 to 400 (400 is PoB's own), or unset "
                       f"for {GC_PAUSE_DEFAULT}")
    return pause


BOOT_GC_VARIABLE = "POE2_BOOT_GC"


def boot_gc() -> bool:
    """Whether the collector keeps this process's own pace (gc_pause) while PoB loads, with one full collection at the
    end of the boot (PERF15, 14 Nov 2026): True unless POE2_BOOT_GC=0, which is the way back.

    Why: Launch.lua line 18 sets the pause to 400 for the load, so an engine's Lua heap climbed to ~250 MB during the
    boot though ~115 MB is in use at its end, and the process kept ~300 MB from Windows (POE2T2746-2747). How: before
    bootstrap.lua, collectgarbage is wrapped so a "setpause" from PoB is ignored; after the boot the real function is
    put back. When the collector runs changes no value PoB computes (no __gc in PoB or the bridge; their weak tables
    are keyed by live objects): the proof is the gate builds' fixed workload and a real suite, on and off."""
    text = os.environ.get(BOOT_GC_VARIABLE, "").strip().lower()
    if text in ("", "1", "on"):
        return True
    if text in ("0", "off"):
        return False
    raise PobError(f"{BOOT_GC_VARIABLE}={text!r}: unset or 1 (on), or 0 (off: PoB's own pause of 400 while it loads)")


BOOT_GC_BEFORE = """
local real = collectgarbage
BOOT_GC_REAL = real
real("setpause", %d)
function collectgarbage(what, ...)
	if what == "setpause" then
		return real("setpause", %d)  -- PoB's Launch.lua asks for 400 while it loads: keep ours (the old value is returned, as ever)
	end
	return real(what, ...)
end
"""
BOOT_GC_AFTER = """
collectgarbage = BOOT_GC_REAL
BOOT_GC_REAL = nil
collectgarbage("collect")
"""

READ_CACHE_VARIABLE = "POE2_READ_CACHE"
# Bridge methods that only read the loaded build (engine/bridge.lua: sourceLines walks the allocated passives, the
# equipped items' lines and the enabled gems; groups describes the socket groups; getConfig copies the Configuration
# tab's input; stats picks fields from the last calculation's output). None of them calculates or writes anything.
CACHED_READS = frozenset({"sourceLines", "groups", "getConfig", "stats"})
# Bridge methods that leave those four answers as they were (PERF14), so the kept answers outlive them. Their own
# answers are not kept (they rarely repeat: POE2T2709). What each does in engine/bridge.lua: activeSkills, cullSplit
# query the last calculation's environment; attributeNodes, allocatedNodes, conqueredNodes, frontier, pointBudget
# read the passive spec; equipped reads the items' text; useRates calculates each asked group in an environment of
# its own (calcs.initEnv "CALCULATOR", which sets no group's displaySkillList or mainActiveSkill: CalcSetup 2393-2432
# write those in "MAIN" / "CALCS" only) and puts build.mainSocketGroup and the group's mainActiveSkill back.
# PERF15: chargeGain queries the last calculation's modDB and output (ModStore's Sum / More / Override assign
# nothing: ModStore.lua 153-345), the flask and charm slots' "active" flags and calcLib.buildSkillInstanceStats (a new
# table of its own); supportCandidates asks calcLib.canGrantedEffectSupportActiveSkill about each gem (locals only).
# exportXml stays OUT on purpose: build:SaveDB is not a read, ItemsTab:Save rebuilds and re-parses every item's text
# (ItemsTab.lua 1219, item:BuildAndParseRaw), so the answers kept before it are dropped as before.
# The proof is POE2_READ_CACHE=check on a whole real suite and the gate builds, not the reading alone.
# (FASTA3, 10 Dec 2026) POE2_READ_CACHE_ACTIVE: activeSkills kept as well (CACHED_READS_ACTIVE). It stays a passing
# read (it leaves the other kept answers as they were, PERF14); keeping its own answer is exact for the same reason the
# four above are kept: it only queries the last calculation's environment, and between a kept answer and its reuse
# only reads ran. The old reason not to keep it ("rarely repeat", POE2T2709) no longer holds: POE2T17799 (2b75b seeded
# 30 s + finalize 30 s) asked it 100,428 times, 31,804 of them (32 %) a repeat with only reads in between, 47 s of PoB
# time (useRates: 16,954 asks, 0 repeats, so it stays unkept).
READ_CACHE_ACTIVE_VARIABLE = "POE2_READ_CACHE_ACTIVE"
PASSING_READS = frozenset({"activeSkills", "useRates", "attributeNodes", "equipped", "allocatedNodes", "conqueredNodes",
                           "frontier", "pointBudget", "cullSplit", "chargeGain", "supportCandidates",
                           "wildwoodSlots",  # (R10 UNIQ10: a read)
                           *("facts", "summary", "flaskData", "poba1AttackSpeedMods", "rageFloor", "multiplierLines",
                             "shockMagnitude", "flammabilityMagnitude", "cursesInflicted", "enemyResists",
                             "radiusJewels", "setRates", "minionTypes", "grantedAttackHit",
                             "flatHitOf",  # (PERF186, below; MECHR65: flatHitOf puts all back, as setRates)
                             # (TRAIN191, AUDIT110's A67-565) regenFlips (roles-17's cost cap, once an apply) queries the last
                             # calculation's modDB with cfg.overrideCond: Flag / Sum / More / GetCondition and the bridge's own
                             # versions of them build locals only. EvalMod's one write (tag.div of a mod with a divVar) is made
                             # again before each use, and no regeneration mod has one (checked: ModStore.lua, ModDB.lua and
                             # every "divVar" under PoB's src/: one support's Damage line)
                             "regenFlips")})
# (PERF186, 18 Dec 2026) Inside one Assumptions.apply the models asked PoB ~520 questions, ~175 of them reaching PoB, and
# a third of those (run1: 59 of 174 at rest; 15,148 of 39,555 over a fresh score, 11.4 s of its 143.5 s) came back
# byte-identical to an answer already given in the same apply: groups, stats, sourceLines, getConfig and activeSkills
# asked again because a read the lists above didn't name had dropped the kept answers in between. The droppers, per
# apply (scratch/perf186/measure.py on run1 / BUILDTEST10 47 / BUILDTEST9 46): facts 7, flaskData 3, and summary,
# poba1AttackSpeedMods, setRates, rageFloor, multiplierLines, shockMagnitude once each. What each does in
# engine/bridge.lua: facts builds new tables from the socket groups, the allocated nodes, the slots' items and PoB's
# warning lines, and calls summary, radiusJewels, treeCheck() (no `prune`: its only write path) and pickStats (stats'
# own picker); summary reads the spec, the character level and the main skill's name; flaskData parses the given item
# texts into NEW items (makeItem: new("Item", raw), nothing equipped); poba1AttackSpeedMods, rageFloor, multiplierLines,
# shockMagnitude, flammabilityMagnitude, cursesInflicted, enemyResists query the last calculation's modDBs (Sum / More
# / Flag / Tabulate / GetMultiplier assign nothing: ModStore.lua 153-300); radiusJewels walks the jewel sockets.
# setRates is useRates' twin: each stat set calculated in calcs.initEnv "CALCULATOR" and the stat set, the group's
# mainActiveSkill, build.mainSocketGroup, the added base flags and (with `without`) the assumption list put back
# (bridge.lua setRates' end). minionTypes is the same for each minion of a group's skill (instance.skillMinion, the
# group's mainActiveSkill and build.mainSocketGroup put back); grantedAttackHit adds a hidden socket group of its own,
# calculates it in a CALCULATOR environment and removes it again, data.skills[id] and build.mainSocketGroup put back
# (the minion build BT9 46 called each between identical answers: 678 / 958 repeats over a fresh score). noFlaskDps
# stays OUT (it runs PoB's misc calculator with the flask slots switched).
# The proof, as PERF14 / 15: POE2_READ_CACHE=check on the 3 builds (scratch/perf186), every kept answer asked again.
# facts / summary / flaskData answers are kept too (CACHED_READS_PERF186: they repeat with only reads between; chargeGain
# as well, PERF15's read).
CACHED_READS_PERF186 = frozenset({"facts", "summary", "flaskData", "chargeGain"})
# (PERF186 row 2) Writes that are reads when they answer they changed nothing: the kept answers stay and write_epoch
# stays. bridge.syncMonsters (bridge.lua 12148): `changed` false means each list monsterList rebuilt (a read of the gems'
# skillMinion, bridge.lua 12017) equals build.spectreList / beastList element by element, so nothing is assigned and
# recalc() isn't run (checked: the function's whole body and monsterList's, PERF186 18 Dec; no other side effect).
QUIET_WRITES = {"syncMonsters": lambda answer: isinstance(answer, dict) and answer.get("changed") is False}
CACHED_READS = CACHED_READS | CACHED_READS_PERF186
CACHED_READS_ACTIVE = CACHED_READS | {"activeSkills"}


def read_cache_active() -> bool:
    """POE2_READ_CACHE_ACTIVE (FASTA3): unset or "1" keeps activeSkills' answers too (CACHED_READS_ACTIVE); "0" doesn't.
    (PERF186) ON by default, as FASTA3's 29fffad74 made it on fast-a (never merged: the lane was parked), the manager's
    10 Dec 17:03 ruling (an exact cache defaults ON once proven): FASTA3's POE2_READ_CACHE=check runs found no difference
    (2b75b / 2b75d seeded POE2T18851 / 18853, and with finalize POE2T18856 / 18857), and PERF186's on its 3 builds. It
    is the biggest repeat left after PERF186's passing reads: 3,451 / 3,255 / 1,736 identical activeSkills answers
    over a fresh score of run1 / BT10 47 / BT9 46 (scratch/perf186/out/new_*.json)."""
    text = os.environ.get(READ_CACHE_ACTIVE_VARIABLE, "").strip().lower()
    if text in ("0", "off"):
        return False
    if text in ("", "1", "on"):
        return True
    raise PobError(f"{READ_CACHE_ACTIVE_VARIABLE}={text!r}: unset or 1 (on), 0 (off)")


# (R10 MODEL19, the manager 06:09 (1): "cache the busiest probe readings per PoB state") POE2_READ_CACHE_RATES:
# useRates' rows kept PER GROUP. The setConfig profile by call site (POE2T21264: 2b75b seeded 30 s + finalize 30 s on
# model10 d7bb1f10b) put useRates first by far: 18,589 asks, 619 s of PoB time (setConfig 332 calls, 117 s, no no-ops),
# and FASTA3's whole-call repeats are 0 (each caller asks its own list of groups). bridge.useRates calculates each
# asked group in an environment of its own (calcs.initEnv "CALCULATOR" per index, its mainSocketGroup / config put
# back: engine/bridge.lua 8783-9452), so a row depends on that group's (index, active, stat set) and the call's other
# arguments (config, ailmentThreshold ...) only: kept under that key while only reads run (the same rule as the
# CACHED_READS: dropped at any other call), the missing groups asked in one call, the rows mapped back by position
# (an answer that doesn't map one row per asked group, e.g. a failed calculation, is passed through uncached).
# POE2_READ_CACHE=check asks every group again and compares. (R10 MODEL20, the manager 07:21 (1)) ON BY DEFAULT: the
# check run POE2T21268 (2b75b seeded 10 s, POE2_READ_CACHE=check) answered 1,963 of 17,749 group asks from the cache,
# every one equal to PoB's, and the final build's xml_sha equalled the d7bb1f10b baseline. "0" / "off" turns it off;
# POE2_READ_CACHE=0 (every call to PoB) turns it off as well (call's first branch).
READ_CACHE_RATES_VARIABLE = "POE2_READ_CACHE_RATES"
RATE_SPLIT = ("indices", "actives", "statSets")


def read_cache_rates() -> bool:
    """POE2_READ_CACHE_RATES (MODEL19; on by default since MODEL20): unset or "1" keeps useRates' rows per group;
    "0" off."""
    text = os.environ.get(READ_CACHE_RATES_VARIABLE, "").strip().lower()
    if text in ("0", "off"):
        return False
    if text in ("", "1", "on"):
        return True
    raise PobError(f"{READ_CACHE_RATES_VARIABLE}={text!r}: unset or 1 (on, the default), 0 (off)")


# (PERF192 row 3) POE2_STATE_MEMO: PoB's answers kept per STATE, not only until the next write. The models' readings are full
# of round trips: "what does PoB read without my own mods" (setAssumptions with some left out, then the same list put
# back: ~20 places in assumptions.py, a whole recalculation each whose numbers nobody reads), and inner._without (a
# configuration box off, then on again: every reading of the state before it asked once more). Between two writes of
# another kind (an item, a gem, a passive, a load: a new "base") PoB's state is its base + the configuration inputs +
# the installed assumption list, so a write that goes back to inputs already seen goes back to answers already given:
# - setAssumptions / setConfig to a state seen since the base began: not sent (OWED) and answered from what it answered
#   then; its reads answer from that state's own store. The first question the store can't answer sends the owed write
#   first (one recalculation, as before); a newer write of the same kind replaces it unsent;
# - every read (CACHED_READS_ACTIVE, PASSING_READS, useRates' rows, noFlaskDps) is kept per state.
# It takes as given what the read cache and rest_skip already do: the same inputs give the same answers. "check": every
# write is sent and every kept answer asked again, a difference raises PobError.
STATE_MEMO_VARIABLE = "POE2_STATE_MEMO"
MEMO_WRITES = {"setAssumptions": "mods", "setConfig": "vars"}
MEMO_READS = CACHED_READS_ACTIVE | PASSING_READS | {"noFlaskDps"}
MEMO_STATES = 64  # (states kept since the base began: a bound on memory; the oldest goes)
# Writes after which PoB still holds the same assumption list (bridge.lua's assumedMods is assigned in setAssumptions, and in
# setRates, which puts it back: checked, grep of assumedMods over engine/bridge.lua); after any other it is taken as unknown
MEMO_KEEPS_MODS = frozenset({"equip", "setGroup", "allocate", "exportXml", "setAttributes", "removeGroup", "setExtraPoints"})


def state_memo() -> str:
    """POE2_STATE_MEMO: unset or "0" off (until its A/B is read), "1" on, "check" on with every answer asked again."""
    text = os.environ.get(STATE_MEMO_VARIABLE, "").strip().lower()
    if text in ("", "0", "off"):
        return "off"
    if text in ("1", "on"):
        return "on"
    if text == "check":
        return "check"
    raise PobError(f"{STATE_MEMO_VARIABLE}={text!r}: unset or 0 (off), 1 (on) or check")


class _SettledLua:
    """The Lua state as everyone outside PobEngine.call sees it under POE2_STATE_MEMO: an owed write is sent before anything
    else runs in it."""

    def __init__(self, engine: "PobEngine", lua: Any) -> None:
        self.__dict__.update(_engine=engine, _lua=lua)

    def run(self, code: str, chunk_name: str, *args: Any) -> list[bytes]:
        if chunk_name != "log_tail":
            self._engine._settle_owed()
        return self._lua.run(code, chunk_name, *args)

    def call(self, *args: Any) -> list[bytes]:
        self._engine._settle_owed()
        return self._lua.call(*args)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._lua, name)


def _digest(text: str) -> str:
    return hashlib.blake2b(text.encode("utf-8", "surrogatepass"), digest_size=16).hexdigest()


def read_cache() -> str:
    """How this process's engines answer a repeated read (PERF13, 13 Nov 2026): "on" (the default), "off"
    (POE2_READ_CACHE=0: every call goes to PoB, as before) or "check" (POE2_READ_CACHE=check: a repeat is answered
    from the cache AND asked again, and a difference raises PobError: the equality check for this cache).

    Why: the custom models each ask PoB for the build's lines and groups themselves. In one timed gate search (2b75b,
    400 s, 4 workers, POE2T2707) sourceLines was asked 27,790 times (1.4 GB of JSON written by PoB) and groups 62,382
    times; 91 % and 95 % of those repeated a question already answered since the build last changed (POE2T2709).
    What is cached: the answer's bytes for (method, arguments) of the CACHED_READS, dropped at any other call
    (commits, what-ifs, every method not listed, and anything run through engine.lua directly) except the
    PASSING_READS, so an answer is only reused while nothing that could change it has touched PoB. Each caller still
    gets its own decoded copy."""
    text = os.environ.get(READ_CACHE_VARIABLE, "").strip().lower()
    if text in ("", "1", "on"):
        return "on"
    if text in ("0", "off"):
        return "off"
    if text == "check":
        return "check"
    raise PobError(f"{READ_CACHE_VARIABLE}={text!r}: unset or 1 (on), 0 (off) or check")


SETGROUP_VARIABLE = "POE2_SETGROUP"


def setgroup_mode() -> str:
    """How bridge.setGroup recalculates when a skill part or stat set is given (PERF14, 13 Nov 2026): "one" (the
    default: the part is written before the one recalculation), "two" (POE2_SETGROUP=two: recalculate, write,
    recalculate again, as before) or "check" (POE2_SETGROUP=check: one, then the two-step way, and PobError when
    PoB's whole output differs: the equality check for this shortcut)."""
    text = os.environ.get(SETGROUP_VARIABLE, "").strip().lower()
    if text in ("", "1", "one"):
        return "one"
    if text in ("2", "two", "check"):
        return "two" if text == "2" else text
    raise PobError(f"{SETGROUP_VARIABLE}={text!r}: unset or one, two or check")


CALCS_PASS_VARIABLE = "POE2_CALCS_PASS"


def calcs_pass_mode() -> str:
    """When PoB's second calculation pass (the Calcs tab's own, CalcsTab.lua 486) runs (PERF18, 14 Nov 2026): "late" (the
    default since 31 Dec 2026: its setup at once, the rest when an export next reads its result; at once whenever a gem's
    Calcs-tab choice differs from its main one: engine/bridge.lua's last section), "now" (POE2_CALCS_PASS=now: on every
    recalculation, PoB untouched) or "check" (POE2_CALCS_PASS=check: a "late" PoB and a "now" PoB side by side
    in this process, every call made on both, PobError when two answers differ: the equality check for "late",
    which sees whatever the pass leaves behind as soon as any answer shows it; twice the memory and time)."""
    text = os.environ.get(CALCS_PASS_VARIABLE, "").strip().lower() or "late"
    if text in ("0", "now"):
        return "now"
    if text in ("late", "check"):
        return text
    raise PobError(f"{CALCS_PASS_VARIABLE}={text!r}: unset or late, now (or 0) or check")


MISC_PASS_VARIABLE = "POE2_MISC_PASS"


def misc_pass_mode() -> str:
    """When PoB's third calculation pass (the what-if calculator's base, CalcsTab.lua 525) runs (PERF192, 22 Dec 2026):
    "late" (the default since 31 Dec 2026: made when a what-if first asks for it, before it changes anything:
    engine/bridge.lua, BRIDGE_MISC_PASS) or "now" (POE2_MISC_PASS=now: on every recalculation, PoB untouched).
    POE2_CALCS_PASS=check puts this pass off too in its "late" PoB."""
    text = os.environ.get(MISC_PASS_VARIABLE, "").strip().lower() or "late"
    if text in ("0", "now"):
        return "now"
    if text == "late":
        return text
    raise PobError(f"{MISC_PASS_VARIABLE}={text!r}: unset or late, or now (or 0)")


COST_LOOP_VARIABLE = "POE2_COST_LOOP"


def cost_loop_mode() -> str:
    """How PoB's cost-warning loop (every active skill calculated once more after the main pass, Calcs.lua 533-576) sets its
    skills up (PERF192, 22 Dec 2026): "shared" (the default since 31 Dec 2026: one environment, reset between skills as PoB's
    own calcFullDPS does: engine/bridge.lua, BRIDGE_COST_LOOP) or "own" (POE2_COST_LOOP=own: one from nothing for each, PoB
    untouched). POE2_CALCS_PASS=check shares it too in its "late" PoB.

    These three together, on five kept builds (31 Dec 2026): 13 to 29 % less processor time for the same settlings, what-ifs and
    put-backs, every number letter for letter the same."""
    text = os.environ.get(COST_LOOP_VARIABLE, "").strip().lower() or "shared"
    if text in ("0", "own"):
        return "own"
    if text == "shared":
        return text
    raise PobError(f"{COST_LOOP_VARIABLE}={text!r}: unset or shared, or own (or 0)")


LUAJIT_LIMITS_VARIABLE = "POE2_LUAJIT_LIMITS"
# LuaJIT translates the code that runs often into machine code, and starts over once the number of pieces or their size reaches a limit.
LUAJIT_LIMITS = ("maxtrace=20000", "maxmcode=65536", "maxirconst=2000")


def luajit_limits() -> str:
    """How much translated code LuaJIT keeps (31 Dec 2026): "large" (the default: LUAJIT_LIMITS) or "own" (POE2_LUAJIT_LIMITS=own:
    LuaJIT's defaults). It decides which code runs translated, never what it calculates. One fixed programme of settlings, weighings,
    what-ifs and put-backs on five kept builds: 9 to 15 % less processor time, 120 of 120 readings letter for letter the same, 30 to
    115 MB more an engine (of about 1,000). POE2_CALCS_PASS=check runs its "late" PoB with the large limits and the other with LuaJIT's own."""
    text = os.environ.get(LUAJIT_LIMITS_VARIABLE, "").strip().lower() or "large"
    if text in ("0", "own"):
        return "own"
    if text == "large":
        return text
    raise PobError(f"{LUAJIT_LIMITS_VARIABLE}={text!r}: unset or large, or own (or 0)")


LEAN_POB_VARIABLE = "POE2_LEAN_POB"


def lean_pob() -> bool:
    """Whether PoB leaves out the work it does for its window, which isn't there (PERF193, 23 Dec 2026: engine/bridge.lua, BRIDGE_LEAN:
    drawing the passive tree and the buttons after each recalculation, reading its own modules from disk again): True unless
    POE2_LEAN_POB=0, PoB's whole frame. No number depends on it; POE2_CALCS_PASS=check runs a lean PoB beside one that isn't."""
    text = os.environ.get(LEAN_POB_VARIABLE, "").strip().lower()
    if text in ("", "1", "on"):
        return True
    if text in ("0", "off"):
        return False
    raise PobError(f"{LEAN_POB_VARIABLE}={text!r}: unset or 1 (on), or 0 (off: PoB's whole frame)")


def _table_orders_out(value: Any) -> Any:
    """value with every text's runs of PoB's table-order lines sorted (replay.table_order_free: an item's "{base:N}"
    lines, a gem's StatSetIndex lines), which two Lua states write in different orders."""
    from builder.pob import replay
    if isinstance(value, dict):
        return {key: _table_orders_out(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_table_orders_out(item) for item in value]
    return replay.table_order_free(value) if isinstance(value, str) else value


class _Checked:
    """Two Lua states used as one (POE2_CALCS_PASS=check): everything runs on both, the "late" one first, and the
    answers must be the same (replay.same_answer: equal but for the bridge's stopwatch readings and the orders PoB
    picks anew in each state). Returns the "late" state's answer."""

    def __init__(self, late: LuaState, now: LuaState) -> None:
        self.late, self.now = late, now
        self.compared = self.unequal_bytes = 0

    @property
    def calls(self) -> int:
        return self.late.calls

    def run(self, code: str, chunk_name: str, *args: str | bytes) -> list[bytes]:
        if chunk_name == "log_tail":
            return self.late.run(code, chunk_name, *args)
        return self._both("run", chunk_name, code, chunk_name, *args)

    def call(self, function: str, *args: str | bytes) -> list[bytes]:
        return self._both("call", function, function, *args)

    def close(self) -> None:
        self.late.close()
        self.now.close()

    def _both(self, how: str, what: str, *args: str | bytes) -> list[bytes]:
        answers: list[Any] = []
        for state in (self.late, self.now):
            try:
                answers.append(getattr(state, how)(*args))
            except LuaError as error:
                answers.append(error)
        late, now = answers
        if isinstance(late, LuaError) or isinstance(now, LuaError):
            if isinstance(late, LuaError) and isinstance(now, LuaError):
                raise late
            raise PobError(f"{what}: one PoB raised and the other did not ({CALCS_PASS_VARIABLE}=check); "
                           f"put off: {late!r:.2000}; as it is: {now!r:.2000}")
        self.compared += 1
        if late != now:
            from builder.pob import replay  # (replay imports this module)
            self.unequal_bytes += 1
            bridge_call = how == "call" and what == "bridge_dispatch" and len(args) > 1
            method = str(args[1]) if bridge_call else what
            same = False
            if bridge_call and len(late) == len(now) == 2 and late[0] == now[0] == b"true":
                # ({"ok": answer}: the shape a recording keeps, which same_answer's order-free paths are written for)
                a, b = ({"ok": replay._strip_timings(json.loads(answer[1]))} for answer in (now, late))
                same = replay.same_answer(f"call:{method}", a, b)
                if not same:  # (an item's raw text holds the same table-order lines as an export: bridge.equipped)
                    same = _table_orders_out(a) == _table_orders_out(b)
                where = "" if same else replay.difference(a, b)
            else:
                where = f"put off: {late!r:.2000}; as it is: {now!r:.2000}"
            if not same:
                raise PobError(f"{method}: PoB with its second pass put off answers differently from PoB as it is "
                               f"({CALCS_PASS_VARIABLE}=check; the difference is from as it is to put off): {where}")
        return late


def base_overrides_lua(rules: bool) -> str:
    """(R10 ITEMS1) The Lua PobEngine.sync_rules runs for the rules in force: BRIDGE_RULES10 and BRIDGE_R10.setBaseOverrides
    with the one 1.0 base table (items10.base_overrides_10: GameData.bases reads it too; RECHECK1B: each base's whole 1.0
    weapon row, absolute, in place of the flat two-hand damage factor, so the call has two arguments: TRAIN179, AUDIT83
    A80-26 / A80-42). (PBEXPORT2) The bridge applies none of it while BRIDGE_POB_DATA_10 (the 1.0 data overlay loaded:
    its bases are 1.0's)."""
    from builder.search.items10 import base_overrides_10

    table = ", ".join(f"[{json.dumps(name)}] = {{{', '.join(f'{k} = {v!r}' for k, v in over.items())}}}"
                      for name, over in base_overrides_10().items())
    flag = "true" if rules else "false"
    return f"BRIDGE_RULES10 = {flag}; BRIDGE_R10.setBaseOverrides({flag}, {{{table}}})"


class PobEngine:
    writes = 0  # (PERF186 row 2: write_epoch; a class default for engines made without __init__ in tests)

    def __init__(self, pob_dir: Path = POB_DIR) -> None:
        slots.take()  # inside the PC queue: one of PoE2's 6 LuaJIT slots for this process, or PoolFull
        pob_dir = pob_dir.resolve()  # before chdir, so relative paths mean what the caller meant
        src = pob_dir / "src"
        started = time.perf_counter()
        os.chdir(src)
        calcs = calcs_pass_mode()
        misc, costs, limits = misc_pass_mode(), cost_loop_mode(), luajit_limits()
        self.lua = self._boot(pob_dir, src, "now" if calcs == "now" else "late", "late" if calcs == "check" else misc,
                              "shared" if calcs == "check" else costs, lean=calcs == "check" or lean_pob(),
                              limits="large" if calcs == "check" else limits)
        if calcs == "check":
            self.lua = _Checked(self.lua, self._boot(pob_dir, src, "now", lean=False))  # type: ignore[assignment]
        self.boot_seconds = time.perf_counter() - started
        self._read_cache = read_cache()
        self._cached_reads = CACHED_READS_ACTIVE if read_cache_active() else CACHED_READS  # (FASTA3)
        self._reads: dict[tuple[str, str], bytes] = {}  # (method, arguments) -> PoB's answer since the last other call
        self._reads_at = -1  # self.lua.calls after the last call made here: anything else run in Lua since drops them
        self.read_hits = 0
        self.writes = 0  # (PERF186 row 2: write_epoch) calls that dropped the kept answers: anything not a read
        self._cache_rates = read_cache_rates()  # (MODEL19: useRates per group)
        self.rate_asks = self.rate_hits = 0
        self._rules10: bool | None = None  # (R10 ITEMS1: the rules the bridge was last told, BRIDGE_RULES10)
        self._memo = "off" if self._read_cache == "off" else state_memo()  # (PERF192 row 3)
        if self._memo != "off":
            self._read_cache = "check" if self._memo == "check" else self._read_cache  # (useRates' rows too)
            self._mods_key: str | None = None  # (the assumption list PoB holds; None: not known)
            self._owed: dict[str, Any] = {}  # (writes answered but not sent: {"mods": list, "vars": dict})
            self.memo_hits = {"write": 0, "read": 0, "sent": 0, "settled": 0}
            self._new_base()
            self.lua = _SettledLua(self, self.lua)  # type: ignore[assignment]

    def _boot(self, pob_dir: Path, src: Path, calcs: str, misc: str = "now", costs: str = "own", lean: bool = True,
              limits: str = "own") -> LuaState:
        """A Lua state with PoB and the bridge loaded; calcs, misc: "now" or "late" (calcs_pass_mode, misc_pass_mode); costs: "own" or
        "shared" (cost_loop_mode); lean: lean_pob; limits: luajit_limits."""
        lua = LuaState(pob_dir / "runtime")
        tight = boot_gc()
        if tight:
            lua.run(BOOT_GC_BEFORE % (gc_pause(), gc_pause()), "boot_gc_before")
        from builder.pob import data10  # (PBEXPORT1) PoB data regenerated from the 1.0 files, over src/Data

        if data10.active() and (overlay := data10.overlay_dir()) is not None:
            self._run_file(lua, ENGINE_DIR / "data10.lua", overlay.resolve().as_posix())
        self._run_file(lua, ENGINE_DIR / "bootstrap.lua", src.as_posix(), *bootstrap_args())  # (PORT1: no more on Windows)
        from builder.pob import tree10  # (GGG1) PoB tree "1_0" from GGG's 1.0 export, read by bridge.lua's GGG1 block

        if (tree_dir := tree10.ensure(pob_dir)) is not None:
            lua.run(f"BRIDGE_TREE10_DIR = {json.dumps(tree_dir.resolve().as_posix())}", "tree10_dir")
            from builder.data import tree_asked  # (GGG2; AUDIT76 A67-124) the bridge reads the ONE parser's answer

            # (U255: unset is the live tree. The bridge asks for the rules at every call: a test may switch them)
            lua.run(f"BRIDGE_TREE10_WANTED = {'false' if tree_asked() == '0.5' else 'true'}", "tree10_wanted")
        if data10.active():  # (OLD1) the bases 1.0 renamed, for a build saved before it (bridge.oldCode)
            from builder.renames10 import base_renames

            rows = ", ".join(f"[{json.dumps(old)}] = {json.dumps(new)}" for old, new in base_renames().items())
            lua.run(f"BRIDGE_BASE_RENAMES = {{ {rows} }}", "base_renames")
        self._run_file(lua, ENGINE_DIR / "bridge.lua")
        if tight:
            lua.run(BOOT_GC_AFTER, "boot_gc_after")
        # after boot: Launch.lua sets PoB's own 400 while it loads
        lua.run(f'collectgarbage("setpause", {gc_pause()})', "gc_pause")
        mode = setgroup_mode()
        if mode != "one":
            lua.run(f'BRIDGE_SETGROUP = "{mode}"', "setgroup_mode")
        if calcs != "now":
            lua.run(f'BRIDGE_CALCS_PASS = "{calcs}"', "calcs_pass_mode")
        if misc != "now":
            lua.run(f'BRIDGE_MISC_PASS = "{misc}"', "misc_pass_mode")
        if costs != "own":
            lua.run(f'BRIDGE_COST_LOOP = "{costs}"', "cost_loop_mode")
        if lean:
            lua.run("BRIDGE_LEAN = true", "lean_pob")
        if limits == "large":
            lua.run(f"jit.opt.start({', '.join(json.dumps(one) for one in LUAJIT_LIMITS)}); jit.flush()", "luajit_limits")
        return lua

    def sync_rules(self) -> None:
        """(R10 ITEMS1) Tell the bridge the rules in force (BRIDGE_RULES10, and the 1.0 base table into PoB's
        data.itemBases), once per change of builder.rules10.on()."""
        from builder import rules10

        if (rules := rules10.on()) != self._rules10:
            flag = "true" if rules else "false"
            self.lua.run(base_overrides_lua(rules), "rules10")
            # (POBA3F sweep, 1.0.0 lines 1399-1429) 1.0's augment text (items10.RUNE_TEXT_10) into PoB's data.itemMods.Runes
            from builder.data import GameData
            from builder.search.items10 import lua_rune_overrides

            # (PBEXPORT3) the dump this reads is the one `builder.data dump` is MAKING when a new overlay's first dump
            # runs (data_dir is -d10-<stamp>, absent until then): every dump of a regenerated overlay failed here
            # (FileNotFoundError, 27331740). With no dump yet the rune text is left as PoB's data has it (the dump
            # records PoB's own rows); an engine started once the dump exists applies it as before.
            try:
                runes = GameData()._part("runes")["runes"]  # (the 0.5 data: the table names the 1.0 lines)
            except FileNotFoundError:
                runes = None
            if runes is not None:
                self.lua.run(f"BRIDGE_R10.setRuneOverrides({flag}, {lua_rune_overrides(runes)})", "rules10 runes")
            from builder.search import wildwood10  # (R10 UNIQ10: Pragmatism's Wildwood Empowerment bonuses)

            self.lua.run(wildwood10.lua_call(rules), "rules10 wildwood")
            from builder.search import affinity  # (ITEMS30: Pale Sovereign's Demand's Affinities)

            self.lua.run(affinity.lua_call(rules), "rules10 affinities")
            self._rules10 = rules

    def call(self, method: str, **args: Any) -> Any:
        """Call bridge.<method>(args) and return its decoded JSON result. A repeated read (CACHED_READS) with nothing
        but reads (CACHED_READS, PASSING_READS) called in between is answered from the last answer's bytes (read_cache)."""
        text = json.dumps(args)
        self.sync_rules()
        if self._memo != "off":
            return self._memo_call(method, args, text)
        if self._read_cache == "off":
            return json.loads(self._dispatch(method, text))
        cached = self._cached_reads
        calls_before, kept = self.lua.calls, None
        if method in QUIET_WRITES and calls_before == self._reads_at:
            kept = dict(self._reads)
        if self.lua.calls != self._reads_at or (method not in cached and method not in PASSING_READS):
            self._reads.clear()
            self.writes += 1
        if method == "useRates" and self._cache_rates:
            got = self._use_rates(args)
            if got is not None:
                return got
        if method not in cached:
            # (PERF186 row 2) a write that answers it changed nothing (QUIET_WRITES) and ran on a clean cache: a read
            clean = method in QUIET_WRITES and self._reads_at == calls_before and kept is not None
            payload = self._dispatch(method, text)  # (a failed call leaves _reads_at behind: the next call drops)
            if method in PASSING_READS:
                self._reads_at = self.lua.calls
            answer = json.loads(payload)
            if clean and QUIET_WRITES[method](answer):
                self._reads, self.writes = kept, self.writes - 1
                self._reads_at = self.lua.calls
            return answer
        payload = self._reads.get((method, text))
        if payload is None:
            payload = self._reads[(method, text)] = self._dispatch(method, text)
        else:
            self.read_hits += 1
            if self._read_cache == "check":
                real = self._dispatch(method, text)
                if real != payload:
                    raise PobError(f"{method}: the read cache's answer differs from PoB's ({READ_CACHE_VARIABLE}=check); "
                                   f"cached: {payload[:2000]!r}; PoB's: {real[:2000]!r}")
        self._reads_at = self.lua.calls
        return json.loads(payload)

    # (PERF192 row 3) POE2_STATE_MEMO -----------------------------------------------------------------------------------

    def _new_base(self, method: str = "") -> None:
        """PoB's state may have changed in a way the memo doesn't follow: nothing kept answers any longer."""
        if method not in MEMO_KEEPS_MODS:
            self._mods_key = None
        self._base = getattr(self, "_base", 0) + 1
        self._inputs: dict | None = None  # (the configuration's inputs, read at the base's first setConfig)
        self._inputs_at_base: dict | None = None
        self._inputs_key = ""
        self._reads = {}
        self._states: dict[tuple, dict] = {(self._inputs_key, self._mods_key): self._reads}

    def _settle_owed(self) -> None:
        """Send the writes answered but not sent, as one recalculation."""
        owed, self._owed = self._owed, {}
        if not owed:
            return
        self.memo_hits["settled"] += 1
        if "vars" in owed:
            later = {"later": True} if "mods" in owed else {}
            self._dispatch("setConfig", json.dumps({"vars": owed["vars"], "fields": [], **later}))
        if "mods" in owed:
            self._dispatch("setAssumptions", json.dumps({"mods": owed["mods"], "fields": []}))
        self._reads_at = self.lua.calls

    def _memo_call(self, method: str, args: dict, text: str) -> Any:
        if self.lua.calls != self._reads_at:  # (something else ran in Lua, or a call failed half way)
            self._new_base()
        if method in MEMO_WRITES and set(args) <= {MEMO_WRITES[method], "fields"}:
            return self._memo_write(method, args, text)
        if method == "useRates" and self._cache_rates:
            got = self._use_rates(args)
            if got is not None:
                return got
        if method in MEMO_READS:
            payload = self._reads.get((method, text))
            if payload is None:
                payload = self._dispatch(method, text)
                self._reads[(method, text)] = payload
            else:
                self.read_hits += 1
                self.memo_hits["read"] += 1
                if self._read_cache == "check":
                    self._memo_same(method, payload, self._dispatch(method, text))
            self._reads_at = self.lua.calls
            return json.loads(payload)
        self._settle_owed()
        try:
            answer = json.loads(self._dispatch(method, text))
        except BaseException:
            self._new_base()
            raise
        if not (method in QUIET_WRITES and QUIET_WRITES[method](answer)):
            self.writes += 1
            self._new_base(method)
        self._reads_at = self.lua.calls
        return answer

    def _memo_write(self, method: str, args: dict, text: str) -> Any:
        """setAssumptions / setConfig: PoB goes to the state (inputs, assumption list) this names."""
        inputs, inputs_key, mods_key = self._inputs, self._inputs_key, self._mods_key
        if method == "setAssumptions":
            mods_key = _digest(json.dumps(args.get("mods") or []))
        else:
            if inputs is None:  # (the bridge's getConfig reads the inputs alone, whatever is owed: _dispatch, not call)
                inputs = json.loads(self._dispatch_as_is("getConfig", "{}"))["input"]
                self._inputs_at_base = inputs
            # (False and "nil" both take an input away, or write False where PoB's default is on: kept as False, never
            # read as "absent": at worst a state is not recognised)
            inputs = {**inputs, **{k: (False if v == "nil" else v) for k, v in (args.get("vars") or {}).items()}}
            inputs_key = "" if inputs == self._inputs_at_base else _digest(json.dumps(inputs, sort_keys=True, default=str))
        self.writes += 1
        state = (inputs_key, mods_key)
        reads = self._states.get(state)
        want = ("@stats", json.dumps(args.get("fields")))
        kept = None if reads is None else reads.get(want)
        if kept is None and reads is not None and args.get("fields") == []:
            kept = b'{"stats": {}}'  # (a put-back: nothing asked of it)
        kind = "mods" if method == "setAssumptions" else "vars"
        value = (args.get("mods") or []) if kind == "mods" else {**self._owed.get("vars", {}), **(args.get("vars") or {})}
        if kept is not None and self._memo != "check":
            self._owed[kind] = value
            self.memo_hits["write"] += 1
        else:
            owed, self._owed = self._owed, {}
            other = "vars" if kind == "mods" else "mods"
            try:
                if other in owed:  # (sent with this one, one recalculation for both)
                    self._dispatch("setConfig" if other == "vars" else "setAssumptions",
                                   json.dumps({other: owed[other], "fields": [], "later": True}))
                payload = self._dispatch(method, json.dumps({**args, kind: value}) if "vars" in owed and kind == "vars" else text)
            except BaseException:
                self._new_base()
                raise
            self.memo_hits["sent"] += 1
            if reads is None:
                reads = self._states[state] = {}
                if len(self._states) > MEMO_STATES:
                    self._states.pop(next(iter(self._states)))
            elif want in reads:
                self._memo_same(method, reads[want], payload)
            kept = reads[want] = payload
        self._inputs, self._inputs_key, self._mods_key, self._reads = inputs, inputs_key, mods_key, reads
        self._reads_at = self.lua.calls
        return json.loads(kept)

    def _dispatch_as_is(self, method: str, text: str) -> bytes:
        """A call that reads what no owed write's recalculation changes: sent with the write still owed."""
        owed, self._owed = self._owed, {}
        try:
            return self._dispatch(method, text)
        finally:
            self._owed = owed

    def _memo_same(self, method: str, kept: bytes, real: bytes) -> None:
        """("check") PoB's answer now against the one kept for this state."""
        if kept == real:
            return
        from builder.pob import replay  # (replay imports this module)

        a, b = ({"ok": replay._strip_timings(json.loads(x))} for x in (kept, real))
        if method in ("summary", "facts"):  # (facts answers with bridge.summary's own table and more)
            # (POE2T37078 / 37082) build.outputRevision counts PoB's recalculations (Build.lua 1392), which the memo makes fewer of: it
            # keys the drawn tooltips' and lists' caches and says nothing about the build (checked: every outputRevision in
            # vendor src; bridge.summary is its one reader here, and nothing in builder, benchmarks, tools or the page reads the key)
            for answer in (a, b):
                answer["ok"].pop("outputRevision", None)
        if replay.same_answer(f"call:{method}", a, b) or _table_orders_out(a) == _table_orders_out(b):
            return
        raise PobError(f"{method}: the answer kept for this state differs from PoB's ({STATE_MEMO_VARIABLE}=check; from kept to "
                       f"PoB's): {replay.difference(a, b)}")

    def write_epoch(self) -> int | None:
        """(PERF186 row 2) A number that moves whenever PoB's state may have changed since it was last read: each call that
        dropped the kept answers (any method outside CACHED_READS / PASSING_READS) and Lua run through engine.lua
        directly (seen as lua.calls != _reads_at, the read cache's own test). Equal numbers: only reads ran between.
        None when the read cache is off (no tracking: POE2_READ_CACHE=0)."""
        if self._read_cache == "off":
            return None
        return self.writes + (1 if self.lua.calls != self._reads_at else 0)

    def _use_rates(self, args: dict) -> Any:
        """(MODEL19, READ_CACHE_RATES_VARIABLE's note) useRates answered per group from the rows kept since the last
        write; None to take the plain path (arguments it can't split: a short or null actives / statSets list)."""
        indices = args.get("indices")
        if not isinstance(indices, list) or not indices:
            return None
        lists = {k: args.get(k) for k in RATE_SPLIT[1:] if k in args}
        if any(not isinstance(v, list) or len(v) < len(indices) or any(x is None for x in v[:len(indices)])
               for v in lists.values()):
            return None
        # (U872) which lists the call gives is part of the key: "skill 2 of group 3" (actives) and "part 2 of its skill" (statSets) are
        # both [3, 2], and the one was answered with the other's row until the next write
        base = json.dumps([sorted(lists), {k: v for k, v in args.items() if k not in RATE_SPLIT}], sort_keys=True)
        keys = [("useRates#", base, json.dumps([index] + [lists[k][n] for k in RATE_SPLIT[1:] if k in lists]))
                for n, index in enumerate(indices)]
        self.rate_asks += len(keys)
        kept = [self._reads.get(key) for key in keys]
        ask = [n for n, row in enumerate(kept) if row is None]
        if self._read_cache == "check" and len(ask) < len(keys):
            ask = list(range(len(keys)))
        if ask:
            sub = {**{k: v for k, v in args.items() if k not in RATE_SPLIT}, "indices": [indices[n] for n in ask],
                   **{k: [v[n] for n in ask] for k, v in lists.items()}}
            payload = self._dispatch("useRates", json.dumps(sub))
            self._reads_at = self.lua.calls
            answer = json.loads(payload)
            rows = answer.get("rates") if isinstance(answer, dict) and set(answer) == {"rates"} else None
            if not isinstance(rows, list) or len(rows) != len(ask) or any(
                    not isinstance(row, dict) or row.get("index") != indices[n] for row, n in zip(rows, ask)):
                if len(ask) == len(keys):
                    return answer  # (it doesn't map one row a group: as PoB gave it, nothing kept)
                payload = self._dispatch("useRates", json.dumps(args))
                self._reads_at = self.lua.calls
                return json.loads(payload)
            for row, n in zip(rows, ask):
                text = json.dumps(row)
                if kept[n] is not None and json.loads(kept[n]) != row:
                    raise PobError(f"useRates: the per-group cache's row for group {indices[n]} differs from PoB's "
                                   f"({READ_CACHE_VARIABLE}=check); cached: {kept[n][:2000]!r}; PoB's: {text[:2000]!r}")
                self._reads[keys[n]] = text  # type: ignore[assignment]
        self.rate_hits += len(keys) - len([n for n in ask if kept[n] is None])
        return {"rates": [json.loads(self._reads[key]) for key in keys]}

    def _dispatch(self, method: str, text: str) -> bytes:
        try:  # (PERF192: under POE2_STATE_MEMO self.lua sends an owed write first)
            ok, payload = self.lua.call("bridge_dispatch", method, text)
        except LuaError as error:
            raise PobError(f"{method}: {error}") from error
        if ok != b"true":
            raise PobError(f"{method}: {payload.decode('utf-8', 'replace')}")
        return payload

    def close(self) -> None:
        """Give the Lua state's memory back (hundreds of MB). A process that boots engines one after another (the
        tests) must close each: nothing else frees one. Calls after this raise PobError."""
        self.lua.close()

    def log_tail(self, lines: int = 30, lua: LuaState | None = None) -> str:
        try:
            (text,) = (lua or self.lua).run(
                "return table.concat(engineLog or {}, '\\n', math.max(1, #(engineLog or {}) - ...))",
                "log_tail",
                str(lines - 1),
            )
        except LuaError:
            return ""
        return text.decode("utf-8", "replace")

    def _run_file(self, lua: LuaState, path: Path, *args: str) -> None:
        try:
            lua.run(path.read_text(encoding="utf-8"), path.as_posix(), *args)
        except LuaError as error:
            raise PobError(f"{path.name}: {error}\n{self.log_tail(lua=lua)}") from error
