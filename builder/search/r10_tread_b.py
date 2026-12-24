"""1.0 tree lines of TREAD2's part B that need a model of their own (R10; PLAN_R10 rule 4: a module of one's own).

Consumed a Charge "in the past 8 seconds" (1.0 PREVIEW tree, GGG 73854d1; the manager's ruling 10 Dec 23:16 (1): keep the
labelled stopgap AND model the 8 s window from the build's own charge spending, no flat rate). The lines:
- "N% increased Armour if you've consumed an Endurance Charge in the past 8 seconds" (Armour if Consumed Endurance
  Charge 23062 / 19122 / 28432, Endurance Charge Duration and Armour 11027 / 41701);
- "N% increased Critical Damage Bonus if you've consumed a Power Charge in the past 8 seconds" (3336 / 30615 / 36231,
  Well of Power 58198);
- "N% increased Skill Speed if you've consumed a Frenzy Charge in the past 8 seconds" (Combat Prowess 24753).
The ledger's stopgap entries (ledger/entries/tree10-b.yaml tread-b-*-8s) hand PoB each line as its "Recently" form, which
PoB turns on while you HOLD a spendable charge of that kind (Multiplier:Removable<Kind>Charge, limit 1; ModParser 1462):
on (x1) or off (x0). Here the line counts for the share of the fight a charge of that kind was consumed within the past
8 s, and the difference from PoB's on / off is added (as MECHC75's endurance_recent_model does for the 4 s Endurance
lines). The consumptions are the charge model's (build.charge_flow[kind]: charges consumed a second, kept ones included);
the consumers' tries are evenly spaced, each finding a charge with the share the supply allows (consumed / asked:
fight_ramp.window_share, RAMP1's reading); with no asked rate, random in time (1 - e^(-8 x consumed/s)). Nothing in the
build consumes that charge: 0, said (CLAUDE.md: no flat rate). Only the 1.0 tree carries these texts (0.5 said
"Recently", read by MECHC75's model), so no rules10 switch is needed: under 0.5 rules no build holds them.
"""
from __future__ import annotations

import math
import re
from typing import Iterable

from builder.search.models import line, number

CHARGE_8S_WINDOW = 8.0  # seconds: the lines' own "in the past 8 seconds"
CHARGE_8S = re.compile(r"^(\d+(?:\.\d+)?)% increased (Armour|Critical Damage Bonus|Skill Speed) if you've consumed an? "
                       r"(Endurance|Power|Frenzy) Charge in the past 8 seconds$", re.I)
CHARGE_8S_ENTRIES = {"Endurance": "tread-b-armour-if-consumed-endurance-8s",
                     "Power": "tread-b-crit-bonus-if-consumed-power-8s",
                     "Frenzy": "tread-b-skill-speed-if-consumed-frenzy-8s"}
STAT_NAMES = {"armour": "Armour", "critical damage bonus": "Critical Damage Bonus", "skill speed": "Skill Speed"}
REMOVABLE_FIELDS = {"Endurance": "RemovableEnduranceCharges", "Power": "RemovablePowerCharges",
                    "Frenzy": "RemovableFrenzyCharges"}


def charge_8s_lines(texts: Iterable[str]) -> list[tuple[str, float, str, str]]:
    """[(text, value, stat, charge kind)] of the build's consumed-in-the-past-8-seconds lines."""
    found = []
    for t in texts or ():
        if m := CHARGE_8S.match(str(t).strip()):
            found.append((str(t).strip(), float(m.group(1)), STAT_NAMES[m.group(2).lower()], m.group(3).title()))
    return found


def charge_8s_share(consumed: float, wanted: float = 0.0, window: float = CHARGE_8S_WINDOW,
                    consume_all: dict | None = None) -> tuple[float, str]:
    """(share of the fight a charge was consumed in the past `window` s, how) from charges consumed a second and the
    consumers' asked charges a second (0: unknown, the random reading). (MISSING7, an OVERCOUNT) `consume_all`: the skills
    that spend every charge at once, each press one event, not one a charge (missing7.consumed_share)."""
    if consume_all:
        from builder.search import missing7

        return missing7.consumed_share(consumed, wanted, consume_all, window)
    from builder.search import fight_ramp

    consumed = max(0.0, number(consumed))
    if consumed <= 0:
        return 0.0, "nothing consumes it"
    wanted = number(wanted)
    if wanted > 0:
        found = min(1.0, consumed / max(wanted, consumed))
        share = fight_ramp.window_share([fight_ramp.Events(wanted, True, chance=found)], window)
        return share, (f"{consumed:.3f} consumed/s from {wanted:.3f} tries/s evenly spaced, {found:.0%} finding a charge "
                       f"(MEDIUM)")
    return 1.0 - math.exp(-consumed * window), f"{consumed:.3f} consumed/s, random in time (MEDIUM-LOW)"


def charge_8s_model(texts: Iterable[str], flows: dict, removable: dict, wanted: dict | None = None,
                    forbidden: set[str] = frozenset(),
                    consume_all: dict | None = None) -> tuple[list[dict], list[dict]]:
    """(mods, notes): each 8 s consumed-charge line at its window share, less what PoB's stopgap reading (on while a
    spendable charge is held) already applies. `flows`: {kind: (consumed a second, how)} (build.charge_flow);
    `removable`: {kind: PoB's Removable<Kind>Charges}; `wanted`: {kind: charges asked a second}."""
    mods, notes = [], []
    for text, value, stat, kind in charge_8s_lines(texts):
        if CHARGE_8S_ENTRIES[kind] in forbidden:
            continue
        flow = flows.get(kind) or (0.0, "")
        share, how = charge_8s_share(number(flow[0]), number((wanted or {}).get(kind)),
                                     consume_all=(consume_all or {}).get(kind))
        held = number(removable.get(kind))
        pob_on = 1.0 if math.floor(held + 1e-4) >= 1 else 0.0
        delta = share - pob_on
        if abs(delta) > 1e-6:
            mods.append(line(f"1% increased {stat}", value * delta))
        source = flow[1] or f"no skill of the build consumes {kind} Charges (or none are made)"
        notes.append({
            "label": f"{text[:70]}*", "entry": CHARGE_8S_ENTRIES[kind],
            "value": f"{share:.0%} of the fight (PoB's stopgap: {pob_on:.0%})",
            "basis": (f"a {kind} Charge consumed in the past {CHARGE_8S_WINDOW:g} s {share:.0%} of the fight ({how}; "
                      f"{source}); PoB's stopgap turns it on while you hold a spendable charge ({held:.2f} held: "
                      f"{'on' if pob_on else 'off'}), corrected by {value * delta:+.1f}%"),
            "confidence": "MEDIUM (the charge model's rate; 1.0 PREVIEW wording, GGG 73854d1)",
            "play": (f"Consume a {kind} Charge at least every 8 s: without it 0, with it {value:g}% increased {stat}"
                     if share > 0 else f"Nothing in the build consumes {kind} Charges: this line is off")})
    return mods, notes


# "N% increased Attack Speed per M Dexterity, up to a maximum of C%" (1.0 PREVIEW tree, GGG 73854d1: Falcon Technique 31172,
# "1% increased Attack Speed per 20 Dexterity, up to a maximum of 12%"). PoB reads the line uncapped only ("per (%d+)
# dexterity", ModParser 1590; with the cap it is unread: probe POE2T19851), and its capped PerStat form exists for Mana
# alone (ModParser 1611-1612). Uncapped it would OVERCOUNT past M x C / N Dexterity (240 here), so the line is counted
# here from PoB's own Dexterity: min(C, N x floor(Dex / M)) % increased Attack Speed (the game's per-M rule floors, as
# PoB's PerStat does). Read once per calculation of the build (a what-if that moves Dexterity sees it at the next
# evaluation: an UNDERCOUNT for Dexterity-giving what-ifs below the cap, named).
DEX_ATTACK_SPEED = re.compile(r"^(\d+(?:\.\d+)?)% increased Attack Speed per (\d+) Dexterity, up to a maximum of "
                              r"(\d+(?:\.\d+)?)%$", re.I)
DEX_ATTACK_SPEED_ENTRY = "tread-b-model-capped-attack-speed-per-dex"


def capped_dex_attack_speed(texts: Iterable[str], dex: float, forbidden: set[str] = frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the build's capped Attack Speed per Dexterity lines at its Dexterity (above)."""
    if DEX_ATTACK_SPEED_ENTRY in forbidden:
        return [], []
    mods, notes = [], []
    for t in texts or ():
        if not (m := DEX_ATTACK_SPEED.match(str(t).strip())):
            continue
        per, step, cap = float(m.group(1)), float(m.group(2)), float(m.group(3))
        value = min(cap, per * math.floor(max(0.0, number(dex)) / step)) if step > 0 else 0.0
        if value > 0:
            mods.append(line("1% increased Attack Speed", value))
        notes.append({"label": f"{str(t).strip()[:70]}*", "entry": DEX_ATTACK_SPEED_ENTRY,
                      "value": f"{value:g}% increased Attack Speed",
                      "basis": f"{number(dex):.0f} Dexterity: {per:g}% per {step:g}, at most {cap:g}% (PoB reads none of it)",
                      "confidence": "HIGH (the line's own numbers; 1.0 PREVIEW wording)"})
    return mods, notes
