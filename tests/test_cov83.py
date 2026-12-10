"""COV83 (10 Dec 2026): COV82's successor; pure tests."""
from __future__ import annotations

import pytest

from builder.search import models


def test_cultist_archer_spore_pods_slow_the_boss_at_their_share():
    """(COV83) Toxic Rain (a Cultist Archer spectre's) Slows the boss: -2.5% enemy movement (one vine, x0.5 Unique);
    the 'against Slowed' Poison line held to the pods' share 2 / 7.5 of the fight."""
    assert models.spore_slow_mods(False) == ([], [])
    line = "40% increased Duration of Poisons you inflict against Slowed Enemies"
    mods, notes = models.spore_slow_mods(True, [line])
    assert mods[0]["value"] == pytest.approx(-2.5) and notes[0]["entry"] == models.SPORE_SLOW_ENTRY
    assert mods[1]["value"] == pytest.approx(-40 * (1 - 2.0 / 7.5), abs=0.01)
    assert "27%" in notes[0]["basis"]


def test_base_knockback_distance_is_the_walk_back_models_stat_not_a_no_number_ruling():
    """(COV83, AUDIT70 A67-87) base_knockback_distance moved from GEM72's 'moves no number' entry into the knockback
    model's entry (knockback_model reads it since COV82's 7067e49f8)."""
    from builder import ledger

    owners = [e.id for e in ledger.entries() if "base_knockback_distance" in (e.raw.get("stats") or [])]
    assert owners == ["model-cov82-knockback-more"]


def test_rhoa_rides_only_with_a_bow_or_spear_wielded():
    """(COV83, AUDIT71's NIT) the gem: "you can mount while you're wielding a Bow or Spear"."""
    from types import SimpleNamespace

    def build(kind):
        return SimpleNamespace(equipped={"Weapon 1": SimpleNamespace(type=kind)} if kind else {})

    assert models.rhoa_rideable(build("Bow")) and models.rhoa_rideable(build("Spear"))
    assert not models.rhoa_rideable(build("Wand")) and not models.rhoa_rideable(build(None))
    assert models.rhoa_penalty(build("Wand")) == 0.0


def test_iron_grip_and_iron_will_are_replaced_by_their_two_game_lines():
    """(COV83; POBA4 ranks 550 / 851) PoB swaps the two; each becomes its two right lines (ledger.wrong all_lines), and
    correcting again changes nothing."""
    from builder.ledger import wrong

    grip, will = wrong("Iron Grip"), wrong("Iron Will")
    assert grip[1] == "Gain no inherent bonus from Strength\n1% increased Projectile Attack Damage per 2 Strength"
    assert will[1] == "Gain no inherent bonus from Strength\n1% increased Spell Damage per 2 Strength"
    assert all(wrong(part) is None for part in grip[1].split("\n") + will[1].split("\n"))


def test_jewellery_taking_armour_runes_is_not_offered_local_rune_lines():
    """(COV83; POBA4 ranks 183-185 / 441) a belt socketing "as though a Body Armour": the Iron Rune's armour line is
    LOCAL (does nothing on a belt, PoB makes it global), so the filler doesn't offer it; a body armour still gets it."""
    from builder.request.schema import BuildRequest
    from builder.search import rares
    from builder.search.context import Context, make_payload

    try:
        ctx = Context(make_payload(BuildRequest(main_skill="Spark")))
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    catalog = rares.RuneCatalog(ctx, {})
    local = {r["name"] for r in ctx.data.runes
             if (e := r["slots"].get("armour")) and e.get("localMod") and e.get("canSocketInJewellery")}
    assert local  # (the Iron Rune's family)
    belt = next(b for b in ctx.data.bases if b.get("type") == "Belt")
    raw = "Rarity: UNIQUE\nTest\nBelt\nThis item gains bonuses from Socketed Items as though it was a Body Armour"
    on_belt = set(catalog.candidates(belt, False, raw=raw, priced=False))
    body = next(b for b in ctx.data.bases if b.get("type") == "Body Armour")
    on_body = set(catalog.candidates(body, False, priced=False))
    assert not (on_belt & local) and (on_body & local)


def test_effect_and_desecrated_magnitude_lines_are_counted_once_by_their_reader():
    """(COV83; the manager's 05:39 (1)) The Unborn Lich's magnitude line: PoB's Item.lua reads it (a crafted unique);
    the jewel's Effect of Prefixes / Suffixes craft: our jewels.py writes the raised values (rares.boosted)."""
    from builder.ledger import model_entry
    from builder.ledger.coverage import ignored_line_status

    assert ignored_line_status("(60-80)% increased Desecrated Modifier magnitudes", False)[0] == "pob"
    for line in ("(40-60)% increased Effect of Prefixes", "50% increased Effect of Suffixes"):
        assert model_entry(line).id == "model-cov83-jewel-prefix-suffix-effect"
    from builder.search.rares import boosted
    assert boosted("+40 to maximum Life", 50) == "+60 to maximum Life"


def test_wind_serpents_fury_serpents_push_a_third_of_a_thrust():
    """(COV83; RESEARCH105 R105-2) The Serpent's set adds -1000 to the inherited 1500: a 500 push, a third of the
    Thrust's. The walk back reads thrusts a second + Serpents a second x 1/3 (push_rate), not PoB's use rate alone."""
    main = models.Skill(name="Wind Serpent's Fury", attack=True, melee=True)
    stats = {"Speed": 0.6, "MovementSpeedMod": 1.0}
    own = {"base_knockback_distance": 1500}
    assert models.WSF_SERPENT_PUSH / models.WSF_THRUST_PUSH == pytest.approx(1 / 3)
    base, _ = models.knockback_model(main, {"Attack", "Melee"}, 0.0, [], stats, own)
    same, _ = models.knockback_model(main, {"Attack", "Melee"}, 0.0, [], stats, own, push_rate=(0.6, "0.6 thrusts"))
    assert same[0]["value"] == pytest.approx(base[0]["value"])  # (one thrust a use, no Serpent: as before)
    # 0.4 thrusts/s (the charges allow) and 1.2 Serpents/s (3 a thrust) push as 0.8 thrusts/s, not 0.4 + 1.2
    mixed, notes = models.knockback_model(main, {"Attack", "Melee"}, 0.0, [], stats, own,
                                          push_rate=(0.4 + 1.2 / 3, "0.4 thrusts/s + 1.2 Serpents/s x 0.33"))
    full, _ = models.knockback_model(main, {"Attack", "Melee"}, 0.0, [], stats, own, push_rate=(0.4 + 1.2, "x1"))
    assert full[0]["value"] < mixed[0]["value"] < 0 and "Serpents/s" in notes[0]["basis"]
    assert models.knockback_model(main, {"Attack", "Melee"}, 0.0, [], stats, own, push_rate=(0.0, "none")) == ([], [])
