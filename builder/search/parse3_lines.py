"""PARSE3 (16 Dec 2026): 1.0 item lines PoB 0.5's parser can't read and no ledger stand-in can carry (a ranged unique
line has no `mod:` form: ledger RAW_MOD takes one number), read by small models from the build's rolled lines
(bridge.sourceLines gives each unique line at its roll). Hooked in Assumptions.models beside PARSE2's blocks."""

from __future__ import annotations

import re

from builder.search.models import raw_mod

# "N% of Evasion Rating also grants Chaos Damage reduction": 1.0 stat chaos_damage_reduction_%_from_evasion_rating
# (Stats 28080), on UniquePercentEvasionRatingAppliesToChaosDamage1 (40-50; Duskblight) (checked: every stat id holding
# "from_evasion" in game 27340507's Mods (Stat1-6), PassiveSkills, SoulCoreStats, GrantedEffectStatSets(PerLevel): this
# mod is the Chaos stat's one carrier; the 1.0 overlay's texts "also grants Chaos" the same; poe2db not checked). PoB 0.5 parses only the Elemental form, "N% of Evasion Rating also grants
# Elemental Damage reduction" (ModParser 3260: EvasionAppliesTo<Fire|Cold|Lightning>DamageTaken BASE N); CalcDefence
# 2565 reads EvasionAppliesTo<type>DamageTaken for every type of its dmgTypeList, Chaos included, adding N% of Evasion to
# the Armour that type's hits meet. So the Chaos line is EvasionAppliesToChaosDamageTaken BASE N, the same reading PoB
# gives the Elemental line (HIGH as a mapping; how the game combines it with Armour is PoB's, not re-checked here).
EVASION_CHAOS = re.compile(r"^(\d+(?:\.\d+)?)% of Evasion Rating also grants Chaos Damage reduction$", re.I)


def evasion_chaos_model(texts: list[str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for EVASION_CHAOS's lines (summed)."""
    total = sum(float(m.group(1)) for t in texts if (m := EVASION_CHAOS.match(t.strip())))
    if total <= 0:
        return [], []
    return [raw_mod("EvasionAppliesToChaosDamageTaken", "BASE", total, tag="EvasionChaos")], [{
        "label": f"{total:g}% of Evasion Rating also grants Chaos Damage reduction*",
        "value": f"{total:g}% of Evasion as Armour against Chaos hits",
        "confidence": "HIGH",
        "basis": ("given to PoB as EvasionAppliesToChaosDamageTaken, the reading PoB gives the Elemental form of the "
                  "line (its Chaos hits then meet Armour plus this share of Evasion); PoB doesn't read the Chaos line "
                  "(0 before)"),
        "play": f"without it Chaos hits meet no Evasion; with it {total:g}% of your Evasion counts as Armour against them"}]
