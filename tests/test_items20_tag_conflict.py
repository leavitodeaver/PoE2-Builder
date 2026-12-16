"""ITEMS20 (POE2T29301, ITEMS17's real-PoB run of the legality routes: 6 failures, one pair): the rare builder refused an
affix the chosen ones' tags exclude, but not an affix whose OWN tags exclude one already chosen. A wand got "additional
Power Charge" (ChanceForAdditionalPower1: weight 0 under no_physical_spell_mods) first, then "+4 to Level of all
Lightning Spell Skills" (adds no_physical_spell_mods), which legality.py's tag_conflict reads as ILLEGAL. Both ways now.
Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search.rares import Affix, AffixPools

POWER = Affix("ChanceForAdditionalPower1", "AdditionalPowerChargeChance", "Suffix", 1,
              ("50% chance when you gain a Power Charge to gain an additional Power Charge",),
              excluded_by=frozenset({"no_physical_spell_mods", "default"}))
LIGHTNING = Affix("GlobalLightningSpellGemsLevelWeaponPrefix1", "GlobalIncreaseLightningSpellSkillGemLevelWeapon",
                  "Prefix", 1, ("+1 to Level of all Lightning Spell Skills",),
                  adds=("no_fire_spell_mods", "no_cold_spell_mods", "no_chaos_spell_mods", "no_physical_spell_mods"),
                  excluded_by=frozenset({"no_lightning_spell_mods", "default"}))
MANA = Affix("ManaRegeneration1", "ManaRegeneration", "Suffix", 1, ("22% increased Mana Regeneration Rate",))


def pools() -> AffixPools:
    p = AffixPools.__new__(AffixPools)
    p.top_cap = None
    return p


def test_either_order_is_refused():
    p = pools()
    assert p.choices(LIGHTNING, [POWER]) == []  # (the new one's tags forbid one held: refused now)
    assert p.choices(POWER, [LIGHTNING]) == []  # (as before)
    assert p.choices(LIGHTNING, [MANA]) == [LIGHTNING] and p.choices(POWER, [MANA]) == [POWER]


def test_an_exalt_never_offers_a_row_whose_tags_forbid_a_held_affix(monkeypatch):
    p = pools()
    rows = [({"id": "GlobalLightningSpellGemsLevelWeaponPrefix1", "group": LIGHTNING.group, "type": "Prefix",
              "tags": list(LIGHTNING.adds), "weightKey": ["no_lightning_spell_mods", "wand", "default"],
              "weightVal": [0, 1, 0], "level": 2}, 1),
             ({"id": "SpellDamage1", "group": "WeaponSpellDamage", "type": "Prefix", "tags": [],
               "weightKey": ["wand", "default"], "weightVal": [1, 0], "level": 1}, 1)]
    monkeypatch.setattr(AffixPools, "_side_rows", lambda self, base, kind: rows)
    p.ctx = SimpleNamespace()
    got = [m["id"] for m, _ in p._open_rows("Acrid Wand", "Prefix", [POWER], 0)]
    assert got == ["SpellDamage1"]
    got = [m["id"] for m, _ in p._open_rows("Acrid Wand", "Prefix", [MANA], 0)]
    assert set(got) == {"SpellDamage1", "GlobalLightningSpellGemsLevelWeaponPrefix1"}
