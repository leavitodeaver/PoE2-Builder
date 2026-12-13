"""Valour (1.0; MECHC103, R10 row 1.0.0 line 482, The Knight-errant). MECH-C1's module.

1.0.0 lines 479-482: The Knight-errant "No longer grant Iron Reflexes. It now grants 1 Valour for every metre travelled.
Valour takes the place of Rage and grants 1% more Armour and Evasion up to a maximum of 40%. It also now has Alternating
every 5 seconds: 100% increased Armour, 100% increased Evasion Rating, and +30-50 to Stun and Ailment Threshold."
The Valour keyword (poe2db 1.0, 8 Dec 2026, provisional; https://poe2db.tw/us/Valour, versioned 1.0.0): 1% more Armour and
Evasion per Valour; 40 maximum Valour by default; while you have Rage, Valour gained removes as much Rage, and while you
have Valour you cannot gain Rage; 1 Valour is lost if none was gained or consumed in the last 20 seconds.
THE 1.0 EXPORT (RECHECK3B, 11 Dec; data/snapshot-27312575 KeywordPopups Valour, RECHECK3's MECHC103 482 verdict): "Valour
grants 1% more Armour and Evasion per 1 Valour. By default, you have 40 maximum Valour. ... All Valour is lost if you
have not gained or consumed Valour in the last 20 seconds." So the idle loss is ALL of it, not 1 (poe2db's provisional
reading, an OVERCOUNT for a build that stands still 20 s+); the 40 and the 1% are confirmed. (0.5's Valour keyword was
the old Banner resource: a different mechanic.)

Modelled (every number in ONE constant below, replaced by the 11 Dec export's KeywordPopups / Mods):
- Valour sources: any line "N Valour for every / per metre travelled" (read by its words, so any carrier counts: the
  Knight's own Valour skills (Honourbound Blade, Enduring Legacy: NEWD1's content) aren't read here: FOR NEWD1).
- Valour held: the build arrives at the boss with it full (it travelled the map to get there, at 1 a metre: MEDIUM),
  and keeps it full while the fight moves it at least once every VALOUR_IDLE_S (the fight's moves:
  assumptions.fight_moves, the boss's forced moves + the user's 2 in 3 dodged; each move a dodge roll of its metres).
  Fewer moves (RECHECK3B, the 1.0 keyword): ALL of it is lost 20 s after a move, and the next move gains back only its
  metres x the per-metre rate (capped at the maximum), held for 20 s: on average min(max, rate x metres) x 20 / gap
  (the steady state; the arrival's full first 20 s left out, the lower reading; walking between rolls not counted,
  LOW). No moves at all: full for 20 s, then none, over the fight's first minute (x 1/3, LOW).
- Its effect: Armour MORE and Evasion MORE, 1% per Valour held (PoB raw mods tagged "Valour").
- Rage: while you have Valour you cannot gain Rage, so a Valour build holds 0 Rage (an OVERCOUNT before: the Rage model
  read every Rage source). conditions.rage_held is MECHCB1's (charges / resources): blocks_rage() is the hook it calls
  (FOR MECHCB1 in MECHC103's report).
- The Knight-errant's "Alternating every 5 seconds" lines: a row only (the defence headline takes the always-on part,
  the lower reading; the average is the row), since which effects alternate with which isn't settled by the note
  (UNVERIFIED until the 1.0 item text).
Caveats checked (by meaning: Valour in the 1.0 notes (lines 479-482 only, grep_notes --history Valour: 0.3.0 removed
banner Valour; 1.0 the newest), poe2db's Valour page): the fight's move rate, the arrival state, the idle loss, maximum
Valour modifiers ("+N to maximum Valour", read). GAPS: Valour consumed by a skill (the Knight's; NEWD1), a maximum
Valour "increased" line (none seen in the notes: UNVERIFIED).
"""
from __future__ import annotations

import math
import re

VALOUR_MAX_BASE = 40.0  # (KeywordPopups Valour, 1.0 export 27312575: "By default, you have 40 maximum Valour")
VALOUR_EFFECT_CAP = 40.0  # (1.0.0 line 482: "up to a maximum of 40%"; AUDIT66 A66-6 (a))
VALOUR_MORE_PER = 1.0  # (KeywordPopups Valour, 1.0 export; 1.0.0 line 482) % more Armour and Evasion per Valour
VALOUR_IDLE_S = 20.0  # (KeywordPopups Valour, 1.0 export) ALL Valour lost with no gain / consumption in this many s
VALOUR_TAG = "Valour"
VALOUR_GAIN = re.compile(r"\b(\d+(?:\.\d+)?) Valour (?:for every|per|each) (?:(\d+(?:\.\d+)?) )?met(?:re|er)s? travell?ed",
                         re.I)
# (R10 NEWD2, the manager's grant 10 Dec 00:10: Valour from EVERY source, not only "per metre travelled") the Knight's
# Honourbound (RESEARCH103 R103-3, GGG's card): "Gain 4 Valour every 2 seconds while a Rare or Unique monster is in your
# Presence", "Gain 4 Valour per 10 Glory consumed"; its Honourbound Blade "Count as having maximum Valour while
# Honourbound", "While Honourbound, Strikes Consume 5 Valour to Trigger Waves of Justice". Any "Gain N Valour" line is a
# source (VALOUR_ANY: by meaning, so a new 1.0 carrier counts too). (checked: Valour in the 1.0 notes (lines 479-482,
# the Knight-errant, per metre), research/ascendancies-1-0-official-r103.md (Honourbound), builder/data/tool_uniques.json
# and builder/preview/*.json (the Knight-errant, knight.json); grep_notes --history Valour: 0.3.0 removed Banner Valour)
VALOUR_TIMED = re.compile(r"^gain (\d+(?:\.\d+)?) valour every (\d+(?:\.\d+)?) seconds? while an? rare or unique "
                          r"(?:monster|enemy|target) is in your presence$", re.I)
VALOUR_ON_GLORY = re.compile(r"^gain (\d+(?:\.\d+)?) valour per (\d+(?:\.\d+)?) glory consumed$", re.I)
VALOUR_ANY = re.compile(r"\b(?:gain|grants?) (\d+(?:\.\d+)?) valour\b", re.I)
HONOURBOUND = re.compile(r"^grants skill: honourbound blade$|count as having maximum valour while honourbound", re.I)
HONOURBOUND_SPEND = 5.0  # (Honourbound Blade, GGG's L15 card) Valour a Strike consumes while Honourbound
VALOUR_MAX_ADD = re.compile(r"^\+?(\d+(?:\.\d+)?) to maximum Valour$", re.I)
VALOUR_ALTERNATING = re.compile(r"\bAlternating every (\d+(?:\.\d+)?) seconds?\b", re.I)


def valour_per_metre(lines: list[str]) -> float:
    """Valour gained per metre travelled from the build's lines (0 without a source)."""
    total = 0.0
    for t in lines or ():
        if m := VALOUR_GAIN.search(str(t)):
            total += float(m.group(1)) / (float(m.group(2)) if m.group(2) else 1.0)
    return total


def maximum_valour(lines: list[str]) -> float:
    return VALOUR_MAX_BASE + sum(float(m.group(1)) for t in lines or () if (m := VALOUR_MAX_ADD.match(str(t).strip())))


def has_valour(lines: list[str]) -> bool:
    """(R10 NEWD2) The build gains Valour from any source: per metre travelled, Honourbound's timed and Glory lines, any
    "Gain N Valour" line (VALOUR_ANY)."""
    return valour_per_metre(lines) > 0 or any(VALOUR_ANY.search(str(t)) for t in lines or ())


def valour_timed(lines: list[str], in_presence: bool = True) -> float:
    """Valour a second from "Gain N Valour every M seconds while a Rare or Unique monster is in your Presence" lines
    (0 with the boss outside your Presence)."""
    if not in_presence:
        return 0.0
    return sum(float(m.group(1)) / float(m.group(2)) for t in lines or ()
               if (m := VALOUR_TIMED.match(str(t).strip())) and float(m.group(2)) > 0)


def valour_per_glory(lines: list[str]) -> float:
    return sum(float(m.group(1)) / float(m.group(2)) for t in lines or ()
               if (m := VALOUR_ON_GLORY.match(str(t).strip())) and float(m.group(2)) > 0)


def blocks_rage(lines: list[str], in_presence: bool = True, glory_consumed: float = 0.0) -> bool:
    """True when the build has Valour (1.0: "while you have Valour you cannot gain Rage"): Rage held reads 0. The 0.5
    rules (POE2_RULES=0.5) have no Valour: False. (R10 NEWD2) Every Valour source counts (has_valour): a Knight with
    Honourbound holds no Rage (an OVERCOUNT before, for Rage Knights). (AUDIT69 A67-68 (b)) Only when Valour is held:
    a build whose only sources are Honourbound's timed / Glory lines holds none with the boss outside its Presence and
    no Glory consumed (a caller that doesn't say: inside, as conditions.rage_held today)."""
    from builder import rules10

    if not rules10.on() or not has_valour(lines):
        return False
    if valour_per_metre(lines) > 0 or any(VALOUR_ANY.search(str(t)) and not VALOUR_TIMED.match(str(t).strip())
                                          and not VALOUR_ON_GLORY.match(str(t).strip()) for t in lines or ()):
        return True
    return valour_timed(lines, in_presence) + valour_per_glory(lines) * max(0.0, glory_consumed) > 0


def honourbound_cycle(lines: list[str], strikes: float = 0.0, glory_consumed: float = 0.0,
                      in_presence: bool = True) -> tuple[float, float, float, float]:
    """(R10 NEWD2; AUDIT69 A67-68 (a): the ONE place the Honourbound cycle is read, for the defence here and for
    knight.knight_model's Waves of Justice / Oathsworn) (Valour a second, maximum Valour, seconds to fill, seconds
    Honourbound): Valour from a Rare / Unique in your Presence and from Glory consumed (`glory_consumed` a second: the
    caller's, the same in both: knight.glory_consumed); none while Honourbound; its Strikes spend 5 each (no Strike, or no
    Honourbound: held the rest of the fight, inf)."""
    most = maximum_valour(lines)
    gain = valour_timed(lines, in_presence) + valour_per_glory(lines) * max(0.0, glory_consumed)
    if gain <= 0:
        return 0.0, most, math.inf, 0.0
    bound = any(HONOURBOUND.search(str(t).strip()) for t in lines or ())
    hold = most / HONOURBOUND_SPEND / strikes if bound and strikes > 0 else math.inf
    return gain, most, most / gain, hold


def honourbound_held(lines: list[str], strikes: float = 0.0, glory_consumed: float = 0.0,
                     in_presence: bool = True) -> tuple[float, str]:
    """(R10 NEWD2) (Valour held on average, how) from the timed / Glory sources (Honourbound's), through
    honourbound_cycle: Valour fills at its rate to the maximum (half on average while filling); with Honourbound it then
    counts as maximum until the build's Strikes have spent it; without Strikes or Honourbound it stays full. (0, how)
    with no rate."""
    gain, most, fill, hold = honourbound_cycle(lines, strikes, glory_consumed, in_presence)
    if gain <= 0:
        return 0.0, ("Valour from a Rare or Unique in your Presence / Glory consumed: the boss outside your Presence and "
                     "no Glory consumed read: none")
    bound = any(HONOURBOUND.search(str(t).strip()) for t in lines or ())
    if not math.isfinite(hold):
        return most, (f"{gain:.2f} Valour a second fills {most:g} in {fill:.0f} s, then "
                      + ("Honourbound (counted as maximum Valour) with no Strike to spend it" if bound else "held full")
                      + f": {most:g} held (the fight's first {fill:.0f} s below it: a row, LOW)")
    held = (most / 2 * fill + most * hold) / (fill + hold)
    return held, (f"{gain:.2f} Valour a second fills {most:g} in {fill:.1f} s (half on average), then Honourbound counts "
                  f"as maximum while {most / HONOURBOUND_SPEND:g} Strikes at {strikes:.2f}/s spend it ({hold:.1f} s): "
                  f"{held:.1f} held on average (LOW: when Honourbound ends is unpublished)")


def valour_held(lines: list[str], moves: float, strikes: float = 0.0, glory_consumed: float = 0.0,
                in_presence: bool = True, metres: float | None = None) -> tuple[float, str]:
    """(Valour held on average, how). `moves`: the fight's moves a second (assumptions.fight_moves); `metres` each
    move's dodge roll (fight_moves' roll; unread: models.DODGE_ROLL_METRES). (R10 NEWD2) With no per-metre source, the
    timed / Glory sources (honourbound_held: `strikes` the main skill's Strikes a second, `glory_consumed` a second,
    `in_presence` the boss in your Presence)."""
    per = valour_per_metre(lines)
    if per <= 0:
        if has_valour(lines):
            return honourbound_held(lines, strikes, glory_consumed, in_presence)
        return 0.0, ""
    most = maximum_valour(lines)
    gap = 1.0 / moves if moves > 0 else 0.0
    if 0 < gap <= VALOUR_IDLE_S:
        return most, (f"{most:g} Valour held: arriving full (the map travelled at {per:g} a metre, MEDIUM) and moved "
                      f"every {gap:.1f} s by the fight (under the {VALOUR_IDLE_S:g} s idle loss)")
    if gap > VALOUR_IDLE_S:
        # (RECHECK3B, the 1.0 keyword) all lost VALOUR_IDLE_S after a move; the next move's roll gains rate x metres
        if metres is None:
            from builder.search import models
            metres = models.DODGE_ROLL_METRES
        regained = min(most, per * max(metres, 0.0))
        held = regained * VALOUR_IDLE_S / gap
        return held, (f"{held:.1f} Valour held on average: a move every {gap:.0f} s, past the {VALOUR_IDLE_S:g} s after "
                      f"which ALL Valour is lost (the 1.0 Valour keyword); each move's {metres:g} m roll gains back "
                      f"{regained:g} at {per:g} a metre, held {VALOUR_IDLE_S:g} s of every {gap:.0f} s (walking between "
                      "rolls not counted, LOW)")
    held = most * VALOUR_IDLE_S / 60.0
    return held, (f"{held:.1f} Valour held: arriving full, no moves read in the fight, ALL of it lost {VALOUR_IDLE_S:g} s "
                  f"in (the 1.0 Valour keyword): {most:g} for {VALOUR_IDLE_S:g} s of the fight's first minute (LOW)")


def valour_model(lines: list[str], moves: float, strikes: float = 0.0, glory_consumed: float = 0.0,
                 in_presence: bool = True, metres: float | None = None) -> tuple[list[dict], list[dict]]:
    """(PoB mods, rows): Armour / Evasion MORE per Valour held (the note above); ([], []) without a Valour source or
    under the 0.5 rules."""
    from builder import rules10
    from builder.search import models

    if not rules10.on():
        return [], []
    held, how = valour_held(lines, moves, strikes, glory_consumed, in_presence, metres)
    if not how:
        return [], []
    raised = VALOUR_MORE_PER * held
    # (AUDIT66 A66-6 (a)) "1% more Armour and Evasion up to a maximum of 40%": the 40% read as a cap on the effect too
    # (the lower reading, a defence: the headline); "+N to maximum Valour" raising it past 40% is a row (UNVERIFIED)
    more = min(raised, VALOUR_EFFECT_CAP)
    mods = [models.raw_mod("Armour", "MORE", more, tag=VALOUR_TAG),
            models.raw_mod("Evasion", "MORE", more, tag=VALOUR_TAG)] if more > 0 else []
    rows = [{"label": "Valour: more Armour and Evasion; no Rage*",
             "value": f"{more:g}% more Armour and Evasion; Rage held 0",
             "basis": (how + f"; {VALOUR_MORE_PER:g}% more Armour and Evasion per Valour (poe2db 1.0, provisional; "
                       "1.0.0 line 482), and while you have Valour you cannot gain Rage (poe2db's Valour keyword): the "
                       "build's Rage sources give nothing. Row: standing still 20 s+ at a time loses ALL Valour (the 1.0 "
                       "keyword), rebuilt at its per-metre rate"
                       + (f". Effect capped at {VALOUR_EFFECT_CAP:g}% (\"up to a maximum of 40%\", the lower reading); with "
                          f"the raised maximum uncapped (the other reading): {raised:g}%" if raised > more else "")),
             "confidence": "MEDIUM (the 1.0 Valour keyword; the fight's moves LOW)", "play": "Keep moving: a dodge "
                       "roll or a step every 20 s keeps Valour full; standing still 20 s loses all of it"}]
    alternating = [str(t).strip() for t in lines or () if VALOUR_ALTERNATING.search(str(t))]
    if alternating:
        rows.append({"label": "Alternating defences (Knight-errant)*", "value": "0 in the headline",
                     "basis": ("\"" + "; ".join(alternating) + "\": the effects alternate, so none holds all fight; the "
                               "defence headline takes the always-on part (the lower reading). Row: each effect for its "
                               "share of the time (which effects pair is UNVERIFIED until the 1.0 item text)"),
                     "confidence": "UNVERIFIED (the 1.0 wording) (RE-CHECK at 1.0)", "play": ""})
    return mods, rows
