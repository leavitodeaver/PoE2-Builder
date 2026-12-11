"""TREAD1's models for 1.0 tree lines no model read (part A-ascendancy of scratch/manager/r10/tree10read/CLAIMS.tsv).
Every number '1.0 PREVIEW (GGG 73854d1)': RE-CHECK at the 11 Dec game data (scratch/manager/r10/recheck/TREAD1.md).

Price of Power (the Lich's notable 2516 on GGG's 1.0.0 preview tree): "Spells which do not already consume Power Charges
consume a Power Charge if able to deal 40% more Damage". No flat rate (CLAUDE.md): the share of the main Spell's casts
that find a Power Charge is the build's own Power Charge gains a second (conditions._charge_rate over its lines, as
Steward of Kulemak's Abyssal Apparition reads them, models.abyssal_apparition_model) over its casts a second, at most
1; those casts deal 40% more (hits and the ailments they make: a "more Damage" on the skill). The main Spell becomes a
Power Charge consumer at its casts in the charge model (conditions.py, as Steward of Kulemak's), so per-charge bonuses
see the charges it spends. Not counted: a Spell that already consumes Power Charges (its own text: no change); other
Power Charge spenders taking charges first (the upper reading, named); with Steward of Kulemak too, whether one charge
serves both is UNVERIFIED (each counted at the same share: an OVERCOUNT risk, named in the note).
"""

from __future__ import annotations

import re

from builder.search.models import Skill, number, raw_mod

LABEL = "1.0 PREVIEW (GGG 73854d1)"
PRICE_OF_POWER = re.compile(r"^Spells which do not already consume Power Charges consume a Power Charge if able to deal "
                            r"(\d+(?:\.\d+)?)% more Damage$", re.I)
PRICE_OF_POWER_ENTRY = "tree10a-model-price-of-power"


def price_of_power_more(texts: list[str]) -> float:
    """The line's "N% more Damage" (summed if more than one), 0 without it."""
    return sum(float(m.group(1)) for t in texts or () if (m := PRICE_OF_POWER.match(str(t).strip())))


def price_of_power_model(texts: list[str], main: Skill | None, main_types: set[str], stats: dict, gains: float,
                         gains_how: str, forbidden: set[str] = frozenset(),
                         steward: bool = False) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Price of Power on the main Spell: `gains` the build's Power Charges a second."""
    more = price_of_power_more(texts)
    if more <= 0 or PRICE_OF_POWER_ENTRY in forbidden:
        return [], []
    label = "Price of Power: Spells consume a Power Charge for more Damage*"
    why = None
    if main is None or not main.spell:
        why = "the main skill isn't a Spell"
    elif "SkillConsumesPowerChargesOnUse" in main_types:
        why = "the main Spell already consumes Power Charges (the line's own exclusion)"
    if why:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": PRICE_OF_POWER_ENTRY,
                     "basis": f"{why}: no change ({LABEL})"}]
    casts = number(stats.get("Speed"))
    gains = max(number(gains), 0.0)
    if casts <= 0 or gains <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": PRICE_OF_POWER_ENTRY,
                     "basis": (("no Power Charge source in the build: no cast finds one (no flat rate)" if casts > 0
                                else "no cast rate read from PoB") + f" ({LABEL})"),
                     "play": "Price of Power needs Power Charges: each Spell cast that finds one deals 40% more."}]
    share = min(1.0, gains / casts)
    value = more * share
    return [raw_mod("Damage", "MORE", value, main.name)], [{
        "label": label, "value": f"x{1 + value / 100:.3f}", "confidence": "MEDIUM-LOW", "entry": PRICE_OF_POWER_ENTRY,
        "basis": (f"{gains:.2f} Power Charges a second ({gains_how or 'the build lines'}) over {casts:.2f} casts a second "
                  f"of {main.name}: {share:.0%} of casts find one and deal {more:g}% more (hits and their ailments). "
                  "The main Spell is a Power Charge consumer in the charge model, so charges held drop. Other Power "
                  "Charge spenders not taken off first (the upper reading)"
                  + ("; with Steward of Kulemak too, whether one charge serves both is UNVERIFIED (each at this share: "
                     "an OVERCOUNT risk)" if steward else "") + f". {LABEL}"),
        "play": (f"Price of Power: keep Power Charges coming; {share:.0%} of {main.name} casts here find one "
                 f"(x{1 + more / 100:.2f} each). Without Power Charges: none.")}]
