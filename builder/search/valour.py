"""Valour (1.0; MECHC103, R10 row 1.0.0 line 482, The Knight-errant). MECH-C1's module.

1.0.0 lines 479-482: The Knight-errant "No longer grant Iron Reflexes. It now grants 1 Valour for every metre travelled.
Valour takes the place of Rage and grants 1% more Armour and Evasion up to a maximum of 40%. It also now has Alternating
every 5 seconds: 100% increased Armour, 100% increased Evasion Rating, and +30-50 to Stun and Ailment Threshold."
The Valour keyword (poe2db 1.0, 8 Dec 2026, provisional; https://poe2db.tw/us/Valour, versioned 1.0.0): 1% more Armour and
Evasion per Valour; 40 maximum Valour by default; while you have Rage, Valour gained removes as much Rage, and while you
have Valour you cannot gain Rage; 1 Valour is lost if none was gained or consumed in the last 20 seconds.

Modelled (every number in ONE constant below, replaced by the 11 Dec export's KeywordPopups / Mods):
- Valour sources: any line "N Valour for every / per metre travelled" (read by its words, so any carrier counts: the
  Knight's own Valour skills (Honourbound Blade, Enduring Legacy: NEWD1's content) aren't read here: FOR NEWD1).
- Valour held: the build arrives at the boss with it full (it travelled the map to get there, at 1 a metre, and loses
  only 1 per 20 s idle: MEDIUM), and keeps it full while the fight moves it at least once every VALOUR_IDLE_S (the
  fight's moves: assumptions.fight_moves, the boss's forced moves + the user's 2 in 3 dodged; each move a dodge roll of
  a few metres). Fewer moves: it loses 1 for each idle 20 s past the first (the lower reading, LOW: the keyword's
  "1 is lost" read as 1 per 20 s idle), refilled at the next move. No moves at all: the arrival's full count less the
  idle loss over the fight's first minute (row).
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

import re

VALOUR_MAX_BASE = 40.0  # (poe2db 1.0, 8 Dec 2026, provisional) maximum Valour by default
VALOUR_EFFECT_CAP = 40.0  # (1.0.0 line 482: "up to a maximum of 40%"; AUDIT66 A66-6 (a))
VALOUR_MORE_PER = 1.0  # (poe2db 1.0, 8 Dec 2026, provisional; 1.0.0 line 482) % more Armour and Evasion per Valour
VALOUR_IDLE_S = 20.0  # (poe2db 1.0, 8 Dec 2026, provisional) 1 Valour lost with no gain / consumption in this many s
VALOUR_TAG = "Valour"
VALOUR_GAIN = re.compile(r"\b(\d+(?:\.\d+)?) Valour (?:for every|per|each) (?:(\d+(?:\.\d+)?) )?met(?:re|er)s? travell?ed",
                         re.I)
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


def blocks_rage(lines: list[str]) -> bool:
    """True when the build has Valour (1.0: "while you have Valour you cannot gain Rage"): Rage held reads 0. The 0.5
    rules (POE2_RULES=0.5) have no Valour: False."""
    from builder import rules10

    return rules10.on() and valour_per_metre(lines) > 0


def valour_held(lines: list[str], moves: float) -> tuple[float, str]:
    """(Valour held on average, how). `moves`: the fight's moves a second (assumptions.fight_moves)."""
    per = valour_per_metre(lines)
    if per <= 0:
        return 0.0, ""
    most = maximum_valour(lines)
    gap = 1.0 / moves if moves > 0 else 0.0
    if 0 < gap <= VALOUR_IDLE_S:
        return most, (f"{most:g} Valour held: arriving full (the map travelled at {per:g} a metre, MEDIUM) and moved "
                      f"every {gap:.1f} s by the fight (under the {VALOUR_IDLE_S:g} s idle loss)")
    if gap > VALOUR_IDLE_S:
        # (1 lost at 20 s idle, another each 20 s after, refilled at the next move: the average loss over one gap)
        drops = [k * VALOUR_IDLE_S for k in range(1, int(gap // VALOUR_IDLE_S) + 1)]
        held = max(most - sum(gap - at for at in drops) / gap, 0.0)
        return held, (f"{held:.1f} Valour held on average: a move every {gap:.0f} s, past the {VALOUR_IDLE_S:g} s idle "
                      f"loss (1 per {VALOUR_IDLE_S:g} s idle, LOW), refilled at each move")
    held = max(most - sum(60.0 - k * VALOUR_IDLE_S for k in (1, 2, 3)) / 60.0, 0.0)
    return held, (f"{held:.1f} Valour held: arriving full, no moves read in the fight, losing 1 per {VALOUR_IDLE_S:g} s "
                  f"idle over its first minute (LOW)")


def valour_model(lines: list[str], moves: float) -> tuple[list[dict], list[dict]]:
    """(PoB mods, rows): Armour / Evasion MORE per Valour held (the note above); ([], []) without a Valour source or
    under the 0.5 rules."""
    from builder import rules10
    from builder.search import models

    if not rules10.on():
        return [], []
    held, how = valour_held(lines, moves)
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
                       "build's Rage sources give nothing. Row: standing still 20 s+ at a time loses 1 Valour per 20 s"
                       + (f". Effect capped at {VALOUR_EFFECT_CAP:g}% (\"up to a maximum of 40%\", the lower reading); with "
                          f"the raised maximum uncapped (the other reading): {raised:g}%" if raised > more else "")),
             "confidence": "MEDIUM (1.0 preview numbers, provisional) (RE-CHECK at 1.0)", "play": "Keep moving: a dodge roll or a step "
                       "every 20 s keeps Valour full"}]
    alternating = [str(t).strip() for t in lines or () if VALOUR_ALTERNATING.search(str(t))]
    if alternating:
        rows.append({"label": "Alternating defences (Knight-errant)*", "value": "0 in the headline",
                     "basis": ("\"" + "; ".join(alternating) + "\": the effects alternate, so none holds all fight; the "
                               "defence headline takes the always-on part (the lower reading). Row: each effect for its "
                               "share of the time (which effects pair is UNVERIFIED until the 1.0 item text)"),
                     "confidence": "UNVERIFIED (the 1.0 wording) (RE-CHECK at 1.0)", "play": ""})
    return mods, rows
