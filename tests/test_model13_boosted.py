"""R10 MODEL13: the 1.0 Boosted Skills lines (r10_models10.boosted_share / boosted_mods / boosted_debuff_text). Pure."""
from __future__ import annotations

import pytest

from builder.search import r10_models10 as r

STRIKE = {"Attack", "Melee", "Strike"}


def test_a_timer_boost_covers_one_strike_in_t_times_uses():
    b, how = r.boosted_share(["Your Strikes are Vampirically Boosted once every 6 seconds"], "Bonestorm", STRIKE, 2.0)
    assert b == pytest.approx(1 / 12) and "Vampirically once every 6 s" in how
    b, _ = r.boosted_share(["Strikes are Ancestrally Boosted, no more than once every 6 seconds"], "X", STRIKE, 2.0)
    assert b == pytest.approx(1 / 12.5)  # (waits for the next Strike after the cooldown)
    assert r.boosted_share(["Your Strikes are Vampirically Boosted once every 6 seconds"], "X", STRIKE, 0.1)[0] == 1.0


def test_a_non_strike_main_gets_no_strike_boost_and_no_source_is_zero():
    b, how = r.boosted_share(["Your Strikes are Holyflame Boosted once every 8 seconds"], "Fireball", {"Spell"}, 2.0)
    assert b == 0 and "isn't a Strike" in how
    b, how = r.boosted_share(["Boosted Skills deal 15% increased Damage"], "Fireball", {"Spell"}, 2.0)
    assert b == 0 and "no Boost source" in how


def test_sources_combine_as_independent_and_flask_and_pob_ancestral_and_runic_count():
    lines = ["Your Strikes are Vampirically Boosted once every 6 seconds",
             "Your next Strike Skill is Vampirically Boosted after using a Life Flask"]
    b, how = r.boosted_share(lines, "X", STRIKE, 2.0, flask_uses=0.2, ancestral_ratio=0.25, runic=0.5)
    assert b == pytest.approx(1 - (1 - 1 / 12) * (1 - 0.1) * (1 - 0.25) * (1 - 0.5))
    assert "Life Flask" in how and "PoB's Ancestral" in how and "Runic" in how
    assert r.boosted_share(["Strike skills which create Bells are Ancestrally Boosted"], "Tempest Bell", STRIKE, 1)[0] == 1


def test_damage_and_area_enter_at_b_and_unread_lines_are_named():
    lines = ["Boosted Skills deal 15% increased Damage", "Boosted Skills deal 15% increased Damage",
             "Boosted Skills have 8% increased Area of Effect", "Skills gain 1 Glory when you use a Boosted Skill"]
    mods, notes = r.boosted_mods(lines, "Bonestorm", 0.25, "how")
    got = {(m["name"], m["type"]): m["value"] for m in mods}
    assert got[("Damage", "INC")] == pytest.approx(7.5) and got[("AreaOfEffect", "INC")] == pytest.approx(2.0)
    assert all(m["skill"] == "Bonestorm" for m in mods)
    # (MECHR32: the Glory line is now read by models.GLORY_BOOSTED; the note says so instead of "not read")
    assert "Glory" in notes[0]["basis"] and "read in the Glory note" in notes[0]["basis"]
    assert r.boosted_mods(lines, "Bonestorm", 0.0, "how")[0] == []
    assert r.boosted_mods(["10% increased Damage"], "Bonestorm", 1.0, "") == ([], [])


def test_the_intimidate_chance_is_cut_to_the_boosted_share_for_the_debuff_reader():
    from builder.search import conditions

    text = "Boosted Skills have a 50% chance to Intimidate on hit"
    cut = r.boosted_debuff_text(text, {r.BOOSTED_KEY: (0.2, "")})
    assert cut == "10% chance to Intimidate on hit"
    assert r.boosted_debuff_text(text, {}) == "0% chance to Intimidate on hit"
    m = conditions._debuff_pattern("conditionEnemyIntimidated").search(cut)
    assert m and m.group(1) == "10"
    assert r.boosted_debuff_text("Intimidate Enemies on Hit", {}) == "Intimidate Enemies on Hit"


def test_the_ledger_hands_the_read_boosted_lines_to_the_model():
    from builder.ledger import model_entry

    assert model_entry("Boosted Skills deal 15% increased Damage").id == "tree10-models-boosted-damage-area"
    assert model_entry("Boosted Skills have 8% increased Area of Effect").id == "tree10-models-boosted-damage-area"
    assert model_entry("Boosted Skills have a 25% chance to Intimidate on hit").id == "tree10-models-boosted-intimidate"
