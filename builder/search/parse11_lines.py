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
# the tool's unique lists for "of your maximum Life when you use an Attack": that one mod, that one unique). PoB parses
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
