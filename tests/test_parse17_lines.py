"""PARSE17: the 1.0 item lines lane (successor of PARSE16)."""
import math

import pytest
from builder.search import models

GLORY_HIT = ["Generate 1 Glory when Hit by an Enemy"]


# --- RESEARCH123 T3 / A67-418: Glory when Hit shares the skill's one gain per 0.5 s per monster ---------------------
def test_glory_when_hit_lines_keep_the_rate_and_the_amount_a_gain():
    out = models.glory_lines(GLORY_HIT, {"_hits_taken_rate": 5.0})
    assert out["hit_each"] == 1.0 and out["hit_rate"] == 5.0
    assert out["hit"] == pytest.approx(2.0)  # (the stand-alone reading, for a skill with no per-monster events)


def test_hit_gain_share_splits_the_limit_by_what_each_gains_alone():
    assert models.hit_gain_share(0.0, 5.0) == 1.0  # (no events of its own: every gain is a hit's)
    assert models.hit_gain_share(2.0, 0.0) == 0.0
    alone = 5.0 / 3.5  # (glory_gains(5, 0): 5 random hits/s under the 0.5 s lock)
    assert models.hit_gain_share(2.0, 5.0) == pytest.approx(alone / (2.0 + alone))


def test_glory_when_hit_never_raises_a_sparse_skills_own_gains():
    """(POE2T31176's War Banner: 0.25 own gains/s and 0.35 landed hits/s: the race split had read its own gains UP to
    0.27; the proportional split keeps them at or under 0.25)"""
    main = models.Skill(name="Tempest Bell", group=1, attack=True)
    stats = {"Speed": 0.25, "HitChance": 100, "_texts": [], "_hits_taken_rate": 0.35}
    _, how = models.glory_plan(["War Banner"], stats, main, [], GLORY_HIT)
    import re
    before, after = map(float, re.search(r"its own events' gains ([\d.]+) -> ([\d.]+)/s", how).groups())
    assert after <= before


def test_glory_when_hit_alone_is_held_by_the_per_monster_limit():
    """No events of its own: 5 landed hits/s give merged_gains(0, 0, 5) = 5 / 3.5 gains, under 2 a second (before, the
    flat min(5, 2) = 2 gains)."""
    main = models.Skill(name="Fireball")
    stats = {"Speed": 0.0, "HitChance": 100, "IgniteChanceOnHit": 100, "_hits_taken_rate": 5.0}
    plan, how = models.glory_plan(["Ancestral Cry"], stats, main, texts=GLORY_HIT)
    assert "+1.43/s from 5.00 landed Hits taken/s" in how
    assert plan["Ancestral Cry"][0] > 0


def test_glory_when_hit_shares_the_limit_with_the_skills_own_events():
    """(an OVERCOUNT before: the hits added up to 2 gains/s on top of the skill's own 2) The skill's gains stay at most
    2 a second; a 1-Glory Hit's gain takes a slot a 20-Glory Ignite would have had, so with steady Ignites the line
    costs Ancestral Cry uses (the game's rule, KeywordPopups Glory)."""
    main = models.Skill(name="Fireball")
    stats = {"Speed": 4.0, "HitChance": 100, "IgniteChanceOnHit": 100}
    alone, _ = models.glory_plan(["Ancestral Cry"], stats, main, texts=[])
    both, how = models.glory_plan(["Ancestral Cry"], {**stats, "_hits_taken_rate": 5.0}, main, texts=GLORY_HIT)
    assert "0.83 of its 2.00 gains/s" in how and "2.00 -> 1.17/s" in how
    assert both["Ancestral Cry"][0] < alone["Ancestral Cry"][0]


def test_glory_when_hit_feeds_every_glory_skill():
    main = models.Skill(name="Fireball")
    stats = {"Speed": 0.0, "HitChance": 100, "_hits_taken_rate": 1.0}
    plan, how = models.glory_plan(["Ancestral Cry", "War Banner"], stats, main, texts=GLORY_HIT)
    assert how.count("landed Hits taken/s") == 2


def test_landed_hit_share_reads_evasion_and_block():
    from builder.search import boss_hits
    assert boss_hits.land_share({"EvadeChance": 0, "EffectiveBlockChance": 0}) == pytest.approx(1.0)
    assert boss_hits.land_share({"EvadeChance": 50, "EffectiveBlockChance": 0}) < 1.0


# --- RESEARCH123 T4: Bear form's Endurance Charge per 15 Rage spent (unread before) ---------------------------------
BEAR = {"_main_types": {"Attack", "Shapeshift", "Bear"}, "_rage_spend": {"Rampage": 3.0, "Molten Crash": 1.0},
        "_rage_spend_bear": {"Rampage", "Molten Crash"}, "_rage_spent_real": (3.0, "Rampage 3.00/s, Molten Crash 1.00/s")}


def test_bear_form_gains_an_endurance_charge_per_15_rage_spent_in_it(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    [(text, kind, (rate, how))] = models.bear_form_endurance_gains("Endurance", BEAR)
    assert kind == "Endurance" and rate == pytest.approx(3.0 / 15) and "KeywordPopups Bear" in text
    assert "row" not in how  # (no talisman line)
    # (a human-form spender's Rage isn't spent in Bear form: its share of the Rage paid is left out)
    half = {**BEAR, "_rage_spend_bear": {"Rampage"}}
    assert models.bear_form_endurance_gains("Endurance", half)[0][2][0] == pytest.approx(3.0 * 0.75 / 15)
    # (the talisman's bonus: the headline unscaled, the threshold-lowering reading as a row)
    tal = models.bear_form_endurance_gains("Endurance", {**BEAR, "_texts": [
        "20% increased bonuses gained from Shapeshifting forms"]})[0][2]
    assert tal[0] == pytest.approx(0.2) and "1 per 12.5 Rage, 0.240/s" in tal[1]


def test_bear_form_endurance_needs_bear_form_rage_and_the_10_rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert models.bear_form_endurance_gains("Frenzy", BEAR) == []
    assert models.bear_form_endurance_gains("Endurance", {**BEAR, "_main_types": {"Attack", "Melee"}}) == []
    assert models.bear_form_endurance_gains("Endurance", {**BEAR, "_rage_spent_real": None}) == []
    assert models.bear_form_endurance_gains("Endurance", {**BEAR, "_rage_spend_bear": set()}) == []
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.bear_form_endurance_gains("Endurance", BEAR) == []


def test_bear_form_endurance_joins_the_charge_flow(monkeypatch):
    from builder.search import conditions
    monkeypatch.setenv("POE2_RULES", "1.0")
    gains = conditions._r10_skill_charge_gains("Endurance", dict(BEAR))
    assert any(t == models.BEAR_ENDURANCE_TEXT for t, _, _ in gains)


# --- RESEARCH122 Y10: Spirit of the Boar's exploding boars (unread before) -----------------------------------------
BOAR = ["Possessed by Spirit Of The Boar"]


def test_spirit_boar_explodes_one_boar_per_11_s_at_the_characters_level():
    mods, notes = models.spirit_boar_model(BOAR, 1, 0.0, 0.0)
    assert models.added_total(mods) == pytest.approx(46.5 / 11, rel=1e-3)
    assert notes[0]["value"] == f"{46.5 / 11:,.1f} DPS"
    at90 = models.spirit_boar_model(BOAR, 90, 0.0, 0.0)[1][0]
    grow = (1 + 0.1 * 89) * 1.04 ** 89
    assert at90["value"] == f"{46.5 * grow / 11:,.1f} DPS"
    # (the boss's Armour cuts it as any added Physical hit: armour / (armour + 10 x hit))
    raw = 46.5 * grow
    armoured = models.spirit_boar_model(BOAR, 90, 50000.0, 10.0)[1][0]
    cut = 50000.0 / (50000.0 + 10 * raw)
    assert armoured["value"] == f"{raw * (1 - cut) * 0.9 / 11:,.1f} DPS"


def test_spirit_boar_needs_the_line_and_respects_forbidden():
    assert models.spirit_boar_model(["Possessed by Spirit Of The Wolf"], 90, 0.0, 0.0) == ([], [])
    assert models.spirit_boar_model(BOAR, 90, 0.0, 0.0, {models.BOAR_ENTRY}) == ([], [])


# --- the manager's row (3): Rivers of Blood's other Blood Ground sources ------------------------------------------
def test_blood_ground_share_takes_each_sources_own_seconds():
    share, how = models.blood_ground_share({
        "Blade Plunge": (0.10, "the main skill's uses"),  # (base 4 s, the old two-item form)
        "Blood Nova": (0.05, "PoB's trigger rate, its duration x1.50", 6.0),
        "Blood Nova (on Life Flask use)": (0.02, "the Life Flask's uses", models.BLOOD_NOVA_FLASK_SECONDS)})
    assert share == pytest.approx(0.10 * 4 + 0.05 * 6 + 0.02 * 8)
    assert "Blood Nova 0.05/s x 6 s" in how
    assert models.blood_ground_share({"Blade Plunge": (1.0, "x")})[0] == 1.0  # (capped)


def test_blood_ground_sources_by_granted_effect_id():
    assert models.BLOOD_GROUND_IDS["TriggeredBloodNovaPlayer"] == 4.0  # (Sevira's Devotion, act_str 29136)
    assert models.BLOOD_GROUND_IDS["TriggeredBloodNovaFromLifeFlaskPlayer"] == 8.0  # (other.lua 42250)
    assert models.BLOOD_NOVA_FLASK.match("Trigger Blood Nova when you use a Life Flask")
    assert models.BLOOD_NOVA_COOLDOWN == 4.0


def test_bear_endurance_source_switches_the_charge_box_on():
    from builder.search import conditions
    assert models.BEAR_ENDURANCE_TEXT.startswith(models.BEAR_ENDURANCE_MARK)
    assert "models.BEAR_ENDURANCE_MARK in held[1]" in open(conditions.__file__, encoding="utf-8").read()


# --- row 4: Cracklecreep's Ignite spread on mapping, row 1049's faster spread -----------------------------------------
SPREAD = "Ignites you inflict spread to other Enemies that stay within 1.5 metres for 0.5 seconds"
BOW = "Ignites inflicted with this Weapon Spread to other Enemies that stay within 2 metres for 0.5 seconds"
FASTER = "Modifiers which make Ignite deal damage faster also affect how quickly it Spreads"


def test_ignite_spread_reaches_the_pack_members_the_main_skill_misses():
    mods, notes = models.ignite_spread_model([SPREAD], 100.0, 0.5, 6.0, 2.0, 10.0, False)
    # (100 Ignite DPS x 50% x 4 unreached / 2 reached x (1 - 0.5 / 10))
    assert models.added_total(mods) == pytest.approx(100 * 0.5 * 4 / 2 * 0.95)
    assert notes[0]["entry"] == models.IGNITE_SPREAD_ENTRY


def test_ignite_spread_is_nothing_on_a_boss_or_a_whole_pack_reached():
    assert models.ignite_spread_model([SPREAD], 100.0, 0.5, None, None, None, False) == ([], [])  # (a boss fight)
    mods, _ = models.ignite_spread_model([SPREAD], 100.0, 0.5, 3.0, 3.0, 10.0, False)
    assert mods == []


def test_the_weapon_spread_needs_an_attack_and_row_1049_shortens_the_stay():
    assert models.ignite_spread_model([BOW], 100.0, 1.0, 6.0, 2.0, 10.0, False)[0] == []
    plain = models.added_total(models.ignite_spread_model([BOW], 100.0, 1.0, 6.0, 2.0, 2.0, True)[0])
    sped = models.added_total(models.ignite_spread_model(
        [BOW, FASTER, "Ignites you inflict deal Damage 100% faster"], 100.0, 1.0, 6.0, 2.0, 2.0, True)[0])
    assert plain == pytest.approx(200 * (1 - 0.5 / 2)) and sped == pytest.approx(200 * (1 - 0.25 / 2))


# --- row 1090: Dagger projectiles chaining from Bleeding targets (the clear's chains) ---------------------------------
CHAIN = "Projectiles from Dagger Skills can Chain from any number of Bleeding targets"


def test_bleed_chains_follow_the_bleed_chance_and_stop_at_the_pack():
    extra, notes = models.bleed_chain_extra([CHAIN], 0.5, True, 8.0)
    assert extra == pytest.approx(1.0) and notes[0]["entry"] == models.BLEED_CHAIN_ENTRY
    assert models.bleed_chain_extra([CHAIN], 1.0, True, 8.0)[0] == pytest.approx(7.0)


def test_bleed_chains_need_a_dagger_projectile_main_and_other_targets():
    assert models.bleed_chain_extra([CHAIN], 0.5, False, 8.0)[0] == 0.0
    assert models.bleed_chain_extra([CHAIN], 0.5, True, None)[0] == 0.0
    assert models.bleed_chain_extra(["+5 to Strength"], 0.5, True, 8.0) == (0.0, [])


def test_the_clear_estimate_reads_the_bleed_chains_for_a_player_main_only():
    from builder.search import objective

    base = {"Speed": 1.0, "ProjectileCount": 1, "ChainMax": 0}
    plain = objective.clear_estimate(base, 1000.0)["targets"]
    more = objective.clear_estimate({**base, models.BLEED_CHAIN_FIELD: 2.0}, 1000.0)["targets"]
    assert more > plain
    minion = {"Minion.CombinedDPS": 500.0, "Minion.Speed": 2.0, "Minion.ProjectileCount": 1,
              models.BLEED_CHAIN_FIELD: 2.0}
    assert objective.clear_estimate(minion, 1000.0)["targets"] == objective.clear_estimate(
        {k: v for k, v in minion.items() if k != models.BLEED_CHAIN_FIELD}, 1000.0)["targets"]
