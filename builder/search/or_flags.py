"""(SEARCH51; AUDIT48 A48-14 / A48-16, the manager 30 Nov 17:56 / 18:13) PoB conditions that turn on from ANY of several
config boxes, weighed as one group.

inner.weigh_uptimes weighs each part-time box alone (r = DPS with that box off / with all on) and multiplies the
(u + (1 - u) r): right when the boxes act independently. But PoB has EITHER / OR conditions, and with two of their boxes
part-time, switching ONE off keeps the condition on through the other, so a line on it counted as if always on:
- one flag set by several boxes (ConfigOptions.lua: Condition:Immobilised from Heavy Stunned 1711, Pinned 1766, the
  Immobilised box 1777, Frozen 1831, Electrocuted 1864; Condition:Leeching from the four Leeching boxes 989-1001;
  Condition:SkillCritRecently 462 / 1152-1164; the player's Ignited / Chilled from the plain and the ground boxes);
- a mod tag that reads any of several flags (ModParser.lua `varList`: "while affected by an ailment" 1917, "affected by
  ailments", "chilled or frozen", "shocked or frozen" 1393, ...).
AUDIT48's probe POE2T0452 (NINJA1 dfb6d407a3, Bleeding 11.4% / Poisoned 20.4% of the fight, an "affected by Ailments"
node) found it; its readings came through inner._all_off, whose numbers-only deltas kept the ON state's SkillDPS rows
(SEARCH51's POE2T0148: Bleeding off 0.829 that way, 0.940 from the real off stats; inner._off_stats), so the size is
re-measured from the whole off stats (the report's before / after).

The fix, without a hand list: two part-time boxes are LINKED when they set a common PoB flag or their flags appear
together in one varList tag (both read from the vendored PoB's own files, so every OR condition PoB has is covered:
A48-16's 39 shared flags included). Linking too widely costs only time: within a linked group the factor is the exact
average over its boxes' on / off states, never an approximation, unless the group is larger than EXACT_MAX (then the
two-state correction flasks.shared_flag_factor uses, labelled). A group whose all-off reading matches the product of
its singles (within INDEPENDENT_TOLERANCE) is left as the product: one extra recalculation per linked group.
Labelled: the boxes are taken as up independently of each other (the shares multiply), as weigh_uptimes already does."""
from __future__ import annotations

import itertools
import re
from functools import lru_cache
from typing import Callable

from builder import POB_DIR

EXACT_MAX = 4  # (a group of 4 boxes: 11 more recalculations at most; larger groups take the two-state correction)
INDEPENDENT_TOLERANCE = 0.002  # (relative: an all-off reading this close to the singles' product adds nothing)

_BOX = re.compile(r'\{\s*var\s*=\s*"([^"]+)"')
_FLAG = re.compile(r'(enemyModList|modList):NewMod\("Condition:([A-Za-z]+)"')
_VARLIST = re.compile(r'varList\s*=\s*\{([^}]*)\}')
_NAME = re.compile(r'"([^"]+)"')


@lru_cache(maxsize=1)
def box_flags() -> dict[str, frozenset[str]]:
    """config var -> the PoB Condition flags its box sets (vendored ConfigOptions.lua, each `{ var = ...` block), each
    tagged with whose it is: "E:Frozen" (enemyModList: the boss's), "P:Ignited" (modList: the player's)."""
    text = (POB_DIR / "src" / "Modules" / "ConfigOptions.lua").read_text(encoding="utf-8", errors="ignore")
    starts = [(m.start(), m.group(1)) for m in _BOX.finditer(text)]
    out: dict[str, set[str]] = {}
    for (start, var), (end, _) in zip(starts, starts[1:] + [(len(text), "")]):
        flags = {("E:" if side == "enemyModList" else "P:") + flag for side, flag in _FLAG.findall(text[start:end])}
        if flags:
            out.setdefault(var, set()).update(flags)
    return {var: frozenset(flags) for var, flags in out.items()}


@lru_cache(maxsize=1)
def or_lists() -> tuple[frozenset[str], ...]:
    """The flag sets PoB's mod tags read as EITHER / OR (vendored ModParser.lua `varList = { ... }`), tagged as
    box_flags: the boss's ("E:") on an ActorCondition with actor "enemy" or a mod applied to the enemy (applyToEnemy),
    else the player's ("P:")."""
    text = (POB_DIR / "src" / "Modules" / "ModParser.lua").read_text(encoding="utf-8", errors="ignore")
    found = set()
    for m in _VARLIST.finditer(text):
        line = text[text.rfind("\n", 0, m.start()) + 1:text.find("\n", m.end())]
        side = "E:" if ('actor = "enemy"' in line or "applyToEnemy" in line) else "P:"
        found.add(frozenset(side + name for name in _NAME.findall(m.group(1))))
    return tuple(sorted((f for f in found if len(f) >= 2), key=sorted))


BRIDGE_PREFIX = "bridgeCondition"  # (engine/bridge.lua installBridgeConditions: the input sets the PLAYER's Condition)


def flags_for(var: str, flags_of: dict[str, frozenset[str]]) -> frozenset[str]:
    """(POBA4B, AUDIT69 A67-80, an OVERCOUNT when both are part-time) A box's PoB flags: ConfigOptions.lua's, or for the
    bridge's own input "bridgeCondition<Name>" (not in ConfigOptions: engine/bridge.lua installBridgeConditions puts
    Condition:<Name> FLAG on the player's modList) "P:<Name>". So poba4's spent-down conditionLowLife box and its
    count-as bridgeConditionLowLife flag link (both set Condition:LowLife), as does any other bridge condition with the
    PoB box or varList tag it shares a flag with."""
    found = flags_of.get(var)
    if found is not None:
        return found
    if var.startswith(BRIDGE_PREFIX) and len(var) > len(BRIDGE_PREFIX):
        return frozenset({"P:" + var[len(BRIDGE_PREFIX):]})
    return frozenset()


def linked_groups(variables: list[str], flags_of: dict[str, frozenset[str]] | None = None,
                  lists: tuple[frozenset[str], ...] | None = None) -> list[list[str]]:
    """The part-time config vars that share a flag or a varList, as groups of two or more (union-find; sorted)."""
    flags_of = box_flags() if flags_of is None else flags_of
    lists = or_lists() if lists is None else lists
    parent = {v: v for v in variables}

    def find(v: str) -> str:
        while parent[v] != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v

    def linked(a: str, b: str) -> bool:
        fa, fb = flags_for(a, flags_of), flags_for(b, flags_of)
        if fa & fb:
            return True
        return any(fa & group and fb & group for group in lists)

    for a, b in itertools.combinations(variables, 2):
        if linked(a, b):
            parent[find(a)] = find(b)
    groups: dict[str, list[str]] = {}
    for v in variables:
        groups.setdefault(find(v), []).append(v)
    return sorted((sorted(g) for g in groups.values() if len(g) >= 2), key=lambda g: g[0])


def group_factor(ups: list[float], ratios: list[float], ratio_off: Callable[[tuple[int, ...]], float]) -> tuple[float, str]:
    """The multiplier on weigh_uptimes' product for one linked group: `ups` each box's share of the fight, `ratios` DPS
    with that box alone off / all on, `ratio_off(indices)` DPS with those boxes off / all on (one recalculation each).
    The all-off case first: matching the singles' product, the group is independent (1.0). Else the exact average over
    every on / off state (up to EXACT_MAX boxes), or the two-state correction (more). Returns (factor, note)."""
    n = len(ups)
    product = 1.0
    for up, ratio in zip(ups, ratios):
        product *= up + (1.0 - up) * ratio
    if product <= 0 or n < 2:
        return 1.0, ""
    singles = 1.0
    for ratio in ratios:
        singles *= ratio
    none = ratio_off(tuple(range(n)))
    if abs(none - singles) <= INDEPENDENT_TOLERANCE * max(abs(singles), abs(none), 1e-12):
        return 1.0, ""
    if n > EXACT_MAX:
        down = 1.0
        for up in ups:
            down *= 1.0 - up
        exact = max(product + down * (none - singles), 0.0)
        return exact / product, (f"{n} linked boxes: the all-off case put back (x{none:.3f} with all off against the "
                                 f"singles' product x{singles:.3f}); states with some off taken from the singles "
                                 f"(over {EXACT_MAX} boxes: not every state measured)")
    readings = {(): 1.0, tuple(range(n)): none}
    for i, ratio in enumerate(ratios):
        readings[(i,)] = ratio
    expected = 0.0
    for size in range(n + 1):
        for off in itertools.combinations(range(n), size):
            if off not in readings:
                readings[off] = ratio_off(off)
            weight = 1.0
            for i, up in enumerate(ups):
                weight *= (1.0 - up) if i in off else up
            expected += weight * readings[off]
    expected = max(expected, 0.0)
    return expected / product, (f"every on / off state of the {n} linked boxes measured ({2 ** n} states; all off "
                                f"x{none:.3f} against the singles' product x{singles:.3f}): an EITHER / OR condition in "
                                "PoB stays on while any of them is")
