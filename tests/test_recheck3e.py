"""RECHECK3E (11 Dec 2026): the 1.0 re-check's fix lane, successor of RECHECK3D. Each test names the 1.0 row it rests on."""
import pytest

from builder.search import models, recovery


# --- the manager 14:06 ruling 3: the generic totem-cost fallback stops charging placement for free placers ----------
# The 1.0 export (snapshot-27312575 GrantedEffects): SummonMetaTotemSpellTotemPlayer, SummonMetaTotemBallistaPlayer and
# AncestralWarriorTotemPlayer have CostTypes [] (RECHECK3D 6d15745e4: models.TOTEM_PLACE_COST_1_0 x0).
STATS = {"ManaCost": 20.0, "ManaPerSecondCost": 10.0, "LifeCost": 0.0, "Speed": 2.0, "TotemsSummoned": 3.0,
         "TotemPlacementSpeed": 0.5}


def test_free_placer_fallback_charges_the_uses_alone(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    kept, _ = recovery.totem_cost_10(STATS, "Fireball")
    assert kept[0]["value"] == pytest.approx(100 * (130.0 / 10.0 - 1))  # (20 x 2 x 3 = 120/s + PoB's 10/s placements)
    free, rows = recovery.totem_cost_10(STATS, "Fireball", free_placer="Spell Totem")
    assert len(free) == 1 and free[0]["name"] == "ManaCost"
    assert free[0]["value"] == pytest.approx(100 * (120.0 / 10.0 - 1))  # (the uses alone: an OVERCOUNT of 10/s gone)
    assert "Spell Totem places for no cost in 1.0" in rows[0]["value"]


def test_totem_free_placer_finds_the_placer_in_the_group(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    main = models.Skill("Fireball", group=2, spell=True)
    skills = [main, models.Skill("Spell Totem", group=2), models.Skill("Shockwave Totem", group=3)]
    assert models.totem_free_placer(skills, main) == "Spell Totem"
    assert models.totem_free_placer(skills, skills[2]) is None  # (Shockwave Totem places at x0.3, not free)
    awt = models.Skill("Ancestral Warrior Totem", group=4)
    assert models.totem_free_placer([awt], awt) == "Ancestral Warrior Totem"
    assert models.totem_free_placer([models.Skill("Fireball", group=5)], models.Skill("Fireball", group=5)) is None
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.totem_free_placer(skills, main) is None


# --- the manager 14:06 ruling 2: Storm Caster (Byrnabas, 1.0) a named UNDERCOUNT, not a silent 0 -------------------------
BYRNABAS_RAW = ("Rarity: UNIQUE\nByrnabas\nWide Belt\nImplicits: 1\nHas 2 Charm Slots\n+(30-40)% to Lightning Resistance\n"
                "Cannot be Shocked\n")


def test_byrnabas_storm_caster_is_a_named_gap_under_1_0(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    row = models.storm_caster_gap_row({"Belt": BYRNABAS_RAW, "Ring 1": "Rarity: RARE\nGale Loop\nRuby Ring\n"})
    assert row is not None and "UNDERCOUNT" in row["value"] and row["confidence"] == "LOW"
    assert models.storm_caster_gap_row({"Ring 1": "Rarity: RARE\nGale Loop\nRuby Ring\nCannot be Shocked\n"}) is None
    assert models.BYRNABAS_GATE.match("Cannot be Shocked") and models.BYRNABAS_GATE.match("+1 to Limit of Storm Skills")
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.storm_caster_gap_row({"Belt": BYRNABAS_RAW}) is None  # (0.5's Byrnabas grants no skill)
