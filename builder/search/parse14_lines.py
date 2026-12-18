"""PARSE14's item lines (the 1.0 item-lines lane, MECHR18's routed rows, scratch/mechr18/unread_stats.tsv).

The Thaumic Draw (1.0 Volant Quiver unique; tool_uniques.json, from the 11 Dec trade listings and THE USER's uniques
page data, game build 27312575) grants Archmage and Mana Tempest and carries
"Benefits granted by Archmage also apply to Attacks" (archmage_affects_attacks) and
"Benefits granted by Mana Tempest also apply to Attacks" (mana_tempest_affects_attacks). PoB 1.0 reads neither: its
Archmage statMap (Data/Skills/act_int.lua 163, ArchmagePlayer) puts DamageGainAsLightning on SkillType Spell only, and
the tool's Mana Tempest line (ledger coverage-batch1 `uptime: mana_tempest`) is "... with Spells" (checked: git grep
of "also apply to Attacks" / "archmage_affects" / "mana_tempest_affects" over builder/, engine/, ledger/ of mech-r1,
gem-10, parse-3, fixup-2, items-17, roles-1: no hit; PoB's ModCache: neither line; MECHR18 rows 1173 / 1536). Before, an
Attack build with the quiver got nothing from either granted skill: an UNDERCOUNT.

- Mana Tempest: its uptime-scaled line ("Gain N% of Damage as Extra Lightning Damage with Spells", from the build's own
  Mana, regeneration and spend, models.mana_tempest_uptime) gets an "... with Attacks" twin at the same uptime
  (attack_twins, read in models.gem_stat_model).
- Archmage: PoB's own size, 4% of Damage gained as Lightning per 100 maximum Mana (ArchmagePlayer constantStats
  archmage_all_damage_%_to_gain_as_lightning_to_grant_to_non_channelling_spells_per_100_max_mana 4; poe2db Archmage:
  "Non-Channelling Spells Gain 4% of Damage as Lightning per 100 maximum Mana"), on Attacks too, while Archmage is
  active (archmage_attack_lines). Its added Mana cost is a cost, not a benefit, so Attacks are read as not paying it
  (READING, UNVERIFIED: no source says either way; if they pay it, the Attack's Mana sustain is overstated).
  Like PoB's own mod, a Channelling Attack is left out (the game's stat names non-Channelling Spells).
"""
from __future__ import annotations

import re

THAUMIC_TEMPEST = re.compile(r"^Benefits granted by Mana Tempest also apply to Attacks$", re.I)
THAUMIC_ARCHMAGE = re.compile(r"^Benefits granted by Archmage also apply to Attacks$", re.I)
ARCHMAGE = "Archmage"
ARCHMAGE_STAT = "archmage_all_damage_%_to_gain_as_lightning_to_grant_to_non_channelling_spells_per_100_max_mana"
ARCHMAGE_PER_100 = 4.0  # (PoB 1.0 ArchmagePlayer constantStats; the granted gem has no quality)
WITH_SPELLS = re.compile(r" with Spells$")
ENTRY = "parse14-model-thaumic-draw"


def _plain(text: str) -> str:
    return re.sub(r"\{[^}]*\}", "", text or "").strip()


def has(pattern: re.Pattern, texts: list[str] | None) -> bool:
    return any(pattern.match(_plain(t)) for t in texts or ())


def attack_twins(uptime: str | None, text: str, texts: list[str] | None) -> list[str]:
    """The "... with Attacks" twins of a Mana Tempest uptime line `text` when the build has The Thaumic Draw's line."""
    if uptime != "mana_tempest" or not WITH_SPELLS.search(text) or not has(THAUMIC_TEMPEST, texts):
        return []
    return [WITH_SPELLS.sub(" with Attacks", text)]


def archmage_attack_lines(texts: list[str] | None, skills: list, channelling: bool = False) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Archmage's Lightning gain on Attacks (the module note) while an active Archmage is in `skills`."""
    from builder.search import models

    if not has(THAUMIC_ARCHMAGE, texts):
        return [], []
    archmage = next((s for s in skills if getattr(s, "name", None) == ARCHMAGE), None)
    if archmage is None:
        return [], [{"label": "Archmage's benefits on Attacks*", "value": "0", "confidence": "HIGH", "entry": ENTRY,
                     "basis": "The Thaumic Draw: Archmage isn't active in the build (its Spirit not spent on it), so 0"}]
    per = models.number(archmage.level_stats.get(ARCHMAGE_STAT)) or ARCHMAGE_PER_100
    note = {"label": "Archmage's benefits on Attacks*", "value": f"{per:g}% of Damage as Lightning per 100 Mana",
            "confidence": "MEDIUM", "entry": ENTRY,
            "basis": (f"The Thaumic Draw's 'Benefits granted by Archmage also apply to Attacks': PoB gives Archmage's "
                      f"{per:g}% of Damage gained as Lightning per 100 maximum Mana to non-Channelling Spells only; "
                      f"counted on Attacks too. Its added Mana cost read as not paid by Attacks (a cost, not a benefit: "
                      f"UNVERIFIED)")}
    if channelling:
        note.update(value="0", basis=note["basis"] + "; the main Attack Channels: left out, as PoB's own mod")
        return [], [note]
    return [models.line("Gain 1% of Damage as Extra Lightning Damage with Attacks per 100 maximum Mana", per)], [note]


# --- Ako's Answer: "Skills which create Bells have +2 to Limit" (bell_limit_+, MECHR18 row 1044) ---------------------
# 1.0 Barrier Quarterstaff unique (tool_uniques.json, the 1.0 card). Nothing read it (checked: git grep "create Bells" /
# "bell_limit" over every lane tip's builder/, engine/, ledger/; PoB's ModCache: not parsed). Read into the Tempest Bell
# model's Bell limit (models.tempest_bell_model `allowed`: the gem's base_number_of_tempest_bells_allowed, 1), so more
# Bells can stand for one Strike to hit at once (the all-Bells row; the headline counts one Bell, unchanged).
BELL_LIMIT_PLUS = re.compile(r"^Skills which create Bells have \+(\d+) to Limit$", re.I)


def bell_limit_plus(texts: list[str] | None) -> float:
    """The build's extra Bell limit (BELL_LIMIT_PLUS lines, summed)."""
    return float(sum(int(m.group(1)) for t in texts or () if (m := BELL_LIMIT_PLUS.match(_plain(t)))))
