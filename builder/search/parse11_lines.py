"""PARSE11 (16 Dec 2026): the unread 1.0 unique DOWNSIDES (scratch/parse9/unread_10.tsv), each from the build's own rates.

Readers searched first (git grep of builder / engine / ledger on parse-3 and the mech-r1 gem-10 items-17 roles-1
pbexport-8 origin/main tips) and every line screened on real PoB 1.0 with no model (scratch/parse11/probe_down.py,
POE2T31119): nothing read them."""
from __future__ import annotations

import re

# --- Hiltless: "Take Physical Damage equal to 8% of your maximum Life when you use an Attack" ----------------------------
# Mod UniqueTakeDamageEqualToPercentMaxLifeAsBloodLossOnAttack1 (overlay game-27404403 ModItemExclusive 2584), two lines
# on one stat (statOrder 11017 / 11017.1): the self hit, and "Physical damage taken this way causes Blood Loss". Carriers:
# Hiltless (1.0 two-hand sword, builder/preview/uniques.json; checked: the overlay's ModItemExclusive / ModItem texts and
# the tool's unique lists for "of your maximum Life when you use an Attack": that one mod, that one unique; poe2db
# not checked: UNVERIFIED second source). PoB parses
# nothing (POE2T31119: no stat, note or condition moved). An OVERCOUNT of sustain while unread.
# The model: every Attack use takes N% of maximum Life, a second = Attack uses a second x N% x Life, from the build's own
# uses (Assumptions.skill_uses_typed: the main skill at its share of the fight, the other enabled Attack skills at
# conditions.skill_use_rate; no Attack used: 0). Given to PoB as a Physical degen (Hand of Weeping Black's route,
# parse6_lines.weeping_zombies), so the defences, the net recovery and the cost cap's Life pool all carry it.
# READINGS (UNVERIFIED, labelled): the self hit is taken whole (no Armour or damage-taken modifier: it is no enemy Hit;
# PoB's Physical damage-over-time taken multiplier is divided back out); a triggered Attack is not "used" (Event
# Horizon's reading, chaos_skill_uses). Blood Loss (KeywordPopups 445: "All Physical damage over time taken by a target
# ... is accumulated as Blood Loss. A target can never have more Blood Loss than the amount of Life it's missing"): the
# second line makes this damage count too; it feeds Hiltless's own "per 10 Blood Loss on you" line (mech-r1's Blood-Soaked
# area, named there as not read), not the Life budget.
ATTACK_SELF_HIT = re.compile(r"^Take Physical Damage equal to (\d+(?:\.\d+)?)% of your maximum Life when you use an Attack$",
                             re.I)
SELF_HIT_BLOOD_LOSS = re.compile(r"^Physical damage taken this way causes Blood Loss$", re.I)
ATTACK_SELF_HIT_LABEL = "The damage you take on each Attack*"


def attack_self_hit(texts: list[str], uses: float, life: float, how: str) -> tuple[float, list[dict]]:
    """(Life lost a second, notes) for the "Take Physical Damage equal to N% of your maximum Life when you use an Attack"
    lines among `texts`, at `uses` Attack uses a second (`how` says where they come from) and `life` maximum Life."""
    pct = sum(float(m.group(1)) for t in texts if (m := ATTACK_SELF_HIT.match(t.strip())))
    if pct <= 0:
        return 0.0, []
    each = pct / 100 * max(life, 0.0)
    lost = max(uses, 0.0) * each
    blood = any(SELF_HIT_BLOOD_LOSS.match(t.strip()) for t in texts)
    return lost, [{
        "label": ATTACK_SELF_HIT_LABEL, "value": f"{lost:,.0f} Life a second", "confidence": "MEDIUM",
        "basis": (f"each Attack use takes {pct:g}% of your {life:,.0f} maximum Life ({each:,.0f}) as Physical damage: "
                  f"{how}; given to PoB as a Physical degen, so your recovery and the cost cap pay it. READING "
                  "(UNVERIFIED): taken whole, no Armour (it is no enemy Hit); triggered Attacks not counted"
                  + ("; it causes Blood Loss on you (for Blood Loss lines such as Hiltless's 'per 10 Blood Loss on you', "
                     "not counted here)" if blood
                     else "")
                  + (". No Attack used: 0" if uses <= 0 else "")),
        "play": "Every Attack hurts you: keep Life recovery (regeneration, leech) above your Attack rate's cost."}]


# --- Zerphi's Serape: "Lose 1% of Life per second while you have a Soul", "(2-4)% increased Life Regeneration Rate per Soul"
# Mods UniqueLifeLossPercentWhileSoulEater1 "Lose 1% of maximum Life per second while you have a Soul" (overlay
# ModItemExclusive 2378) and the per-Soul regeneration line (the tool's 1.0 text, from the 1.0.0 patch note line 365).
# PoB parses neither ("while you have a Soul" / "per Soul" left over; POE2T31119 moved nothing). Carriers: Zerphi's Serape
# (checked: the overlay's ModItemExclusive / ModItem texts for "while you have a Soul" / "per Soul": these mods only; poe2db not checked: UNVERIFIED second source).
# Read from the existing Soul Eater model (Assumptions.soul_eater: the build's own hits, add kills in its Presence and
# the souls carried in from the map, simulated over the fight): the loss at the share of the fight holding at least one
# Soul (soul_eater_average's `held`), the regeneration at the average souls (one "increased" line, linear in souls). Both
# in the headline by the carried-in reading the souls themselves use (bank.CARRY_IN), the other reading a row.
SOUL_LIFE_LOSS = re.compile(r"^Lose (\d+(?:\.\d+)?)% of (?:maximum )?Life per second while you have a Soul$", re.I)
SOUL_REGEN_PER = re.compile(r"^(\d+(?:\.\d+)?)% increased Life Regeneration Rate per Soul$", re.I)
SOUL_LIFE_LABEL = "Zerphi's Serape: Life lost / regenerated with your Souls*"


def soul_life(texts: list[str], souls: float, held: float, row_souls: float = 0.0,
              row_held: float = 0.0) -> tuple[list[tuple[str, float]], list[dict]]:
    """([(line written at magnitude 1, scale)], notes) for the per-Soul Life lines among `texts`: `souls` the average
    Souls over the fight and `held` the share of it with at least one (Assumptions.soul_eater, the headline's reading);
    `row_souls` / `row_held` the other reading (a row)."""
    loss = sum(float(m.group(1)) for t in texts if (m := SOUL_LIFE_LOSS.match(t.strip())))
    regen = sum(float(m.group(1)) for t in texts if (m := SOUL_REGEN_PER.match(t.strip())))
    if loss <= 0 and regen <= 0:
        return [], []
    lines = ([("Lose 1% of Life per second", loss * held)] if loss > 0 and held > 0 else []) \
        + ([("1% increased Life Regeneration Rate", regen * souls)] if regen > 0 and souls > 0 else [])
    parts = ([f"lose {loss:g}% of maximum Life a second while you hold a Soul, {held:.0%} of the fight: "
              f"{loss * held:.2f}% a second"] if loss > 0 else []) \
        + ([f"{regen:g}% increased Life Regeneration Rate per Soul x {souls:.1f} average Souls = {regen * souls:.1f}%"]
           if regen > 0 else [])
    return lines, [{
        "label": SOUL_LIFE_LABEL, "value": "; ".join(parts), "confidence": "MEDIUM",
        "basis": ("from the Soul Eater model's souls (your hits, the adds you kill in your Presence, the souls carried "
                  "in from the map; its own note): " + "; ".join(parts)
                  + f". Row, the other carry-in reading: {row_held:.0%} holding a Soul, {row_souls:.1f} average"
                  + (". No Soul held: no loss" if held <= 0 else "")),
        "play": "The Life loss runs while you hold any Soul: bring Life regeneration to cover it."}]
