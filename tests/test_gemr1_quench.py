"""R10 GEMR1: Quench (1.0) — the Frenzy consumers it adds, its Cold gain share, its Chilled Ground (pure)."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import conditions, r10_gemr1


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)


TYPES = {"Earthrend": {"Attack", "Melee", "Hit", "CreatesBuriedBlades"},
         "Boneshatter": {"Attack", "Melee", "Hit"},
         "Twister": {"Attack", "Hit", "SkillConsumesFrenzyChargesOnUse", "CreatesBuriedBlades"}}


def _group(*names, enabled=True):
    return {"enabled": enabled, "gems": [{"name": n} for n in names]}


def test_quench_skills_makers_eruption_and_exclusions():
    got = r10_gemr1.quench_skills([_group("Earthrend", "Quench"), _group("Boneshatter", "Quench"),
                                   _group("Twister", "Quench")], TYPES)
    assert got == {"Earthrend": 1.0}  # (Boneshatter makes no Blades alone; a Frenzy consumer is excluded)
    got = r10_gemr1.quench_skills([_group("Boneshatter", "Quench", "Blade Eruption")], TYPES)
    assert got == {"Boneshatter": pytest.approx(0.05)}
    assert r10_gemr1.quench_skills([_group("Earthrend", "Quench", enabled=False)], TYPES) == {}
    assert r10_gemr1.quench_skills([_group("Earthrend")], TYPES) == {}


def test_quench_skills_off_under_05(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert r10_gemr1.quench_skills([_group("Earthrend", "Quench")], TYPES) == {}


def test_mean_radius():
    # 1.4 m x (1 + 0.5 t) to 4.2 m at 4 s, then 4.2 m: (4 x 2.8 + 2 x 4.2) / 6
    assert r10_gemr1.quench_mean_radius(6.0) == pytest.approx((4 * 2.8 + 2 * 4.2) / 6)
    assert r10_gemr1.quench_mean_radius(2.0) == pytest.approx(1.4 * 1.5)


def test_quench_10_share():
    main = SimpleNamespace(name="Earthrend")
    mods, notes = r10_gemr1.quench_10(main, 0.5, 2.0, "x", 20.0)
    assert len(mods) == 1 and mods[0]["value"] == pytest.approx(5.0)  # 25% of uses x 20%
    mods, notes = r10_gemr1.quench_10(main, 0.0, 2.0, "", 20.0)
    assert mods == [] and notes and "+0%" in notes[0]["value"]
    mods, _ = r10_gemr1.quench_10(main, 3.0, 2.0, "", 20.0)  # (capped at every use)
    assert mods[0]["value"] == pytest.approx(20.0)
    assert r10_gemr1.quench_10(main, 1, 1, "", 20, forbidden={r10_gemr1.QUENCH_ENTRY}) == ([], [])


def test_ground_rate():
    rate, how = r10_gemr1.quench_ground_rate({"Earthrend": (0.4, "a"), "Boneshatter": (2.0, "b")},
                                             {"Earthrend": 1.0, "Boneshatter": 0.05})
    assert rate == pytest.approx(0.4 + 0.1) and "Earthrend" in how


def test_chilled_ground_reads_quench(monkeypatch):
    monkeypatch.setattr(conditions, "ground_stay", lambda stats, r, s, p, still=0.0: (1.0, 1.0, ""))
    share, how = conditions.chilled_ground({}, [], set(), None, (), (0.1, "Earthrend"))
    assert share == pytest.approx(0.6) and "Quench" in how  # 0.1 grounds/s x 6 s
    assert conditions.chilled_ground({}, [], set(), None, (), (0.0, "none")) == (0.0, "")


# --- Spectral Staggershot / Twinshot (R10 GEMR1) ---------------------------------------------------------------------
def _attack(name="Lightning Arrow", **stats):
    return SimpleNamespace(name=name, attack=True, support_stats=stats, group=1)


def test_spectral_family_rate_caps(monkeypatch):
    from builder.search import models
    monkeypatch.setattr(models, "SPECTRAL_STORE", False)  # (R41-15's reading; U608's: tests/test_fix3_spectral.py)
    assert r10_gemr1.spectral_family_rate(1.0, 10, 2.0, 0.75) == (1.0, "one stored a use")
    rate, cap = r10_gemr1.spectral_family_rate(3.0, 10, 2.0, 0.75)
    assert rate == pytest.approx(1 / 0.75) and "0.75" in cap
    rate, cap = r10_gemr1.spectral_family_rate(4.0, 1, 0.35, 0.1)
    assert rate == pytest.approx(1 / 0.35)


def test_twinshot_and_staggershot_models(monkeypatch):
    from builder.search import models
    monkeypatch.setattr(models, "support_part_scale", lambda main, part: ({"Damage": 0.7}, []))
    twin = _attack(**{models.SPECTRAL_OWN_STAT: -30, models.SPECTRAL_MORE_STAT: -30,
                      r10_gemr1.SPECTRAL_FAMILY_STATS[0]: 1, r10_gemr1.SPECTRAL_FAMILY_STATS[1]: 350})
    mods, notes = r10_gemr1.spectral_family_model(twin, ["Spectral Twinshot"],
                                                  {"Speed": 2.0, "TotalDPS": 100, "ProjectileCount": 1})
    # one Spectral a use at 0.7 / 0.7 of the (already cut) attack: x2
    assert mods[0]["value"] == pytest.approx(100.0) and "Twinshot" in notes[0]["label"]
    stag = _attack(**{models.SPECTRAL_OWN_STAT: 0, models.SPECTRAL_MORE_STAT: -30,
                      r10_gemr1.SPECTRAL_FAMILY_STATS[0]: 10, r10_gemr1.SPECTRAL_FAMILY_STATS[1]: 2000,
                      r10_gemr1.SPECTRAL_FAMILY_STATS[2]: 750})
    mods, _ = r10_gemr1.spectral_family_model(stag, ["Spectral Staggershot"],
                                              {"Speed": 2.0, "TotalDPS": 100, "ProjectileCount": 2})
    # (U608: ten uses at 2 a second, the 2 s wait, nine gaps of 0.75 s)
    assert mods[0]["value"] == pytest.approx(100 * 10 / (5 + 2 + 6.75) * 0.7 / (2.0 * 2), abs=1e-3)
    assert r10_gemr1.spectral_family_model(stag, ["Spectral Staggershot", "Spectral Volley"], {"Speed": 1,
                                           "TotalDPS": 1}) == ([], [])  # (Volley's own model counts that group)
    # (A67-334) a main PoB doesn't support with it (none of its stats): nothing
    assert r10_gemr1.spectral_family_model(_attack(), ["Spectral Staggershot"],
                                           {"Speed": 2.0, "TotalDPS": 100}) == ([], [])


# --- Stunforged (R10 GEMR1) -------------------------------------------------------------------------------------------
def test_forged_gains_window_and_cooldown():
    # 0.1 stuns/s, all by the Strike, 1.5 hits/s, 2 s stuns: min(3, 4) hits x 3 = 0.9/s
    assert r10_gemr1.forged_gains(0.1, 1.0, 1.5, 2.0) == pytest.approx(0.9)
    # 5 hits/s: the 0.5 s cooldown caps at 4 a stun, 12 gained capped at the 10 stacks (A67-333)
    assert r10_gemr1.forged_gains(0.1, 0.5, 5.0, 2.0) == pytest.approx(0.1 * 0.5 * 10)
    assert r10_gemr1.forged_gains(0.0, 1.0, 5.0, 2.0) == 0.0
    # (A67-333) a long stun: 2 hits/s x 4 s = 8 hits x 3 = 24, capped at 10 stacks + the Slam's 0.5 uses/s x 4 s = 12
    assert r10_gemr1.forged_gains(0.1, 1.0, 2.0, 4.0, spend=0.5) == pytest.approx(0.1 * 12)
    assert r10_gemr1.forged_gains(0.1, 1.0, 2.0, 4.0) == pytest.approx(0.1 * 10)


def test_stunforged_10_share():
    main = SimpleNamespace(name="Rolling Slam")
    mods, notes = r10_gemr1.stunforged_10(main, 0.25, 0.5, "x")
    assert mods[0]["name"] == "DamageGainAsFire" and mods[0]["value"] == pytest.approx(12.5)
    mods, notes = r10_gemr1.stunforged_10(main, 0.0, 0.5, "")
    assert mods == [] and "+0" in notes[0]["value"]
    mods, _ = r10_gemr1.stunforged_10(main, 2.0, 0.5, "")
    assert mods[0]["value"] == pytest.approx(25.0)


def test_is_strike_reads_type_or_tag():
    ctx = SimpleNamespace(gems={"Armour Breaker": {"tags": {"strike": True}}, "Boneshatter": {"skillTypes": ["Strike"]},
                                "Rolling Slam": {"skillTypes": ["Slam"], "tags": ["slam"]}})
    build = SimpleNamespace(ctx=ctx)
    assert r10_gemr1.is_strike(build, "Armour Breaker") and r10_gemr1.is_strike(build, "Boneshatter")
    assert not r10_gemr1.is_strike(build, "Rolling Slam") and not r10_gemr1.is_strike(build, "Nothing")
    # (the manager 16 Dec 07:10, FIXUP2) the 1.0 type under PoB's name, and an item-granted Strike in any_gems
    ctx2 = SimpleNamespace(gems={"Cleave": {"skillTypes": ["Attack", "MeleeSingleTarget"]}},
                           any_gems={"Rend": {"skillTypes": ["MeleeSingleTarget"]}})
    build2 = SimpleNamespace(ctx=ctx2)
    assert r10_gemr1.is_strike(build2, "Cleave") and r10_gemr1.is_strike(build2, "Rend")


# --- Viridi's Lead (R10 GEMR1) -----------------------------------------------------------------------------------------
def test_attack_crits_skip_minions_and_spells():
    rows = [{"name": "Lightning Arrow", "types": ["Attack", "Projectile"], "crits": 0.5},
            {"name": "Spark", "types": ["Spell"], "crits": 2.0},
            {"name": "Wolf Pack: Wolf", "types": ["Attack"], "crits": 3.0},
            {"name": "Raise Zombie", "types": ["Attack", "Minion"], "crits": 3.0}]
    total, how = r10_gemr1.attack_crits(0.25, rows)
    assert total == pytest.approx(0.75) and "Lightning Arrow" in how and "Spark" not in how


def test_viridi_counts_and_caps():
    mods, notes = r10_gemr1.viridi_10("Wolf Pack", 3, 0.5, "x")  # 2 Recently: +20% chance, +10 bonus
    got = {m["name"]: m for m in mods}
    assert got["CritChance"]["value"] == pytest.approx(20.0) and got["CritMultiplier"]["value"] == pytest.approx(10.0)
    assert all(m["minion"] and m["group"] == 3 for m in mods)
    mods, _ = r10_gemr1.viridi_10("Wolf Pack", 3, 10.0, "x")  # 40 Recently: capped
    got = {m["name"]: m["value"] for m in mods}
    assert got == {"CritChance": 100.0, "CritMultiplier": 50.0}
    mods, notes = r10_gemr1.viridi_10("Wolf Pack", 3, 0.0, "")
    assert mods == [] and notes


def test_attack_crits_reads_skill_types_when_given():
    rows = [{"name": "Lightning Arrow", "types": ["Lightning"], "crits": 0.5}, {"name": "Spark", "types": [], "crits": 1}]
    kinds = {"Lightning Arrow": ["Attack", "Projectile"], "Spark": ["Spell"]}
    assert r10_gemr1.attack_crits(0.0, rows, lambda n: kinds.get(n, []))[0] == pytest.approx(0.5)


# --- Ancestral Advantage (R10 GEMR1) -----------------------------------------------------------------------------------
def test_advantage_strike_slam_and_cooldown():
    main = SimpleNamespace(name="Fangs of Frost")
    mods, notes = r10_gemr1.advantage_10(main, True, False, 0.1, 1.0, "x")  # 10% boosted, +50% for each of the two
    assert mods[0]["name"] == "Damage" and mods[0]["value"] == pytest.approx(10.0)
    mods, _ = r10_gemr1.advantage_10(main, True, False, 5.0, 1.0, "x")  # the 2 s cooldown: 0.5 boosts/s
    assert mods[0]["value"] == pytest.approx(50.0)
    mods, _ = r10_gemr1.advantage_10(main, True, False, 0.25, 0.5, "x", already=0.5)  # (half the uses boosted already: 1.5 x more = 1.75)
    assert mods[0]["value"] == pytest.approx(100 * (1.75 / 1.5 - 1), rel=1e-4)
    mods, _ = r10_gemr1.advantage_10(SimpleNamespace(name="Rolling Slam"), False, True, 0.2, 0.5, "x")
    assert {m["name"]: m["value"] for m in mods} == {"Damage": pytest.approx(12.0), "AreaOfEffect": pytest.approx(10.0)}
    mods, notes = r10_gemr1.advantage_10(main, False, False, 0.2, 0.5, "x")
    assert mods == [] and "neither" in notes[0]["basis"]



def test_advantage_already_boosted_and_gates():
    main = SimpleNamespace(name="Rolling Slam")
    # (A67-340) a Slam PoB's Fist of War already boosts 40% of: 0.2 / 0.5 = 40% x (1 - 0.4) = 24% Boosted
    a = r10_gemr1.advantage_already({"FistOfWarUptimeRatio": 40}, [], {"Slam", "Attack"}, False)
    assert a == pytest.approx(0.4)
    mods, notes = r10_gemr1.advantage_10(main, False, True, 0.2, 0.5, "x", already=a)
    # (MISSING10: beside PoB's own 1 + 0.3 x 40%, so the two make 1 + 0.3 x 64%)
    assert {m["name"]: m["value"] for m in mods}["Damage"] == pytest.approx(30 * 0.24 / 1.12, rel=1e-4)
    assert "already Boost" in notes[0]["basis"]
    # the Kaom embodiment on top: 0.5 + 0.5 x 0.4 = 0.7
    assert r10_gemr1.advantage_already({"FistOfWarUptimeRatio": 40}, [], {"Slam"}, False, 0.5) == pytest.approx(0.7)
    # a Strike: PoB's Slam uptimes don't count; the Shapeshifted unique's every second Strike does (a Shapeshift Strike)
    texts = ["Every second Strike Skill you use while Shapeshifted is Ancestrally Boosted"]
    assert r10_gemr1.advantage_already({"FistOfWarUptimeRatio": 40}, texts, {"Strike"}, True) == 0.0
    assert r10_gemr1.advantage_already({}, texts, {"Strike", "Shapeshift"}, True) == pytest.approx(0.5)
    # gated: triggered (or a totem's, or a usage condition): 0, said
    mods, notes = r10_gemr1.advantage_10(main, False, True, 0.2, 0.5, "x", gate="Triggered Skills cannot be Ancestrally Boosted")
    assert mods == [] and "Triggered" in notes[0]["basis"]


def test_imminent_doom_expiry_rate(monkeypatch):
    from builder import rules10
    from builder.search import models, r10_gemr1
    monkeypatch.setattr(rules10, "on", lambda: True)
    groups = [{"index": 2, "gems": [{"name": "Despair"}, {"name": "Imminent Doom"}]},
              {"index": 3, "gems": [{"name": "Imminent Doom", "enabled": False}]},
              {"index": 4, "enabled": False, "gems": [{"name": "Imminent Doom"}]}]
    assert r10_gemr1.imminent_groups(groups) == {2}
    skills = [models.Skill("Despair", group=2, spell=True), models.Skill(models.DOOM_BLAST, group=2, triggered=True)]
    # (A67-346) the duration comes already x 0.4 from models.curse_uses: the model reads it as it comes
    curse = models.CurseUse("Despair", share=0.9, how="cast by hand", by_hand=True, duration=8.0 * 0.4)
    mods, notes, out = r10_gemr1.imminent_doom_model(skills, [curse], {2})
    rate = next(m["value"] for m in mods if m["key"] == "triggerRate")
    assert rate == pytest.approx(0.9 / (8.0 * 0.4), abs=1e-3)
    assert all(m.get("group") == 2 for m in mods)  # pinned to its own group's copy
    assert out == {2} and notes[0]["confidence"] == "MEDIUM"
    # a short curse: no cooldown cap (DoomBlastPlayerTwo has none; A67-346 NIT)
    fast = models.CurseUse("Despair", share=1.0, how="cast by hand", by_hand=True, duration=0.1)
    mods, _, _ = r10_gemr1.imminent_doom_model(skills, [fast], {2})
    assert next(m["value"] for m in mods if m["key"] == "triggerRate") == pytest.approx(10.0, abs=1e-3)
    # not cast by hand: 0
    aura = models.CurseUse("Despair", share=1.0, how="Blasphemy: aura", by_hand=False)
    mods, notes, out = r10_gemr1.imminent_doom_model(skills, [aura], {2})
    assert out == set() and next(m["value"] for m in mods if m["key"] == "triggerRate") == 0


def test_imminent_doom_shortens_the_curse_once_in_curse_uses(monkeypatch):
    # (AUDIT98 A67-346, an OVERCOUNT) the x 0.4 sits in models.curse_uses, so the curse model charges a cast per 0.4 x D
    from builder import rules10
    from builder.search import models
    monkeypatch.setattr(rules10, "on", lambda: True)
    gems = {"Despair": {"skillTypes": ["AppliesCurse", "Spell"]}, "Imminent Doom": {"skillTypes": []}}
    stats = {"_curse_durations": {"Despair": 9.0}}
    plain = [{"index": 1, "gems": [{"name": "Despair"}]}]
    doom = [{"index": 1, "gems": [{"name": "Despair"}, {"name": "Imminent Doom", "support": True}]}]
    (a,) = models.curse_uses(plain, gems, stats, 5.0)
    (b,) = models.curse_uses(doom, gems, stats, 5.0)
    assert a.duration == pytest.approx(9.0) and b.duration == pytest.approx(3.6)
    assert b.by_hand and "Imminent Doom" in b.how
    monkeypatch.setattr(rules10, "on", lambda: False)  # 0.5: no Imminent Doom
    (c,) = models.curse_uses(doom, gems, stats, 5.0)
    assert c.duration == pytest.approx(9.0)


def test_from_the_icy_brink_reads_the_real_1_0_ids():
    # (R10 GEMR1) the overlay's SupportCrazedMinionsTwoPlayer ids, not only the preview's provisional gemb1_* ones
    from builder.search import models
    from builder.search.models import Skill
    stats = {"support_crazed_minions_non_skill_base_all_damage_%_to_gain_as_cold_if_revived_recently": 40,
             "support_crazed_minions_minion_non_skill_base_physical_damage_%_to_convert_to_cold_if_revived_recently": 100,
             "support_crazed_minions_minion_hit_damage_freeze_multiplier_+%_final_if_revived_recently": 200}
    zombies = Skill("Raise Zombie", group=1, support_stats=stats, summon={"persistent": True, "duration": 0, "limit": 4})
    arsonist = Skill(models.ARSONIST, group=2, summon={"persistent": True, "duration": 0, "limit": 1})
    mods, _ = models.gem_stat_model([zombies, arsonist], main=zombies, stats={})
    got = {m["line"]: round(m["scale"], 6) for m in mods if m.get("skill") == "Raise Zombie"}
    deaths, wait, _ = models.shared_field(5, 0.0, 1 / 3, 7.5, steady=1 / 3)  # (one revive timer, an even pace: MECHR60 / 61)
    share = 4 / (5 / deaths - wait)
    assert got == {"Minions Gain 1% of Damage as Extra Cold Damage": pytest.approx(40 * share, rel=1e-3),
                   "Minions Convert 1% of Physical Damage to Cold Damage": pytest.approx(100 * share, rel=1e-3),
                   "Minions have 1% more Freeze Buildup": pytest.approx(200 * share, rel=1e-3)}  # (MISSING3, U27)
    needed = models.gem_stat_support_stats()
    assert "support_crazed_minions_non_skill_base_all_damage_%_to_gain_as_cold_if_revived_recently" in needed


def test_blade_eruption_rate():
    # 5% of the hits, at most one per 0.15 s
    assert r10_gemr1.blade_eruption_rate(2.0) == pytest.approx(0.1)
    assert r10_gemr1.blade_eruption_rate(400.0) == pytest.approx(1 / 0.15)
    assert r10_gemr1.blade_eruption_rate(0.0) == 0.0


def test_main_time_stats_takes_the_press_and_busy_share():
    # (AUDIT98 A67-349) the main's hits only for the time spent on it: the press scale x (1 - busy) x the cost cut
    from builder.search import models
    main = SimpleNamespace(name="Rolling Slam")
    build = SimpleNamespace(objective=SimpleNamespace(press_scales={"Rolling Slam": 0.6}, busy=lambda: 0.25),
                            main_cost_cut=0.5)
    raw = {"Speed": 2.0, "HitChance": 100}
    st = r10_gemr1.main_time_stats(build, raw, main)
    assert st["_main_share"] == pytest.approx(0.6 * 0.75 * 0.5)
    assert models.at_main_share(st)["Speed"] == pytest.approx(2.0 * 0.225)
    # a stand-in build without an objective: the cost cut alone (at_paid)
    bare = SimpleNamespace(main_cost_cut=0.5)
    assert models.at_main_share(r10_gemr1.main_time_stats(bare, raw, main))["Speed"] == pytest.approx(1.0)


def test_ancestral_boost_model_shares_its_boosted_share():
    # (AUDIT98 A67-350) the Shapeshift unique with Fist of War: the model's 0.5 + 0.5 x fist reaches Ancestral Advantage
    from builder.search import models
    main = models.Skill("Rolling Slam", group=1, attack=True)
    texts = ["Every second Slam Skill you use while Shapeshifted is Ancestrally Boosted"]
    stats = {"Speed": 0.5, "FistOfWarCooldown": 4.0}
    out: dict = {}
    models.ancestral_boost_model(texts, stats, [main], main, {"Slam", "Shapeshift", "Attack"}, share_out=out)
    fist = 1 / (4.0 * 0.5 + 0.5)
    assert out["share"] == pytest.approx(0.5 + 0.5 * fist)
    assert r10_gemr1.advantage_already(stats, texts, {"Slam", "Shapeshift"}, False) == pytest.approx(0.5)  # the old reading


def test_sharpened_for_gives_0_without_its_stats(monkeypatch):
    # (AUDIT97 NIT A67-331 (b)) no Sharpened Blades stats on the main skill: nothing, not the default values
    from builder.search import r10_gem13
    monkeypatch.setattr(rules10, "on", lambda: True)
    main = SimpleNamespace(name="Whirling Slash", group=1)
    group = {"gems": [{"name": "Whirling Slash"}, {"name": r10_gem13.SHARPENED}]}
    build = SimpleNamespace(call=lambda *a, **k: {"skills": []}, kills=(1.0, 0.0, "adds"))
    assert r10_gem13.sharpened_for(SimpleNamespace(build=build), main, group) == ([], [])


def test_break_posture_dazes_on_the_supported_skills_full_breaks(monkeypatch):
    # (R10 GEMR2) Break Posture: a Daze on each Full Break its skill lands, at its share of the Armour broken a second
    from builder.search import conditions
    monkeypatch.setattr(rules10, "on", lambda: True)
    groups = [{"index": 1, "gems": [{"name": "Sunder"}, {"name": "Break Posture"}]},
              {"index": 2, "gems": [{"name": "Armour Breaker"}, {"name": "Break Posture"}]},
              {"index": 3, "gems": [{"name": "Boneshatter"}]}]
    stats = {"_full_break_rate": 0.05, "_break_rate_all": 1000.0, "_break_side_scale": 1.0,
             "_break_cycle": (8.0, 12.0, 0.0), "_break_others": [("Armour Breaker", 250.0, "x"), ("Boneshatter", 0.0, "y")]}
    out = {who: (rate, main) for who, rate, _, main in r10_gemr1.posture_dazes(groups, 1, stats)}
    assert out["the main skill"][0] == pytest.approx(0.05 * 0.75) and out["the main skill"][1]
    assert out["Armour Breaker"][0] == pytest.approx(0.05 * 0.25) and not out["Armour Breaker"][1]
    assert r10_gemr1.posture_dazes([groups[2]], 1, stats) == []  # no Break Posture: nothing
    none = r10_gemr1.posture_dazes(groups[:1], 1, {**stats, "_full_break_rate": 0.0})
    assert none[0][1] == 0 and "never Fully Broken" in none[0][2]
    # it joins _dazed's sources: 8 s per Daze
    up, how = conditions._dazed([], {"Speed": 1.0, "HitChance": 100,
                                      "_posture_dazes": [("the main skill", 0.05, "x", True)]})[:2]
    assert "Break Posture" in how and "40%" in how
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert r10_gemr1.posture_dazes(groups, 1, stats) == []


def test_dark_torture_share_and_more():
    # (R10 GEMR2) Darkness a second / 30 of the main's uses Ambush, each 2% x 30 x consume x 0.7 more
    share, more = r10_gemr1.dark_torture_10(uses=2.0, gain=3.0, consume=1.0)
    assert share == pytest.approx(3.0 / 30 / 2.0)
    assert more == pytest.approx(share * (0.02 * 30 * 0.7))
    # Grim Bargain's 10% more counted, the tree's Ambushing damage on those uses
    _, more2 = r10_gemr1.dark_torture_10(uses=2.0, gain=3.0, consume=1.1, ambush_f=1.2)
    assert more2 == pytest.approx(0.05 * ((1 + 0.02 * 30 * 1.1 * 0.7) * 1.2 - 1))
    # more Darkness than uses: every use; none: 0
    assert r10_gemr1.dark_torture_10(uses=0.05, gain=3.0, consume=1.0)[0] == 1.0
    assert r10_gemr1.dark_torture_10(uses=2.0, gain=0.0, consume=1.0) == (0.0, 0.0)


def test_hyrri_projectile_speed_line(monkeypatch):
    # (R10 GEMR2) Hyrri's Draw: its 20% less Projectile speed as PoB's ProjectileSpeed MORE on each supported skill
    monkeypatch.setattr(rules10, "on", lambda: True)
    rows = {"skills": [{"name": "Lightning Arrow", "group": 3, "supportStats": {r10_gemr1.HYRRI_STAT: -20}},
                       {"name": "Rain of Arrows", "group": 4, "supportStats": {}}]}
    build = SimpleNamespace(call=lambda *a, **k: rows)
    mods, notes = r10_gemr1.hyrri_for(build)
    assert len(mods) == 1 and mods[0]["value"] == -20 and mods[0]["group"] == 3
    assert mods[0]["name"] == "ProjectileSpeed" and mods[0]["type"] == "MORE" and mods[0]["skill"] == "Lightning Arrow"


def test_blade_eruption_note_reads_a_totems_apostrophe():
    """AUDIT98 A67-354 NIT: the f-string read "a totems" (two adjacent literals)."""
    import inspect
    src = inspect.getsource(r10_gemr1.blade_eruption_for)
    assert "a totem's or not a melee Hit" in src and "totem''s" not in src


def _el_rows():
    return {"skills": [{"name": "War Banner", "group": 3, "supportStats": {r10_gemr1.EL_AURA_STAT: -50,
                                                                          r10_gemr1.EL_AREA_STAT: -41}},
                       {"name": "War Banner", "group": 3, "supportStats": {r10_gemr1.EL_AURA_STAT: -50,
                                                                          r10_gemr1.EL_AREA_STAT: -41}},
                       {"name": "Dread Banner", "group": 4, "supportStats": {}},
                       {"name": "Defiance Banner", "group": 5, "disabled": True,
                        "supportStats": {r10_gemr1.EL_AURA_STAT: -50}}]}


def test_enduring_legacy_reads_its_banners_and_cuts_their_aura():
    # (R10 GEMR3) Enduring Legacy: the Banner its hidden support reaches, once, at the stat's AuraEffect MORE
    build = SimpleNamespace(call=lambda *a, **k: _el_rows())
    got = r10_gemr1.enduring_legacy_banners(build)
    assert got == {"War Banner": {"aura": -50, "area": -41, "group": 3}}
    assert r10_gemr1.enduring_legacy_constant(build, "War Banner", got)
    assert not r10_gemr1.enduring_legacy_constant(build, "Dread Banner", got)
    mods, notes = r10_gemr1.enduring_legacy_for(build)
    aura = [m for m in mods if m.get("name") == "AuraEffect"]
    assert len(aura) == 1 and aura[0]["type"] == "MORE"
    assert aura[0]["value"] == -50 and aura[0]["group"] == 3 and aura[0]["skill"] == "War Banner"
    # (AUDIT98 A67-366) its own 60 Spirit a socketed Banner, the Banner's own reservation replaced
    data = {(m["skill"], m["key"]): m["value"] for m in mods if m.get("kind") == "SkillData"}
    assert data == {("Enduring Legacy", "spiritReservationFlat"): 60,
                    ("War Banner", "spiritReservationFlat"): 0}  # (SQUIRE2, U147: 60 in place of its own 30)
    assert all(m["group"] == 3 for m in mods if m.get("kind") == "SkillData")
    assert len(notes) == 1 and "constant" in notes[0]["label"]
    assert r10_gemr1.enduring_legacy_for(build, {r10_gemr1.ENDURING_LEGACY_ENTRY}) == ([], [])


def test_enduring_legacy_off_under_05(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: False)
    build = SimpleNamespace(call=lambda *a, **k: _el_rows())
    assert r10_gemr1.enduring_legacy_banners(build) == {}
    assert r10_gemr1.enduring_legacy_for(build) == ([], [])


def test_banner_share_takes_a_constant_banner_as_always_up(monkeypatch):
    # (R10 GEMR3) the banner box: an Enduring Legacy Banner stands the whole fight; beside a placed one, the box keeps
    # the placed one's (lower) share, as before
    constant = {"name": "War Banner", "uses": 0.0, "duration": 0.0, "stay": 1.0, "linger": 0.0, "constant": True,
                "how": "War Banner in Enduring Legacy", "stay_how": "", "linger_how": ""}
    placed = {"name": "Dread Banner", "uses": 0.02, "duration": 10.0, "stay": 1.0, "linger": 0.0, "how": "Glory",
              "stay_how": "", "linger_how": ""}
    monkeypatch.setattr(conditions, "banner_limit", lambda texts: (1.0, "1 per type"))
    me = SimpleNamespace(banner_placements=lambda banners: ([constant], []))
    up, how = conditions.Conditions._banner_share(me, ["War Banner"])
    assert up == 1.0 and "Enduring Legacy" in how
    me = SimpleNamespace(banner_placements=lambda banners: ([constant, placed], []))
    monkeypatch.setattr(conditions, "banner_limit", lambda texts: (2.0, "1 per type"))
    up, _ = conditions.Conditions._banner_share(me, ["War Banner", "Dread Banner"])
    assert up == pytest.approx(0.2)


def test_enduring_legacy_scale_for_the_hand_banner_models():
    # (R10 GEMR3) War Banner's hand Attack Speed / Dread Banner's lines take Enduring Legacy's less Aura Magnitudes
    build = SimpleNamespace(call=lambda *a, **k: _el_rows())
    assert r10_gemr1.enduring_legacy_scale(build, "War Banner") == pytest.approx(0.5)
    assert r10_gemr1.enduring_legacy_scale(build, "Dread Banner") == 1.0
    assert r10_gemr1.enduring_legacy_scale(build, "War Banner", {"War Banner": {"aura": -69}}) == pytest.approx(0.31)


def test_escalating_mean_ramp():
    # (R10 GEMR3) +5% a second up to 20%: the time average over one life
    assert r10_gemr1.escalating_mean(5, 20, 2.0) == pytest.approx(5.0)
    assert r10_gemr1.escalating_mean(5, 20, 4.0) == pytest.approx(10.0)
    assert r10_gemr1.escalating_mean(5, 20, 20.0) == pytest.approx(18.0)
    assert r10_gemr1.escalating_mean(5, 20, None) == 20.0
    assert r10_gemr1.escalating_mean(0, 20, 10.0) == 0.0


def test_escalating_totems_on_the_totems_skills(monkeypatch):
    # (R10 GEMR3) the stats on the summoner's row; the Speed INC (Totem keyword) on the group's totem skill, at the
    # summoner's mean lifetime from totem_deaths
    stats = {r10_gemr1.ESCALATING_PER_STAT: 5, r10_gemr1.ESCALATING_CAP_STAT: 20}
    rows = {"skills": [{"name": "Shockwave Totem", "group": 1, "supportStats": stats},
                       {"name": "Shockwave Slam", "group": 1, "supportStats": {}},
                       {"name": "Raise Shield", "group": 2, "supportStats": {}}]}
    build = SimpleNamespace(call=lambda *a, **k: rows)
    mods, notes = r10_gemr1.escalating_totems_for(build, lambda out: out.update(lives={"Shockwave Totem": 20.0}))
    assert len(mods) == 1 and mods[0]["skill"] == "Shockwave Slam" and mods[0]["group"] == 1
    assert mods[0]["name"] == "Speed" and mods[0]["type"] == "INC" and mods[0]["value"] == pytest.approx(18.0)
    assert mods[0]["keywordFlags"] == ["Totem"] and "20.00 s" in notes[0]["basis"]
    mods, notes = r10_gemr1.escalating_totems_for(build, lambda out: None)  # (A67-372: no source: 0, never the cap)
    assert mods == [] and "0 (no source)" in notes[0]["basis"]
    mods, notes = r10_gemr1.escalating_totems_for(build, lambda out: out.update(
        rows={"Shockwave Totem": {"name": "Shockwave Totem", "totemDuration": 20.0}}))
    assert mods[0]["value"] == pytest.approx(18.0) and "20.00 s duration" in notes[0]["basis"]
    assert r10_gemr1.escalating_totems_for(build, lambda out: None, {r10_gemr1.ESCALATING_ENTRY}) == ([], [])
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert r10_gemr1.escalating_totems_for(build, lambda out: None) == ([], [])


def test_totem_deaths_gives_lives():
    # (R10 GEMR3) models.totem_deaths' lives: kept up / deaths a second
    from builder.search import models
    skill = SimpleNamespace(name="Shockwave Totem", totem_limit=2, totem_limit_own=2, group=1)
    lives: dict = {}
    models.totem_deaths([skill], skill, {"Shockwave Totem": {"totemDuration": 20.0}}, lives=lives)
    assert lives["Shockwave Totem"] == pytest.approx(20.0)


def test_escalating_mean_random_lives():
    # (R10 GEMR3) lives ending at random (k) or at the duration: the renewal average, above the fixed-life one
    fixed = r10_gemr1.escalating_mean(5, 20, 2.59)
    rand = r10_gemr1.escalating_mean_random(5, 20, (1 - math.exp(-0.385 * 15.61)) / 0.385, 15.61)
    assert fixed == pytest.approx(6.475, abs=0.01) and rand == pytest.approx(10.2, abs=0.2) and rand > fixed
    assert r10_gemr1.escalating_mean_random(5, 20, 15.61, 15.61) == pytest.approx(r10_gemr1.escalating_mean(5, 20, 15.61))
    assert r10_gemr1.escalating_mean_random(5, 20, 15.0, 15.61) <= 20.0


def test_font_of_anger_reaches_minions_in_its_font(monkeypatch):
    # (R10 GEMR3) Font of Anger: Allies exclude you; a minion copy in the 4 m Font at the boss gains 15% as extra Fire
    from builder.search import models
    rows = {"skills": [{"name": "Shockwave Totem", "group": 1,
                        "supportStats": {r10_gemr1.FONT_OF_ANGER_STAT: 15, r10_gemr1.FONT_OF_ANGER_RADIUS_STAT: 40}}]}
    build = SimpleNamespace(call=lambda what, **k: {"input": {"enemyDistance": 80}} if what == "getConfig" else rows)
    zombie = SimpleNamespace(name="Raise Zombie", group=3, summon={"limit": 3})
    archer = SimpleNamespace(name="Skeletal Archer", group=4, summon={"limit": 2})
    totem = SimpleNamespace(name="Shockwave Totem", group=1, summon=None)
    table = {("Raise Zombie", 3): {"minionMelee": True, "minionRange": 15},
             ("Skeletal Archer", 4): {"minionMelee": False, "minionRange": 400}}
    monkeypatch.setattr(models, "copy_get", lambda rows, name, group=None: (rows or {}).get((name, group)))
    monkeypatch.setattr(models, "minion_pack_offset", lambda name, apart: (0.0, ""))
    mods, notes = r10_gemr1.font_of_anger_for(build, [zombie, archer, totem], lambda: table)
    assert [(m["skill"], m["group"], m["scale"]) for m in mods] == [("Raise Zombie", 3, 15)]
    assert mods[0]["line"] == r10_gemr1.FONT_OF_ANGER_LINE and "Skeletal Archer" in notes[0]["basis"]
    mods, notes = r10_gemr1.font_of_anger_for(build, [totem], lambda: {})
    assert mods == [] and "no minion" in notes[0]["value"]
    assert r10_gemr1.font_of_anger_for(build, [zombie], lambda: table, {r10_gemr1.FONT_OF_ANGER_ENTRY}) == ([], [])


def test_galvanising_reader_knows_the_1_0_names():
    # (R10 GEMR3) the preview reader keyed on "Galvanising Blades" only: 1.0's I (3%) and II (4%) now read too
    from builder.preview import supports
    assert supports.GALVANISING_10["Galvanising Blades I"] == 3.0
    assert supports.GALVANISING_10["Galvanising Blades II"] == 4.0
    assert supports.GALVANISING_10[supports.GALVANISING] == supports.GALVANISING_MORE


def test_growing_storm_radius_scales():
    # (R10 GEMR3) +10% increased area a second up to 100%: the radius x sqrt(mean / harmonic mean area factor)
    assert r10_gemr1.growing_storm_scale(10, 100, 10, "mean") == pytest.approx(math.sqrt(1.5))
    assert r10_gemr1.growing_storm_scale(10, 100, 10, "harmonic") == pytest.approx(math.sqrt(10 / (10 * math.log(2))))
    assert r10_gemr1.growing_storm_scale(10, 100, 20, "mean") == pytest.approx(math.sqrt(1.75))
    assert r10_gemr1.growing_storm_scale(10, 100, 20, "harmonic") == pytest.approx(math.sqrt(20 / (10 * math.log(2) + 5)))
    assert r10_gemr1.growing_storm_scale(10, 100, 10, "mean", 2.0) == pytest.approx(math.sqrt(1.25))  # (other increases)
    assert r10_gemr1.growing_storm_scale(0, 100, 10) == 1.0


def test_growing_storm_stats_by_group(monkeypatch):
    rows = {"skills": [{"name": "Firestorm", "group": 2, "supportStats": {r10_gemr1.GROWING_PER_STAT: 10,
                                                                         r10_gemr1.GROWING_CAP_STAT: 100}},
                       {"name": "Tornado", "group": 3, "supportStats": {}}]}
    build = SimpleNamespace(call=lambda *a, **k: rows)
    assert r10_gemr1.growing_storm_stats(build, 2) == (10, 100)
    assert r10_gemr1.growing_storm_stats(build, 3) is None
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert r10_gemr1.growing_storm_stats(build, 2) is None


def test_enduring_legacy_any_scale_for_the_banners_also_grant_lines():
    # (AUDIT98 A67-366, LOW) "Banners also grant ...": full while any Banner is placed by itself, else Enduring Legacy's
    build = SimpleNamespace(call=lambda *a, **k: _el_rows())
    assert r10_gemr1.enduring_legacy_any_scale(build, ["War Banner"]) == pytest.approx(0.5)
    assert r10_gemr1.enduring_legacy_any_scale(build, ["War Banner", "Dread Banner"]) == 1.5  # (U146: each)
    assert r10_gemr1.enduring_legacy_any_scale(build, []) == 1.0


def test_break_posture_side_fill_skips_the_mains_own_events(monkeypatch):
    """AUDIT98 NIT: a side group's fill counts the boss's Full Breaks less the main's own Full Break events."""
    monkeypatch.setattr(rules10, "on", lambda: True)
    groups = [{"index": 1, "gems": [{"name": "Sunder"}, {"name": "Break Posture"}]},
              {"index": 2, "gems": [{"name": "Armour Breaker"}, {"name": "Break Posture"}]}]
    stats = {"_full_break_rate": 0.05, "_break_rate_all": 1000.0, "_break_side_scale": 1.0,
             "_break_cycle": (8.0, 12.0, 0.02), "_break_others": [("Armour Breaker", 250.0, "x")]}
    out = {who: rate for who, rate, _, _ in r10_gemr1.posture_dazes(groups, 1, stats)}
    assert out["Armour Breaker"] == pytest.approx(0.03 * 0.25)
    assert out["the main skill"] == pytest.approx(0.03 * 0.75 + 0.02)


def test_hyrri_one_mod_per_group_and_skill(monkeypatch):
    """AUDIT98 NIT: two rows of one skill in one group (two parts) give one mod."""
    monkeypatch.setattr(rules10, "on", lambda: True)
    row = {"name": "Lightning Arrow", "group": 3, "supportStats": {r10_gemr1.HYRRI_STAT: -20}}
    build = SimpleNamespace(call=lambda *a, **k: {"skills": [row, dict(row)]})
    mods, notes = r10_gemr1.hyrri_for(build)
    assert len(mods) == 1 and len(notes) == 1


def _dt_build(lines, rage=None, max_rage=30.0):
    from builder.preview import stealth
    groups = {"groups": [{"index": 1, "gems": [{"name": "Twister"}, {"name": r10_gemr1.DARK_TORTURE}]},
                         {"index": 2, "gems": [{"name": stealth.GRIM_BARGAIN, "level": 20}]}]}

    def call(name, **k):
        if name == "groups":
            return groups
        if name == "sourceLines":
            return {"lines": [{"text": t} for t in lines]}
        if name == "getConfig":
            return {"input": {"multiplierRage": rage} if rage is not None else {}}
        if name == "stats":
            return {"MaximumRage": max_rage}
        return {}
    return SimpleNamespace(call=call)


def test_dark_torture_valour_and_rage(monkeypatch):
    """AUDIT98 A67-365 (an OVERCOUNT): no Darkness with Valour held; Rage held cuts the room for it."""
    from builder.search import models, valour
    from builder.preview import stealth, assassin
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(models, "crits_per_second", lambda st: 2.0)
    monkeypatch.setattr(assassin, "dark_fortune_regen", lambda b: 0.0)
    monkeypatch.setattr(stealth, "ambush_inputs", lambda b: {"consume": 0.0, "damage": 0.0})
    main = SimpleNamespace(group=1, name="Twister")
    stats = {"Speed": 2.0, "_main_share": 1.0}
    monkeypatch.setattr(valour, "blocks_rage", lambda lines, *a, **k: "VALOUR" in lines)
    mods, notes = r10_gemr1.dark_torture_for(_dt_build(["VALOUR"]), main, stats, [])
    assert mods == [] and notes[0]["value"] == 0 and "Valour" in notes[0]["basis"]
    _, free = r10_gemr1.dark_torture_for(_dt_build([]), main, stats, [])
    _, half = r10_gemr1.dark_torture_for(_dt_build([], rage=15), main, stats, [])
    _, full = r10_gemr1.dark_torture_for(_dt_build([], rage=30), main, stats, [])
    assert free[0]["value"] > 0 and half[0]["value"] == pytest.approx(free[0]["value"] / 2, rel=1e-3)
    assert "Rage held" in half[0]["basis"] and full[0]["value"] == 0


def test_galvanising_two_groups_keep_the_best_not_the_sum():
    """AUDIT99 NIT: Galvanising in two groups adds only the best group's more (the source keeps one mod)."""
    import inspect
    from builder.preview import supports
    src = inspect.getsource(supports)
    block = src.split("galv_best = None", 1)[1].split("NOTE_ONLY.items()", 1)[0]
    assert "mods.append(galv_best[1])" in block and "mods.append(models.line" not in block


def test_growing_storm_side_reads_its_own_area():
    """AUDIT99 A67-380: a side storm reads its useRates row's AreaOfEffectMod, not M = 1."""
    import inspect
    from builder.search import assumptions
    src = inspect.getsource(assumptions)
    assert 'prow.get("AreaOfEffectMod")' in src
    # with its own increases (M = 2) the same growth gives a smaller radius gain than at M = 1
    assert r10_gemr1.growing_storm_scale(10, 100, 10, "mean", 2.0) < r10_gemr1.growing_storm_scale(10, 100, 10, "mean", 1.0)


# (R10 GEMR4) Fangs of Agnar: Slam + 2 Swings + the crystals the Slam destroys within reach of the boss
def _fangs_sets(slam=600.0, crystal=100.0, swing=230.0, slam_r=50, blast_r=50):
    return [{"label": "Slam", "TotalDPS": slam, "AreaOfEffectRadius": slam_r},
            {"label": "Crystal", "TotalDPS": crystal, "AreaOfEffectRadius": blast_r},
            {"label": "Swing", "TotalDPS": swing, "AreaOfEffectRadius": 25}]


def test_gemr4_fangs_crystals_geometry():
    from builder.search import r10_gemr1 as g
    # 10 crystals a wall at 45 degrees, the Slam's 5 m around a boss 1.6 m ahead: the first 8 (s <= ~6.0 m)
    assert g.fangs_crystals(10, 5.0, 5.0, 1.6) == 8
    assert g.fangs_crystals(10, 5.0, 2.0, 1.6) < 8  # (the 2 m secondary-radius row: fewer)
    assert g.fangs_crystals(10, 50.0, 50.0, 1.6) == 10
    assert g.fangs_crystals(0, 5.0, 5.0, 1.6) == 0


def test_fix3_fangs_crystals_explode_at_their_own_radius(monkeypatch):
    """U417: the Crystal set's own radius is 2 m; the 5 m is the Slam's, handed down (the row)."""
    from builder.search import r10_gemr1 as g
    mods, notes = g.fangs_of_agnar_model("Fangs of Agnar", "Slam", _fangs_sets(), boss_r=0.3)
    n = 2 * g.fangs_crystals(10, 5.0, 2.3, 1.9)
    assert 0 < n < 16 and f"({n} crystal explosions" in notes[0]["value"] and "or 5.0 m, the tooltip's" in notes[0]["basis"]
    assert abs(mods[0]["value"] - 100 * ((600 + 460 + n * 100) / 600 - 1)) < 0.05
    # your area modifiers widen it as they widen PoB's 5 m
    wide, _ = g.fangs_of_agnar_model("Fangs of Agnar", "Slam", _fangs_sets(blast_r=100), boss_r=0.3)
    assert wide[0]["value"] > mods[0]["value"]
    monkeypatch.setattr(g, "FANGS_OWN_RADIUS", False)
    assert "(16 crystal explosions" in g.fangs_of_agnar_model("Fangs of Agnar", "Slam", _fangs_sets(), boss_r=0.3)[1][0]["value"]


def test_gemr4_fangs_of_agnar_model(monkeypatch):
    from builder.search import models, r10_gemr1 as g
    monkeypatch.setattr(g, "FANGS_OWN_RADIUS", False)  # (the 5 m reading; since U417 the crystals' own 2 m is the headline)
    mods, notes = g.fangs_of_agnar_model("Fangs of Agnar", "Slam", _fangs_sets())
    assert len(mods) == 1 and mods[0]["tag"] == g.FANGS_ENTRY
    # 16 crystals (8 a wall): (600 + 2 x 230 + 16 x 100) / 600
    assert abs(mods[0]["value"] - 100 * ((600 + 460 + 1600) / 600 - 1)) < 0.05
    assert mods[0][models.HIT_CUT_PER_USE] == 1 + 2 + 16
    assert "16 crystal explosions" in notes[0]["value"]
    # scored on the Swing set: the same use, over the Swing's DPS
    mods2, _ = g.fangs_of_agnar_model("Fangs of Agnar", "Swing", _fangs_sets())
    assert abs(mods2[0]["value"] - 100 * ((600 + 460 + 1600) / 230 - 1)) < 0.5
    # a longer wall (+50%: 15 a wall) adds nothing while the Slam's 5 m is the limit; with a wider Slam it adds
    longer, _ = g.fangs_of_agnar_model("Fangs of Agnar", "Slam", _fangs_sets(), wall_pct=50)
    assert longer[0]["value"] == mods[0]["value"]
    wide, _ = g.fangs_of_agnar_model("Fangs of Agnar", "Slam", _fangs_sets(slam_r=80, blast_r=80))
    wide_long, _ = g.fangs_of_agnar_model("Fangs of Agnar", "Slam", _fangs_sets(slam_r=80, blast_r=80), wall_pct=50)
    assert wide_long[0]["value"] > wide[0]["value"] > mods[0]["value"]
    # not Fangs, a set missing, forbidden: nothing
    assert g.fangs_of_agnar_model("Rolling Slam", "Slam", _fangs_sets()) == ([], [])
    assert g.fangs_of_agnar_model("Fangs of Agnar", "Slam", _fangs_sets()[:2]) == ([], [])
    assert g.fangs_of_agnar_model("Fangs of Agnar", "Slam", _fangs_sets(), forbidden={g.FANGS_ENTRY}) == ([], [])


# (R10 GEMR4) Lundara's Gale: Gales a second from the storm's own uses, Duration and the 2.5 s repeat interval
def test_gemr4_gale_hits():
    from builder.search import r10_gemr1 as g
    head, every = g.gale_hits(5, 2.0, 0.5, 0.3, 1.0)
    assert 1.0 < head < 4.0 and every == 4  # (GEMR5, RESEARCH116 C14: one 0.66 s lock a Gale: at most 4 in 2 s)
    assert g.gale_hits(2, 2.0, 0.5, 0.3, 1.0)[1] == 2  # (fewer twisters than the lock's slots: each once)
    assert g.gale_hits(5, 2.0, 0.5, 0.3, 0.0)[0] == 1.0  # (the boss gone from their roam space: the first hit only)
    assert g.gale_hits(5, 0.5, 0.5, 0.3, 1.0)[0] == 1.0  # (shorter than one interval: one hit)


def test_gemr4_lundaras_gale_model():
    from builder.search import r10_gemr1 as g
    # a side storm cast once per its 6 s Duration: lives 6 s, a Gale at 2.5 and 5.0 s: 2 a storm, 1/6 storms a second
    dps, note = g.lundaras_gale_model("Firestorm", 1 / 6, 6.0, 1.0, 100.0, 1.5, 5)
    assert abs(dps - (1 / 6) * 2 * 1.5 * 100.0) < 1e-9 and note["entry"] == g.LG_ENTRY
    # a main storm recast every 2.17 s (Limit 1): each lives 2.17 s, under one 2.5 s interval: no Gale
    dps2, note2 = g.lundaras_gale_model("Firestorm", 0.46, 6.0, 1.0, 100.0, 1.5, 5)
    assert dps2 == 0.0 and "first Gale at once" in note2["basis"]
    # Cooldown Recovery +30%: the interval 1.92 s: one Gale a storm then
    dps3, _ = g.lundaras_gale_model("Firestorm", 0.46, 6.0, 1.3, 100.0, 1.5, 5)
    assert abs(dps3 - 0.46 * 1 * 1.5 * 100.0) < 1e-9
    # a Limit of 2: each lives min(6, 2 / 0.46) = 4.35 s: one Gale each
    dps4, _ = g.lundaras_gale_model("Firestorm", 0.46, 6.0, 1.0, 100.0, 1.5, 5, limit=2)
    assert abs(dps4 - 0.46 * 1.5 * 100.0) < 1e-9
    assert g.lundaras_gale_model("Firestorm", 0.0, 6.0, 1.0, 100.0, 1.5, 5) == (0.0, None)


# (R10 GEMR4) Resilient Shades: 50% more Life on the supported groups' Shades, by the share of Shade-making groups
def test_gemr4_resilient_shades_life():
    from builder.search import r10_gemr1 as g
    ctx = SimpleNamespace(gems={"Shroud": {"skillTypes": ["Spell", "CreatesShades"]},
                                "Bloodstalker": {"skillTypes": ["CreatesShades"]}, "Spark": {"skillTypes": ["Spell"]}})
    def build(groups):
        return SimpleNamespace(ctx=ctx, groups=lambda: groups)
    shroud = {"enabled": True, "skills": [{"name": "Shroud"}],
              "gems": [{"name": "Shroud"}, {"name": "Resilient Shades II"}]}
    stalker = {"enabled": True, "skills": [{"name": "Bloodstalker"}], "gems": [{"name": "Bloodstalker"}]}
    spark = {"enabled": True, "skills": [{"name": "Spark"}], "gems": [{"name": "Spark"}, {"name": "Resilient Shades I"}]}
    assert g.resilient_shades_life(build([shroud]))[0] == pytest.approx(1.5)
    assert g.resilient_shades_life(build([shroud, stalker]))[0] == pytest.approx(1.25)
    assert g.resilient_shades_life(build([stalker, spark]))[0] == 1.0  # (not on a Shade maker: nothing)
    off = {**shroud, "gems": [{"name": "Shroud"}, {"name": "Resilient Shades II", "enabled": False}]}
    assert g.resilient_shades_life(build([off]))[0] == 1.0


# (R10 GEMR5) See Red: the boss Bleeding from a supported skill attacks 15% faster: an enemy Speed INC at its attack share
def test_gemr5_see_red_model():
    from builder.search import pobafix4, r10_gemr1 as g
    mods, notes = g.see_red_model(0.8, 0.5, "x", "y")
    assert len(mods) == 1 and mods[0]["name"] == "Speed" and mods[0]["type"] == "INC" and mods[0]["enemy"]
    assert mods[0]["value"] == pytest.approx(15 * 0.5 * 0.8)
    assert g.see_red_model(0.0, 0.5, "x", "y")[0] == []  # (no Bleed from a supported skill: no drawback)
    assert g.see_red_model(1.5, 2.0, "x", "y")[0][0]["value"] == pytest.approx(15.0)  # (clamped)
    share, _ = g.see_red_attack_share("Olroth, Origin of the Fall")
    assert share == pytest.approx(pobafix4.ATTACK_SHARE["Olroth, Origin of the Fall"][0])
    assert g.see_red_attack_share("Pinnacle")[0] == max(v[0] for v in pobafix4.ATTACK_SHARE.values())


def test_gemr5_see_red_groups(monkeypatch):
    from builder.search import r10_gemr1 as g
    main = {"index": 1, "enabled": True, "gems": [{"name": "Boneshatter"}]}
    side = {"index": 2, "enabled": True, "gems": [{"name": "Rake"}, {"name": "See Red"}]}
    row = {"name": "Rake", "speed": 2.0, "triggered": True, "HitChance": 50.0, "BleedDPS": 10.0}
    build = SimpleNamespace(groups=lambda: [main, side], main_group=lambda: main,
                            call=lambda *a, **k: {"rates": [row]}, ctx=None)
    mods, notes = g.see_red(build, "Boneshatter")
    up = 1 - math.exp(-1.0 * conditions.AILMENT_DURATION["Bleed"] * 1.5)
    assert mods[0]["value"] == pytest.approx(round(15 * g.see_red_attack_share("x")[0] * up, 4), abs=1e-3)
    no_bleed = SimpleNamespace(groups=lambda: [main, side], main_group=lambda: main,
                               call=lambda *a, **k: {"rates": [{**row, "BleedDPS": 0}]}, ctx=None)
    assert g.see_red(no_bleed, "Boneshatter")[0] == []
    plain = SimpleNamespace(groups=lambda: [main], main_group=lambda: main, call=None, ctx=None)
    assert g.see_red(plain, "Boneshatter") == ([], [])


# (R10 GEMR5) Sevira's Malice: consumed Freezes inflict 60% of the hit as Corrupted Blood, drained by other damage only
def test_gemr5_seviras_malice_model():
    from builder.search import models, r10_gemr1 as g
    # no Freeze from another source: nothing
    assert g.seviras_malice_model(0.0, 2.0, 4.0, 1000.0, 5000.0, 3000.0, 1e6, 0.0)[0] == 0.0
    # no other damage: the pool never drains
    added, note = g.seviras_malice_model(0.2, 2.0, 4.0, 1000.0, 3000.0, 3000.0, 1e6, 0.0)
    assert added == 0.0 and "never" in note["basis"]
    added, note = g.seviras_malice_model(0.2, 2.0, 4.0, 1000.0, 5000.0, 3000.0, 1e6, 0.0)
    inflict = 0.2 * (1 - math.exp(-8.0)) * 0.6 * 1000.0
    assert note["cb_inflict"] == pytest.approx(inflict)
    f = 2000.0 / 5000.0
    expect = models.corrupted_blood_extra(inflict, 2000.0, 1e6 * f, 0.0)[0]
    assert added == pytest.approx(expect) and added > 0
    # beside another source in the one pool: only the gain over it
    both, _ = g.seviras_malice_model(0.2, 2.0, 4.0, 1000.0, 5000.0, 3000.0, 1e6, 0.0, other_inflict=500.0)
    alone = models.corrupted_blood_extra(500.0, 2000.0, 1e6 * f, 0.0)[0]
    assert both == pytest.approx(models.corrupted_blood_extra(500.0 + inflict, 2000.0, 1e6 * f, 0.0)[0] - alone)


# (R10 GEMR5) Silas' Hunger: every Strike use Vampirically Boosted; 10% of your Life as Corrupted Blood on you a hit
def test_gemr5_silas_hunger(monkeypatch):
    from builder.search import boss_hits, r10_gemr1 as g, r10_models10
    ctx = SimpleNamespace(gems={"Ice Strike": {"skillTypes": ["Attack", "MeleeSingleTarget"]},
                                "Boneshatter": {"skillTypes": ["Attack", "Melee", "Slam"]}})
    def build(skill, gems, harvest=0.0):
        group = {"skills": [{"name": skill}], "mainActiveSkill": 1, "gems": [{"name": skill}] + gems}
        return SimpleNamespace(ctx=ctx, main_group=lambda: group, blood_harvest=harvest)
    held = build("Ice Strike", [{"name": "Silas' Hunger"}])
    assert g.silas_hunger_main(held) == "Ice Strike"
    assert g.silas_hunger_main(build("Boneshatter", [{"name": "Silas' Hunger"}])) is None  # (not a Strike)
    assert g.silas_hunger_main(build("Ice Strike", [{"name": "Silas' Hunger", "enabled": False}])) is None
    assert g.silas_hunger_share(held, "Ice Strike")[0][0] == 1.0
    assert g.silas_hunger_share(held, "Spark") == []
    mods, notes = g.silas_hunger_mods(held)
    assert {(m["name"], m["type"], m["value"]) for m in mods} == {
        ("PhysicalDamage", "MORE", r10_models10.VAMPIRIC_MORE_PHYS), ("PhysicalDamageLifeLeech", "BASE", 30.0)}
    half, _ = g.silas_hunger_mods(build("Ice Strike", [{"name": "Silas' Hunger"}], harvest=0.4))
    assert half[0]["value"] == pytest.approx(30.0 * 0.6)  # (Feasting Blade's Harvest boosts 40% already: one boost)


def test_gemr5_self_corrupted_blood_pool():
    from builder.search import boss_hits
    stats = {"_boss": "Arbiter of Ash", "Life": 1000.0, boss_hits.SELF_CB_FIELD: 300.0}
    if boss_hits.corrupted_blood("Arbiter of Ash"):
        pytest.skip("this preset carries the boss's own Corrupted Blood")
    extra, how = boss_hits.corrupted_blood_loss_10(stats, 1.0, 200.0)
    assert extra == pytest.approx(200.0) and "Silas" in how  # (more inflicted than Life lost: every loss doubled)
    extra, _ = boss_hits.corrupted_blood_loss_10(stats, 1.0, 500.0)
    assert extra == pytest.approx(300.0)  # (at most what is inflicted)
    assert boss_hits.corrupted_blood_loss_10({**stats, boss_hits.SELF_CB_FIELD: 0.0}, 1.0, 200.0) == (0.0, "")


# (R10 GEMR5) Bloodthirst: 6 Rage on the main's hits against the Bleeding boss, in the Rage model's own sources
def test_gemr5_bloodthirst():
    from builder.search import r10_gemr1 as g
    group = {"gems": [{"name": "Boneshatter"}, {"name": "Bloodthirst"}]}
    build = SimpleNamespace(main_group=lambda: group)
    stats = {"Speed": 1.0, "HitChance": 100.0, "BleedChancePerHit": 100.0, "BleedDuration": 5.0}
    got = g.bloodthirst_rage(build, "Boneshatter", stats)
    assert len(got) == 1 and got[0][2] == 6.0
    bleeding = conditions.ailment_uptime(stats, "Bleed")
    assert got[0][1] == pytest.approx(1.0 * bleeding)
    fast = g.bloodthirst_rage(build, "Boneshatter", {**stats, "Speed": 9.0})
    assert fast[0][1] == pytest.approx(2.0)  # (one Rage-gaining Hit every 0.5 s)
    assert g.bloodthirst_rage(build, "Boneshatter", {**stats, "BleedChancePerHit": 0.0})[0][1] == 0.0
    assert g.bloodthirst_rage(SimpleNamespace(main_group=lambda: {"gems": [{"name": "Boneshatter"}]}),
                              "Boneshatter", stats) == []
    assert g.bloodthirst_mods(build)[0]["name"] == "Condition:CanGainRage"
    held, how = conditions.rage_held([], {**stats, "MaximumRage": 30.0, "_bloodthirst_rage": got})
    assert held > 0 and "Bloodthirst" in how
    assert conditions.rage_held([], {**stats, "MaximumRage": 30.0})[0] == 0.0


def test_gemr5_breaking_pin(monkeypatch):
    from builder.search import models
    rate, how = r10_gemr1.breaking_pin_model(1639.0, 2.0, 1.0, 0.25, "x")
    assert rate == pytest.approx(1639 * 3 * 0.25) and "Breaking Pin" in how
    assert r10_gemr1.breaking_pin_model(1639.0, 2.0, 0.0, 0.0, "")[0] == 0.0
    monkeypatch.setattr(models, "immobilised_share", lambda stats, ailment: (0.5, "pinned") if ailment == "Pin" else (0, ""))
    stats = {"Speed": 2.0, "HitChance": 100.0, "_side_hits": (1.0, 0.0, "")}
    got = r10_gemr1.breaking_pin(stats, 1000.0)
    assert got[0] == pytest.approx(1000 * models.hits_per_second(models.at_main_share(stats, raise_hits=True)) * 0.5
                                   + 1000 * 1.0 * 0.5)
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert r10_gemr1.breaking_pin(stats, 1000.0) == (0.0, "")
    # it joins the Armour Break model: the boss gets Fully Broken part of the fight
    up, basis = conditions._armour_broken([], {"_enemy_armour": 10000.0, "_pin_break": (2000.0, "Breaking Pin: t")})
    assert up > 0 and "Breaking Pin" in basis
    assert conditions._armour_broken([], {"_enemy_armour": 10000.0}) == (0.0, "")


def test_gemr5_breaking_pin_level(monkeypatch):
    from builder.search import models
    group = {"gems": [{"name": "Boneshatter", "level": 20, "support": False, "enabled": True},
                      {"name": "Breaking Pin", "level": 1, "support": True, "enabled": True}]}
    assert r10_gemr1.supported_level(group) == 20
    assert r10_gemr1.breaking_pin_amount(group, 1.0)[0] == 1639.0  # (PoB reads level 1: 1)
    assert r10_gemr1.breaking_pin_amount({"gems": [{"name": "X", "level": 21, "support": False}]}, 1.0)[0] == 1748.0
    assert r10_gemr1.breaking_pin_amount(None, 1.0)[0] == 1.0
    monkeypatch.setattr(models, "immobilised_share", lambda stats, ailment: (0.5, "pinned"))
    rate, how = r10_gemr1.breaking_pin({"Speed": 1.0, "HitChance": 100.0}, 1.0, group)
    assert rate == pytest.approx(1639 * models.hits_per_second(
        models.at_main_share({"Speed": 1.0, "HitChance": 100.0}, raise_hits=True)) * 0.5)
    assert "level 20" in how


def test_gemr5_cloud_of_vipers():
    g = r10_gemr1
    assert g.viper_bites() == pytest.approx(2.0)  # (min(1 / 0.33, 2 Vipers / 1 s))
    dps, inside = g.cloud_of_vipers_model(10.0, 0.5, 4.0)
    assert inside == 1.0 and dps == pytest.approx(20.0)
    dps, inside = g.cloud_of_vipers_model(10.0, 0.1, 4.0)
    assert inside == pytest.approx(0.4) and dps == pytest.approx(8.0)
    assert g.cloud_seconds("Gas Arrow", {})[0] == 4.0
    assert g.cloud_seconds("Poison Trap", {"Duration": 3.0})[0] == 3.0

    class B:
        def __init__(self, gems, skills):
            self.g = {"index": 1, "enabled": True, "gems": gems, "skills": skills}

        def main_group(self):
            return self.g

        def call(self, what, **kw):
            assert what == "useRates" and kw["actives"] == [2]
            return {"rates": [{"speed": 0.5, "TotalDPS": 5.0}]}

    skills = [{"name": "Gas Arrow", "attack": True, "projectileAttack": True},
              {"name": "Cloud of Vipers", "id": "CloudOfVipersAttackPlayer"},
              {"name": "Cloud of Vipers", "id": "CloudOfVipersSpellPlayer"}]
    build = B([{"name": "Gas Arrow"}, {"name": "Cloud Of Vipers"}], skills)
    dps, notes = g.cloud_of_vipers(build, {"Speed": 1.0}, SimpleNamespace(attack=True))
    assert dps == pytest.approx(10.0 * 2.0) and "attack" in notes[0]["basis"]
    assert g.cloud_of_vipers(B([{"name": "Gas Arrow"}], skills), {"Speed": 1.0}) == (0.0, [])
    spell = B([{"name": "Gas Arrow"}, {"name": "Cloud Of Vipers"}], skills)
    spell.call = lambda what, **kw: {"rates": [{"speed": 1.0, "TotalDPS": 3.0}]} if kw["actives"] == [3] else {}
    assert g.cloud_of_vipers(spell, {"Speed": 1.0}, SimpleNamespace(attack=False))[0] == pytest.approx(6.0)


def test_gemr5_darktongue():
    g = r10_gemr1
    assert g.bone_spire_rate(0.1, 2.0, 3.0, 3.0) == pytest.approx(0.3)  # (3 consumes a Pin, 6 hits in it)
    assert g.bone_spire_rate(0.1, 0.5, 3.0, 3.0) == pytest.approx(0.15)  # (1.5 hits during the Pin)
    assert g.bone_spire_rate(0.0, 2.0, 3.0, 3.0) == 0.0
    rate, how = g.bone_spires({"Speed": 1.0, "HitChance": 100.0})
    assert rate == 0.0 and "nothing else Pins" in how

    class B:
        bone_spires = (0.5, "pins")

        def main_group(self):
            return {"index": 1, "gems": [{"name": "Spark"}, {"name": g.DARKTONGUE}],
                    "skills": [{"name": "Spark"}, {"name": "Bone Spire", "id": g.BONE_SPIRE_ID}]}

        def call(self, what, **kw):
            return {"rates": [{"speed": 0, "TotalDPS": 0, "AverageHit": 288.0}]}

    dps, notes = g.darktongue(B(), {})
    assert dps == pytest.approx(144.0) and "PoB itself rates it 0" in notes[0]["basis"]
    plain = B()
    plain.main_group = lambda: {"index": 1, "gems": [{"name": "Spark"}], "skills": []}
    assert g.darktongue(plain, {}) == (0.0, [])


def test_gemr5_dazing_cry():
    base = conditions._dazed([], {"Speed": 1.0, "HitChance": 100.0})
    assert base == (0.0, "")
    got = conditions._dazed([], {"Speed": 1.0, "HitChance": 100.0, "_dazing_cry": 0.1})
    how = " ".join(str(x) for x in got)
    # (0.1 Warcries a second x 4 s Dazed each = 40% of the fight; _box gives the share, and the note names it)
    assert "Dazing Cry" in how and "40%" in how


# (R10 GEMR6) Vampiric Boost's own 30% more Physical / 30% Leech from the timer, flask and Vampirism sources
def test_gemr6_vampiric_extra_math():
    from builder.search import r10_gemr1 as g
    more, leech, v, _ = g.vampiric_extra([(0.25, "a")], 0.0, False, 0.0)
    assert v == pytest.approx(0.25) and more == pytest.approx(7.5) and leech == pytest.approx(7.5)
    more, leech, v, _ = g.vampiric_extra([(0.25, "a"), (0.5, "b")], 0.0, False, 0.0)
    assert v == pytest.approx(1 - 0.75 * 0.5)  # (a use boosted twice counts once)
    # Feasting's Harvest 40% already boosted: total (1 + .3h)(1 + x) = 1 + .3V, Leech only for V - h
    more, leech, v, _ = g.vampiric_extra([(0.5, "a")], 0.4, False, 0.0)
    assert v == pytest.approx(1 - 0.6 * 0.5)
    assert (1 + 0.3 * 0.4) * (1 + more / 100) == pytest.approx(1 + 0.3 * v)
    assert leech == pytest.approx(30 * (v - 0.4))
    # Master at Arms' Determination: its MORE already counted, not its Leech
    more, leech, v, _ = g.vampiric_extra([(0.5, "a")], 0.0, False, 0.2)
    assert (1 + 0.3 * 0.2) * (1 + more / 100) == pytest.approx(1 + 0.3 * v) and leech == pytest.approx(30 * v)
    assert g.vampiric_extra([(0.5, "a")], 0.0, True, 0.0)[:2] == (0.0, 0.0)  # (Silas' Hunger boosts every use)
    assert g.vampiric_extra([], 0.0, False, 0.0)[:2] == (0.0, 0.0)


def test_gemr6_vampiric_extra_mods(monkeypatch):
    from builder.search import r10_gemr1 as g
    ctx = SimpleNamespace(gems={"Ice Strike": {"skillTypes": ["Attack", "MeleeSingleTarget"]},
                                "Boneshatter": {"skillTypes": ["Attack", "Melee", "Slam"]}})

    def build(skill, gems=()):
        group = {"skills": [{"name": skill}], "mainActiveSkill": 1, "gems": [{"name": skill}, *gems]}
        return SimpleNamespace(ctx=ctx, main_group=lambda: group, blood_harvest=0.0)
    sword = ["Your Strikes are Vampirically Boosted once every 6 seconds"]
    strike = SimpleNamespace(name="Ice Strike")
    mods, notes = g.vampiric_extra_mods(build("Ice Strike"), strike, {"Speed": 2.0}, sword)
    s = 1 / 12
    got = {(m["name"], m["type"]): m["value"] for m in mods}
    assert got[("PhysicalDamage", "MORE")] == pytest.approx(30 * s, abs=1e-3)
    assert got[("PhysicalDamageLifeLeech", "BASE")] == pytest.approx(30 * s, abs=1e-3)
    assert "x1.025" in notes[0]["value"]
    # the Vampirism support alone, and stacked with the implicit (independent timers)
    mods, _ = g.vampiric_extra_mods(build("Ice Strike", [{"name": "Vampirism"}]), strike, {"Speed": 2.0}, [])
    assert mods[0]["value"] == pytest.approx(30 * s, abs=1e-3)
    mods, _ = g.vampiric_extra_mods(build("Ice Strike", [{"name": "Vampirism"}]), strike, {"Speed": 2.0}, sword)
    assert mods[0]["value"] == pytest.approx(30 * (1 - (1 - s) ** 2), abs=1e-3)
    assert g.vampiric_extra_mods(build("Boneshatter"), SimpleNamespace(name="Boneshatter"), {"Speed": 2.0},
                                 sword) == ([], [])  # (not a Strike)
    assert g.vampiric_extra_mods(build("Ice Strike"), strike, {"Speed": 2.0}, ["Holyflame? no"]) == ([], [])
    # Silas' Hunger already boosts every use: a note, no mods
    mods, notes = g.vampiric_extra_mods(build("Ice Strike", [{"name": "Silas' Hunger"}]), strike, {"Speed": 2.0}, sword)
    assert mods == [] and "Silas" in notes[0]["basis"]
    assert g.vampirism_share(build("Ice Strike", [{"name": "Vampirism"}]), "Ice Strike", 0.1)[0][0] == 1.0
    assert g.vampirism_share(build("Ice Strike"), "Ice Strike", 1.0) == []


# (R10 GEMR6) Gouge: one Flesh Chunk per Bleed inflicted, at most one each cooldown, x the landings within reach
def test_gemr6_gouge_model():
    from builder.search import r10_gemr1 as g
    assert g.chunk_reach(1.0, 1.5) == 1.0  # (2.5 m: every landing reaches)
    assert g.chunk_reach(0.0, 0.05) == 0.0
    assert g.chunk_reach(0.5, 1.0) == pytest.approx((1.5 ** 2 - 0.01) / (6.25 - 0.01))
    dps, chunks = g.gouge_model(0.41, 1.0, 0.2, 11.4, 1.0)
    assert chunks == pytest.approx(0.41) and dps == pytest.approx(0.41 * 11.4)
    assert g.gouge_model(10.0, 1.0, 0.2, 1.0, 1.0)[1] == pytest.approx(5.0)  # (the 0.2 s cooldown caps it)
    assert g.gouge_model(2.0, 0.25, 0.2, 1.0, 1.0)[1] == pytest.approx(0.5)  # (only the Bleeding hits)
    assert g.gouge_model(2.0, 0.0, 0.2, 1.0, 1.0) == (0.0, 0.0)  # (no Bleed: no chunk)


# (R10 GEMR6) Impaling Blade I / II / III under 1.0: PoB's sword row at its cooldown, then the next landing hit
def test_gemr6_impaling_blade_rate():
    from builder.search import r10_gemr1 as g
    assert g.impaling_blade_rate(0.2, 0.36) == pytest.approx(1 / (5 + 0.5 / 0.36))
    assert g.impaling_blade_rate(0.2, 100.0) == pytest.approx(0.2, rel=1e-3)
    assert g.impaling_blade_rate(0.2, 0.0) == 0.0 and g.impaling_blade_rate(0.0, 1.0) == 0.0
    assert {k: v[1] for k, v in g.IMPALING_BLADES_10.items()} == {
        "Impaling Blade I": 0, "Impaling Blade II": 1, "Impaling Blade III": 3}


# (R10 GEMR6) Sevira's Devotion: a Blood Nova a cooldown on hit, its 25% Life cost into build.sacrifice_life
def test_gemr6_seviras_devotion(monkeypatch):
    from builder.search import models, r10_gemr1 as g
    group = {"index": 1, "enabled": True, "gems": [{"name": "Boneshatter"}, {"name": "Sevira's Devotion"}],
             "skills": [{"name": "Boneshatter"}, {"name": "Blood Nova", "id": "TriggeredBloodNovaPlayer"}]}

    def call(what, **kw):
        if what == "useRates":
            return {"rates": [{"MainHand.AverageHit": 70.0, "hitChanceUse": 100, "cooldown": 4.0}]}
        return {"Life": 1000.0}
    build = SimpleNamespace(main_group=lambda: group, call=call, sacrifice_life=(10.0, "Extraction"))
    monkeypatch.setattr(models, "hits_per_second", lambda s: 0.5)
    monkeypatch.setattr(models, "at_main_share", lambda s, **k: s)
    dps, notes = g.seviras_devotion(build, {})
    rate = 1 / (4.0 + 0.5 / 0.5)
    assert dps == pytest.approx(rate * 70.0) and "Blood Nova" in notes[0]["label"]
    assert build.sacrifice_life[0] == pytest.approx(10.0 + rate * 0.25 * 1000.0)
    assert "Extraction" in build.sacrifice_life[1] and "Sevira" in build.sacrifice_life[1]
    group["gems"] = group["gems"][:1]
    assert g.seviras_devotion(build, {}) == (0.0, [])


# (R10 GEMR7) Grounding Rod: Lightning Bursts = min(1 / cooldown, direct beams x Electrocuted share x the main's fill part)
def test_gemr7_grounding_rod(monkeypatch):
    from builder.search import assumptions as a, models, r10_gemr1 as g
    assert g.grounding_rod_rate(0.3, 2.0, 0.5) == pytest.approx(1.0)
    assert g.grounding_rod_rate(0.3, 20.0, 1.0) == pytest.approx(1 / 0.3)
    assert g.grounding_rod_rate(0.3, 0.0, 1.0) == 0.0 and g.grounding_rod_rate(0.3, 2.0, 0.0) == 0.0
    group = {"index": 1, "enabled": True, "gems": [{"name": "Lightning Arrow"}, {"name": "Grounding Rod"}],
             "skills": [{"name": "Lightning Arrow"}, {"name": "Lightning Burst", "id": "TriggeredLightningBurstPlayer"}]}

    def call(what, **kw):
        if what == "useRates":
            return {"rates": [{"AverageHit": 100.0, "HitChance": 80, "cooldown": 0.3}]}
        return {"ElectrocuteDurationMod": 1.0}
    build = SimpleNamespace(main_group=lambda: group, call=call)
    seen = {}

    def detonator_rate(index, names, exact=frozenset()):
        seen["names"] = set(names)
        return 1.5, "Arc 1.50/s"
    asm = SimpleNamespace(build=build, detonator_rate=detonator_rate)
    monkeypatch.setattr(a, "with_main_share", lambda b, s, m: s)
    monkeypatch.setattr(models, "immobilised_share", lambda s, ail: (0.4, "bar"))
    monkeypatch.setattr(models, "hits_per_second", lambda s: 1.0)
    monkeypatch.setattr(models, "at_main_share", lambda s, **k: s)
    stats = {"ElectrocuteBuildupAvg": 30.0, "_buildup_others": {"Electrocute": 0.1}}
    main = SimpleNamespace(name="Lightning Arrow", group=1)
    dps, notes = g.grounding_rod(asm, main, stats)
    own = 0.3 / (0.3 + 0.1)
    assert dps == pytest.approx(1.5 * 0.4 * own * 80.0)
    assert seen["names"] == {"Arc", "Ball Lightning", "Orb of Storms"} and "Lightning Burst" in notes[0]["label"]
    group["gems"] = group["gems"][:1]
    assert g.grounding_rod(asm, main, stats) == (0.0, [])


# (R10 GEMR7) Eviscerate: Strikes per Frenzy Charge with its ramp, held to the charges reaching it or the flicker pace
def test_gemr7_eviscerate(monkeypatch):
    from builder.search import conditions, r10_gemr1 as g
    f, rate, s = g.eviscerate_factor(1.0, 0.5, 3, 3, 480, 5)
    assert s == 9 and rate == pytest.approx(1.5) and f == pytest.approx(1.5 * (1 + 0.05 * 8 / 2))
    f, rate, s = g.eviscerate_factor(1.0, 10.0, 3, 4, 480, 5)
    assert rate == pytest.approx(5.8) and f == pytest.approx(5.8 * (1 + 0.05 * 11 / 2))
    assert g.eviscerate_factor(1.0, 0.0, 3, 3, 480, 5)[0] == 0.0

    def call(what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": "Eviscerate", "group": 1, "levelStats": {
                "eviscerate_number_of_flickers_per_frenzy_charges_consumed": 4}}]}
        return {"FrenzyChargesMax": 3}
    asm = SimpleNamespace(build=SimpleNamespace(call=call))
    main = SimpleNamespace(name="Eviscerate", group=1)
    monkeypatch.setattr(conditions, "charges_reaching", lambda b, k, n: (0.5, "flow"))
    mods, notes = g.eviscerate_for(asm, main, {"Speed": 1.0, "FrenzyChargesMax": 3})
    assert mods[0]["value"] == pytest.approx((2.0 * (1 + 0.05 * 11 / 2) - 1) * 100, rel=1e-3)
    monkeypatch.setattr(conditions, "charges_reaching", lambda b, k, n: (0.0, "none"))
    mods, notes = g.eviscerate_for(asm, main, {"Speed": 1.0, "FrenzyChargesMax": 3})
    assert mods[0]["value"] == pytest.approx(-100) and notes[0]["value"] == "x0"
    assert g.eviscerate_for(asm, SimpleNamespace(name="Sword Slash", group=1), {"Speed": 1.0}) == ([], [])


# (R10 GEMR7) Kinetic Overload: 10% more per 5% of your Heavy Stun bar, averaged over the bar's climb, less stunned time
def test_gemr7_kinetic_overload(monkeypatch):
    from builder.search import recovery, r10_gemr1 as g
    more, hits = g.kinetic_factor(0.25, 10)
    assert hits == 4 and more == pytest.approx((1 + 1 + 0.1 * 5 + 1 + 0.1 * 10 + 1 + 0.1 * 15) / 4)
    assert g.kinetic_factor(0.0, 10) == (1.0, 0)

    def call(what, **kw):
        return {"skills": [{"name": "Kinetic Overload", "levelStats": {g.KINETIC_STAT: 10}}]}
    asm = SimpleNamespace(build=SimpleNamespace(call=call))
    monkeypatch.setattr(recovery, "_heavy_stun_reads", lambda b, n: ({}, {}, []))
    monkeypatch.setattr(recovery, "heavy_stun_scale", lambda t, s, **k: (1.0, []))
    monkeypatch.setattr(recovery, "heavy_buildups", lambda s, sc: ([(1.0, 0.25)], "hits"))
    monkeypatch.setattr(recovery, "channel_heavy_stun", lambda s, sc: (0.2, 0.1, "stuns"))
    mods, notes = g.kinetic_overload_for(asm, SimpleNamespace(name="Kinetic Overload", group=1))
    assert mods[0]["value"] == pytest.approx((more * 0.8 - 1) * 100, rel=1e-3)
    assert g.kinetic_overload_for(asm, SimpleNamespace(name="Galvanic Rounds", group=1)) == ([], [])


# (R10 GEMR8) Maligaro's Extraction: a blade only from an Impale Extracted off the boss; the Impales come from the build
def test_gemr8_maligaro(monkeypatch):
    from builder.search import r10_gemr1 as g
    assert g.maligaro_factor(1.0, 0.0, 1.0) == 0.0 and g.maligaro_factor(1.0, 1.0, 0.0) == 0.0
    assert g.maligaro_factor(1.0, 0.5, 1.0) == pytest.approx(0.5)
    assert g.maligaro_factor(1.0, 5.0, 1.0) == pytest.approx(1.0)  # (one Impale a hit at most)
    assert g.maligaro_factor(2.0, 5.0, 2.0) == pytest.approx(2.0)  # (Perfection: two a hit, 100% more for the second)
    assert g.maligaro_factor(2.0, 1.0, 2.0) == pytest.approx(1.0)
    main_row = {"Speed": 1.25, "HitChance": 80, "LedgerImpaleExtract": 1, "LedgerImpaleExtractEach": 1,
                "TotalDPS": 0}  # (one Extracting hit a second; TotalDPS 0 as after its own x0: not read)
    side = {"name": "Spearfield", "speed": 1.0, "TotalDPS": 50.0, "AverageHit": 100.0, "LedgerImpaleChance": 100,
            "LedgerImpaleChanceCrit": 100, "LedgerImpaleCount": 1, "LedgerImpaleExtract": 0, "CritChance": 0,
            "PhysicalHitAverage": 100.0}  # (0.5 Impaling hits a second)
    found = {"others": []}
    build = SimpleNamespace(call=lambda what, **kw: main_row)
    monkeypatch.setattr(g, "maligaro_sources", lambda b, br=None: found["others"])
    asm = SimpleNamespace(build=build)
    main = SimpleNamespace(name="Maligaro's Extraction", group=1)
    mods, notes = g.maligaro_for(asm, main)
    assert mods[0]["value"] == pytest.approx(-100) and notes[0]["value"] == "x0"  # (no Impale source: no blade)
    found["others"] = [("Spearfield", 1.0, side)]
    mods, notes = g.maligaro_for(asm, main)
    assert mods[0]["value"] == pytest.approx(-50) and notes[0]["value"] == "x0.500"
    assert g.maligaro_for(asm, SimpleNamespace(name="Sword Slash", group=1)) == ([], [])
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert g.maligaro_for(asm, main) == ([], [])


# (R10 GEMR8) Cluster Trap: its 15 bombs on the boss (PoB scores the Trap set alone), added as their own source
def test_gemr8_cluster_trap(monkeypatch):
    from builder.search import bosses, models, r10_gemr1 as g
    assert g.cluster_trap_bombs(0.3, 1.0, 0.0) == pytest.approx(15 * (1.5 - 1.0) / 3.5, rel=1e-2)
    assert g.cluster_trap_bombs(10.0, 1.0, 0.0) == pytest.approx(15.0)  # (a huge boss: every bomb)
    assert g.cluster_trap_bombs(0.3, 1.0, 1.0) > 0
    sets = [{"label": "Trap", "TotalDPS": 2.5}, {"label": "Projectiles", "TotalDPS": 0.9}]

    def call(what, **kw):
        if what == "setRates":
            return {"sets": sets}
        if what == "groups":  # (MECHR67: no Detonator beside it)
            return {"groups": []}
        return {"rates": [{"detonationTimeMod": 1.0}]}
    asm = SimpleNamespace(build=SimpleNamespace(call=call))
    monkeypatch.setattr(bosses, "hit_radius", lambda s: (0.3, "r"))
    monkeypatch.setattr(bosses, "still_there", lambda s, r, d: (0.8, "there"))
    main = SimpleNamespace(name="Cluster Trap", stat_set="Trap")
    group = {"index": 1}
    mods, notes = g.cluster_trap_for(asm, main, group, {"AreaOfEffectMod": 1.0})
    n = g.cluster_trap_bombs(0.3, 1.0, models.CLUSTER_OFFSET)
    assert mods[0]["value"] == pytest.approx(n * 0.9 * 0.8 * 100, abs=1)
    assert mods[0]["args"]["factor"] == pytest.approx(n * 0.9 * 0.8 / 2.5)
    main.stat_set = "Projectiles"
    mods, _ = g.cluster_trap_for(asm, main, group, {"AreaOfEffectMod": 1.0})
    assert mods[0]["value"] == pytest.approx((2.5 + (n * 0.8 - 1) * 0.9) * 100, abs=1)
    assert g.cluster_trap_for(asm, SimpleNamespace(name="Cluster Grenade", stat_set=None), group, {}) == ([], [])


# (R10 GEMR8) Freezing Trap: Ice Fragments only from Impales its blasts Extract; PoB's flat entry cut from Full DPS
def test_gemr8_freezing_trap(monkeypatch):
    from builder.search import r10_gemr1 as g
    assert g.freezing_trap_share(2.0, 0.0, 1.0) == 0.0
    assert g.freezing_trap_share(2.0, 0.25, 1.0) == pytest.approx(0.5)
    assert g.freezing_trap_share(2.0, 5.0, 1.0) == pytest.approx(1.0)
    side = {"name": "Spearfield", "speed": 1.0, "TotalDPS": 50.0, "AverageHit": 100.0, "LedgerImpaleChance": 100,
            "LedgerImpaleChanceCrit": 100, "LedgerImpaleCount": 1, "LedgerImpaleExtract": 0, "CritChance": 0,
            "PhysicalHitAverage": 100.0}  # (0.5 Impaling hits a second)
    found = {"others": []}

    def call(what, **kw):
        if what == "useRates":
            return {"rates": [{"TotalDPS": 6.0}]}
        return {"Speed": 0.25, "HitChance": 100}
    asm = SimpleNamespace(build=SimpleNamespace(call=call))
    monkeypatch.setattr(g, "maligaro_sources", lambda b, br=None: found["others"])
    main = SimpleNamespace(name="Freezing Trap")
    group = {"index": 1, "fullDPS": True, "skills": [{"name": "Freezing Trap"}, {"name": "Ice Fragments"}]}
    mods, notes = g.freezing_trap_for(asm, main, group)
    assert mods == [] and notes[0]["entry_cut"] == {"Ice Fragments": 6.0}  # (no Impale: no fragment, PoB's entry out)
    found["others"] = [("Spearfield", 1.0, side)]
    mods, notes = g.freezing_trap_for(asm, main, group)
    p = min(1.0, 2.0 * 0.5 / (0.25 * 2.0))
    assert mods[0]["value"] == pytest.approx(p * 6.0 * 100, abs=1)
    group["fullDPS"] = False
    assert "entry_cut" not in g.freezing_trap_for(asm, main, group)[1][0]
    assert g.freezing_trap_for(asm, SimpleNamespace(name="Cluster Trap"), group) == ([], [])


def test_gemr9_ignite_latch(monkeypatch):
    from builder import rules10
    from builder.search import r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert g.ignite_lock_factor(0.0, 0.0) == 1.0
    assert g.ignite_lock_factor(1.0, 1.0) == pytest.approx(0.5)  # (PoB 1.0 uptime; locked 1 / 2)
    assert g.ignite_lock_factor(0.2, 0.2) == pytest.approx(1 / 1.2)
    assert g.ignite_lock_factor(3.0, 3.0) == pytest.approx(0.75)
    groups = [{"index": 1, "enabled": True, "fullDPS": True, "skills": [{"name": "Fireball"}]},
              {"index": 4, "enabled": True, "fullDPS": True, "skills": [{"name": "Chargedflame"},
                                                                         {"name": "Volatile Sparks"}]}]
    assert g.ignite_latch_groups(groups) == [(groups[1], "Chargedflame", 2)]
    assert g.ignite_latch_groups([{"index": 2, "skills": [{"name": "Frostflame Nova"}]}]) == []

    def call(what, indices=(), actives=None, **kw):
        if actives:
            return {"rates": [{"MainHand.AverageHit": 50.0, "HitChance": 100}]}  # (an attack row: MainHand only)
        return {"rates": [{"index": 1, "name": "Fireball", "stackPotential": {"Ignite": 0.5}},
                          {"index": 4, "name": "Chargedflame", "stackPotential": {}}]}
    build = SimpleNamespace(call=call, groups=lambda: groups, main_group=lambda: groups[0],
                            objective=SimpleNamespace(press_scales={}), flammability_scale=(2.0, "x"))
    asm = SimpleNamespace(build=build)
    mods, notes = g.ignite_latch_for(asm, SimpleNamespace(name="Fireball"))
    p = 0.5 * 2.0  # (PoB's potential x the stacked-Flammability scale)
    share = p / (1 + p)
    assert mods[0]["value"] == pytest.approx(2.0 * share * 50.0 * 100, abs=1)
    assert mods[1]["name"] == "AilmentMagnitude" and mods[1]["value"] == pytest.approx(-50.0, abs=0.01)
    assert notes[0]["entry"] == g.IGNITE_LATCH_ENTRY
    assert g.ignite_latch_for(asm, None, frozenset({g.IGNITE_LATCH_ENTRY})) == ([], [])
    groups[1]["skills"] = [{"name": "Frostflame Nova"}]
    assert g.ignite_latch_for(asm, SimpleNamespace(name="Fireball"))[1][0]["entry"] == g.NOVA_LOCK_ENTRY  # (GEMR10)
    groups[1]["fullDPS"] = False
    assert g.ignite_latch_for(asm, SimpleNamespace(name="Fireball")) == ([], [])  # (a Nova outside the score: no lock)


def test_gemr10_frostflame_nova_lock(monkeypatch):
    import math
    from builder import rules10
    from builder.search import r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    # no cast: the unlocked process (1 - e^-P); the bracers' lock from landing with no cast: GEMR9's P / (1 + P)
    up, free = g.nova_lock_uptime(1.0, 0.0, 4.0)
    assert up == pytest.approx(free) and free == pytest.approx(1 - math.exp(-1))
    assert g.nova_lock_uptime(1.0, 0.0, 4.0, from_landing=True)[0] == pytest.approx(0.5)
    # rare casts block more than they refresh: a cut; casts within the duration keep it burning: near full
    rare, free2 = g.nova_lock_uptime(2.0, 0.1, 4.0)
    assert rare < free2 and g.nova_lock_factor(rare, free2, 1.0) == pytest.approx(rare / free2)
    often, _ = g.nova_lock_uptime(1.0, 1.0, 4.0)
    assert often > 0.9 > free
    assert g.nova_lock_factor(often, free, 1.0) == 1.0  # (PoB already counts one full Ignite)
    assert g.nova_lock_factor(often, free, 0.5) == pytest.approx(min(often / free, 2.0))
    assert g.nova_lock_factor(0.5, 0.0, 1.0) == 1.0
    groups = [{"index": 1, "enabled": True, "skills": [{"name": "Fireball"}]},
              {"index": 2, "enabled": True, "fullDPS": True, "skills": [{"name": "Frostflame Nova"}]}]

    def call(what, indices=(), actives=None, **kw):
        if actives:
            return {"rates": [{"AverageHit": 40.0}]}
        return {"rates": [{"index": 1, "name": "Fireball", "stackPotential": {"Ignite": 2.0}, "IgniteDuration": 4.0},
                          {"index": 2, "name": "Frostflame Nova", "speed": 0.1, "stackPotential": {}}]}
    build = SimpleNamespace(call=call, groups=lambda: groups, main_group=lambda: groups[0],
                            objective=SimpleNamespace(press_scales={"Frostflame Nova": 1.0}), flammability_scale=None)
    asm = SimpleNamespace(build=build)
    mods, notes = g.ignite_latch_for(asm, SimpleNamespace(name="Fireball"))
    assert mods[0]["name"] == "AilmentMagnitude" and mods[0]["value"] == pytest.approx(100 * (round(rare / free2, 3) - 1))
    assert notes[0]["entry"] == g.NOVA_LOCK_ENTRY and "Ignited" in notes[0]["value"]
    # with the bracers' Frostflame too: the lock from landing, the Nova refreshing; its ice hits not added twice
    groups.append({"index": 3, "enabled": True, "fullDPS": True, "skills": [{"name": "Frostflame"},
                                                                            {"name": "Volatile Ice"}]})
    mods, notes = g.ignite_latch_for(asm, SimpleNamespace(name="Fireball"))
    both, _ = g.nova_lock_uptime(2.0, 0.1, 4.0, from_landing=True)
    assert [m["name"] for m in mods] == ["AilmentMagnitude"]
    assert mods[0]["value"] == pytest.approx(100 * (round(both * 1.0 / 1.0, 3) - 1))
    assert "not added" in notes[0]["basis"]


def test_gemr9_blood_nova_flask(monkeypatch):
    from builder import rules10
    from builder.search import r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    groups = [{"index": 3, "enabled": True, "skills": [{"name": "Blood Nova", "skillId": g.BLOOD_NOVA_FLASK_ID}]}]

    def call(what, **kw):
        if what == "useRates":
            return {"rates": [{"MainHand.AverageHit": 100.0, "cooldown": 4.0}]}
        return {"Life": 1000.0}
    build = SimpleNamespace(call=call, groups=lambda: groups)
    dps, notes = g.blood_nova_flask(build, lambda b: {"Life": (0.1, "x")})
    assert dps == pytest.approx(10.0) and build.sacrifice_life[0] == pytest.approx(0.1 * 0.25 * 1000)
    build = SimpleNamespace(call=call, groups=lambda: groups)
    dps, notes = g.blood_nova_flask(build, lambda b: {"Life": (2.0, "x")})
    assert dps == pytest.approx(25.0)  # (held to one a 4 s cooldown)
    dps, notes = g.blood_nova_flask(build, lambda b: {"Life": (0.0, "no Life Flask equipped")})
    assert dps == 0.0 and notes[0]["value"] == "0"
    assert g.blood_nova_flask(SimpleNamespace(call=call, groups=lambda: []), lambda b: {}) == (0.0, [])


def test_gemr10_crushing_earth_stages(monkeypatch):
    from builder import rules10
    from builder.search import r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    # RESEARCH117 A1: Stage s at (s + 0.25) T, at least 1.5 s, + 0.337 s at the maximum
    assert g.crushing_hold(0, 1.0, 4, 1.5, 0.337, 1.25) == pytest.approx(1.5)
    assert g.crushing_hold(1, 1.0, 4, 1.5, 0.337, 1.25) == pytest.approx(1.5)
    assert g.crushing_hold(2, 1.0, 4, 1.5, 0.337, 1.25) == pytest.approx(2.25)
    assert g.crushing_hold(4, 1.0, 4, 1.5, 0.337, 1.25) == pytest.approx(4.25 + 0.337)
    assert g.crushing_hold(1, 1.0, 4, 1.5, 0.337, 1.25, windup=True) == pytest.approx(2.25)
    # a 1.548 s use time (POE2T31062): one Stage deals the most a second, x(1.8 / 1.935) x 1.548
    stages, gain = g.crushing_earth_plan(1.548, 0.8, 4, 1.5, 0.337, 1.25)
    assert stages == 1 and gain == pytest.approx(1.8 / (1.25 * 1.548) * 1.548)
    # a fast caster: more Stages pay (the 1.5 s floor holds the early ones)
    assert g.crushing_earth_plan(0.3, 0.8, 4, 1.5, 0.337, 1.25)[0] == 4
    assert g.crushing_earth_plan(0.4, 0.8, 4, 1.5, 0.337, 1.25)[0] == 3  # (the 0.337 s at the maximum outweighs one Stage)

    def call(what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": "Crushing Earth", "levelStats": {g.CRUSHING_MAX_STAT: 6}}]}
        return {"Time": 1.548, "Speed": 1 / 1.548}
    asm = SimpleNamespace(build=SimpleNamespace(call=call))
    main = SimpleNamespace(name="Crushing Earth", triggered=False)
    mods, notes = g.crushing_earth_for(asm, main)
    hold = 1.25 * 1.548  # (the best a second: 1 Stage, the manager's ruling 16 Dec 14:17)
    assert mods[0]["name"] == "Damage" and mods[0]["value"] == pytest.approx(80.0)
    assert mods[1]["name"] == "DPS" and mods[1]["hit_cut"] == pytest.approx(1.548 / hold)
    assert notes[0]["entry"] == g.CRUSHING_ENTRY and "to 1 Stage" in notes[0]["play"] and "maximum 6" in notes[0]["play"]
    assert notes[0]["value"] == f"x{1.8 / hold * 1.548:.3f}" and "held to the maximum 6" in notes[0]["basis"]
    assert "its maximum" in g.crushing_play(4, 4, 0.3, 1.0, 1.0, 0.5)
    assert g.crushing_earth_plan(1.548, 0.8, 4, 1.5, 0.337, 1.25, held=4)[0] == 4
    assert g.crushing_earth_for(asm, SimpleNamespace(name="Crushing Earth", triggered=True)) == ([], [])
    assert g.crushing_earth_for(asm, main, frozenset({g.CRUSHING_ENTRY})) == ([], [])


def test_gemr10_explosive_retreat(monkeypatch):
    from builder import rules10
    from builder.search import bosses, conditions, models, r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert g.escape_bomb_reach(2.0, 1.5, 1.0) == 1.0 and g.escape_bomb_reach(5.0, 1.5, 1.0) == 0.0
    monkeypatch.setattr(bosses, "hit_radius", lambda stats=None, reading="headline": (1.0, "x"))
    monkeypatch.setattr(bosses, "still_there", lambda stats, radius, delay, **kw: (0.8, "moves"))
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices=None: (0.25, "pressed", False))
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    groups = [{"index": 2, "enabled": True, "gems": [{"name": "Shroud"}, {"name": "Explosive Retreat"}],
               "skills": [{"name": "Shroud"}, {"name": "Escape Bomb"}]}]
    dist = {"enemyDistance": 20}

    def call(what, indices=(), actives=None, **kw):
        if what == "getConfig":
            return {"input": dist}
        if actives:
            return {"rates": [{"MainHand.AverageHit": 100.0, "HitChance": 90, "areaRadius": 15}]}
        return {"rates": [{"name": groups[0]["skills"][0]["name"]}]}
    build = SimpleNamespace(call=call, groups=lambda: groups)
    dps, notes, held = g.explosive_retreat(build, {})
    assert held and dps == pytest.approx(0.25 * 90.0 * 0.8)
    dist["enemyDistance"] = 60  # (6 m: out of the 1.5 m bomb + the boss's 1 m)
    dps, notes, held = g.explosive_retreat(build, {})
    assert held and dps == 0.0 and "outside" in notes[0]["basis"]
    groups[0]["skills"] = [{"name": "Escape Bomb"}]
    dps, notes, held = g.explosive_retreat(build, {})
    assert held and dps == 0.0 and notes[0]["value"] == "0"
    # (GEMR11) the granted Stealth skills carrying it: each at its own entries
    from builder.preview import assassin, infiltrator
    dist["enemyDistance"] = 20
    groups[0]["skills"] = [{"name": "Bloodstalker"}, {"name": "Escape Bomb"}]
    groups[0]["gems"][0] = {"name": "Bloodstalker"}
    assert g.explosive_retreat(build, {})[0] == pytest.approx(0.25 * 90.0 * 0.8)  # (its PoB use rate)
    monkeypatch.setattr(assassin, "into_shadows_rate", lambda build, stats: (0.1, "boss hits", 1.0))
    groups[0]["skills"][0] = {"name": "Into the Shadows"}
    dps, notes, _ = g.explosive_retreat(build, {})
    assert dps == pytest.approx(0.1 * 90.0 * 0.8) and "Into the Shadows 0.100/s" in notes[0]["basis"]
    monkeypatch.setattr(models, "glory_mark_rate", lambda skills, stats: (3.0, "Sniper's Mark"))
    monkeypatch.setattr(models, "at_paid_share", lambda build, stats: stats)
    monkeypatch.setattr(infiltrator, "recovery_ratio", lambda build, groups: (1.0, "x"))
    build.groups = lambda: groups
    orig = call

    def call2(what, **kw):
        return {"skills": []} if what == "activeSkills" else orig(what, **kw)
    build.call = call2
    groups[0]["skills"][0] = {"name": "Curtain Call"}
    dps, notes, _ = g.explosive_retreat(build, {})
    assert dps == pytest.approx(2.0 * 90.0 * 0.8)  # (3 Activations/s capped by its 0.5 s cooldown)
    assert "Curtain Call 2.000/s" in notes[0]["basis"]


def test_gemr10_nova_ice_share(monkeypatch):
    from builder.search import r10_gemr1 as g
    # the ice rides only the locked part; with the bracers' lock it rides every Ignite
    up, free, iced = g.nova_lock_parts(1.0, 0.5, 4.0)
    assert 0 < iced < up and (up, free) == g.nova_lock_uptime(1.0, 0.5, 4.0)
    up2, _, iced2 = g.nova_lock_parts(1.0, 0.5, 4.0, from_landing=True)
    assert iced2 == pytest.approx(up2)
    assert g.nova_lock_parts(0.0, 0.5, 4.0) == (0.0, 0.0, 0.0)
    rates = [{"index": 1, "name": "Fireball", "stackPotential": {"Ignite": 1.0}},
             {"index": 2, "name": "Frostflame Nova", "stackPotential": {}}]
    build = SimpleNamespace(groups=lambda: [], flammability_scale=None)
    share, how = g.nova_ice_share(build, rates, {}, 1, 0.5, 4.0)
    assert share == pytest.approx(iced) and "nova_lock_parts" in how
    assert g.nova_ice_share(build, rates[1:], {}, 1, 0.5, 4.0)[0] == 0.0


def test_gemr11_greatwolfs_bane(monkeypatch):
    from builder import rules10
    from builder.search import models, r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert g.bloodmoon_triggers(0.2, 2.0, 1.5) == pytest.approx(0.2)
    assert g.bloodmoon_triggers(3.0, 2.0, 1.5) == pytest.approx(0.5)  # (the 2 s cooldown)
    assert g.bloodmoon_triggers(3.0, 2.0, 0.0) == 0.0  # (no Attack uses the buff)
    monkeypatch.setattr(models, "heavy_stun_rate", lambda stats: (0.1, "stuns"))
    groups = [{"index": 1, "enabled": True, "gems": [{"name": "Boneshatter"}, {"name": "Greatwolf's Bane"}],
               "skills": [{"name": "Boneshatter"}, {"name": "Bloodmoon Beam"}]}]

    def call(what, indices=(), actives=None, **kw):
        assert actives == [2]
        return {"rates": [{"AverageHit": 200.0, "HitChance": 50, "cooldown": 2}]}
    build = SimpleNamespace(call=call, groups=lambda: groups, main_group=lambda: groups[0])
    main = SimpleNamespace(name="Boneshatter", attack=True)
    dps, notes, held = g.greatwolfs_bane(build, main, {"Speed": 1.2})
    assert held and notes[0]["cb_inflict"] == pytest.approx(0.1 * 100.0)
    assert dps >= 0.1 * 100.0 and "one beam on a lone boss" in notes[0]["basis"]
    # a side group's gains aren't read: 0, said; no gain source: 0
    groups[0]["skills"][1] = {"name": "Bloodmoon Beam"}
    build.call = lambda what, **kw: {"rates": [{"TotalDPS": 30.0, "cooldown": 2.0}]}  # (no AverageHit: TotalDPS x cooldown)
    dps, notes, held = g.greatwolfs_bane(build, main, {"Speed": 1.2})
    assert notes[0]["cb_inflict"] == pytest.approx(0.1 * 60.0)
    build.call = call
    build.main_group = lambda: {"index": 9}
    dps, notes, held = g.greatwolfs_bane(build, main, {"Speed": 1.2})
    assert held and dps == 0.0 and "side group" in notes[0]["basis"]
    build.main_group = lambda: groups[0]
    dps, notes, _ = g.greatwolfs_bane(build, SimpleNamespace(name="Sniper's Mark", attack=False), {"Speed": 1.2})
    assert dps == 0.0 and notes[0]["value"] == "0"
    # (POE2T31093) a STUN_SETS main: the Heavy Stuns from the other skills' buildup (stun_primers), not its own hits
    assert g.stun_set_heavy_rate({}, 0.0)[0] == 0.0
    seen = []
    monkeypatch.setattr(g, "stun_set_heavy_rate", lambda stats, primed: (seen.append(primed) or 0.2, "primed"))
    dps, notes, _ = g.greatwolfs_bane(build, main, {"Speed": 1.2}, primers=lambda index: (35.0, "Rolling Slam"))
    assert seen == [35.0] and notes[0]["cb_inflict"] == pytest.approx(0.2 * 100.0)


def test_gemr11_slicing_winds(monkeypatch):
    from builder import rules10
    from builder.search import conditions, r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert "Slicing Winds" in conditions.CONSUMES_ALL["Frenzy"]
    # (GEMR19, RESEARCH120 B2) ONE buff: (uptime, stacks on average, the old own-6-s row)
    assert g.slicing_winds_shape(0.1, 6.0, 3) == pytest.approx((0.6, 0.6, 0.6))  # (one charge a use: no change)
    assert g.slicing_winds_shape(1.0, 6.0, 3) == pytest.approx((1.0, 3.0, 3.0))
    assert g.slicing_winds_shape(0.1, 6.0, 3, 0.02) == pytest.approx((0.6, 1.8, 0.6))  # (5 a use, capped at 3)
    assert g.slicing_winds_shape(0.25, 6.0, 5, 0.25) == pytest.approx((1.0, 5.0, 1.5))  # (never ends: the maximum)
    assert g.slicing_winds_shape(0.0, 6.0, 3) == (0.0, 0.0, 0.0)
    groups = [{"index": 4, "enabled": True, "gems": [{"name": "Slicing Winds"}],
               "skills": [{"name": "Slicing Winds"}, {"name": "Wind Wave"}]}]

    def call(what, indices=(), actives=None, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": "Slicing Winds", "levelStats": {g.SW_MIN_STAT: 2, g.SW_MAX_STAT: 4}}]}
        if actives:
            return {"rates": [{"TotalDPS": 20.0, "Speed": 1.0, "HitChance": 50}]}
        return {"rates": [{"name": "Slicing Winds", "durationMod": 1.0}]}
    build = SimpleNamespace(call=call, groups=lambda: groups, consume_all={"Frenzy": {"Slicing Winds": (0.1, 0.05, "x")}},
                            equipped={"Weapon 1": SimpleNamespace(type="One Hand Sword")})
    main = SimpleNamespace(name="Sword Slash", attack=True)
    mods, wave, notes = g.slicing_winds(build, main, {"Speed": 2.0, "FrenzyChargesMax": 3})
    # (GEMR33: TotalDPS / Speed is already after hit chance, PoB's AverageDamage: not cut by the 50% again)
    assert wave == pytest.approx(2.0 * 0.6 * 20.0)  # (uses x uptime x the wave's hit)
    assert [m["value"] for m in mods] == [pytest.approx(2.4), pytest.approx(4.8)]  # (0.6 up x 2 a use = 1.2 stacks)
    assert "ONE buff" in notes[0]["basis"] and "0.60 stacks: +1.2-2.4" in notes[0]["basis"]  # (the old reading's row)
    assert build.slicing_winds_up == pytest.approx(0.6)  # (GEMR12: published for mech-r1's Wind Blades)
    build.equipped = {"Weapon 1": SimpleNamespace(type="Dagger")}  # (GEMR12: "your Sword Attacks" only)
    mods, wave, notes = g.slicing_winds(build, main, {"Speed": 2.0, "FrenzyChargesMax": 3})
    assert not mods and wave == 0.0 and "Sword Attack" in notes[0]["basis"] and build.slicing_winds_up == 0.0
    build.equipped = {"Weapon 1": SimpleNamespace(type="Two Hand Sword")}
    build.consume_all = {}
    mods, wave, notes = g.slicing_winds(build, main, {"Speed": 2.0})
    assert not mods and wave == 0.0 and notes[0]["value"] == "0" and build.slicing_winds_up == 0.0


def test_gemr12_sand_stance_heavy_stun_route(monkeypatch):
    from builder import rules10
    from builder.search import models, r10_gemr1 as g, r10_models10 as m10
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert {"Sand Scour", "Gladiator's Prowess"} <= set(models.crushing_blow_skills())
    assert models.crushing_source([], "Sand Scour")[0]
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert "Sand Scour" not in models.crushing_blow_skills()
    monkeypatch.setattr(rules10, "on", lambda: True)
    # stance_entries: a 3-tuple as before; a 4-tuple adds the Heavy Stun route (Sand only), independent of the Frenzy one
    sand, blood, how = m10.stance_entries({"Sand Scour": (1.0, 0.5, "x")})
    assert (sand, blood) == pytest.approx((0.5, 0.0)) and "Heavy Stun / Parried" in how
    sand, blood, how = m10.stance_entries({"Sand Scour": (1.0, 0.5, "x", 0.2)})
    assert sand == pytest.approx(1 - 0.5 * 0.8) and blood == 0.0 and "Heavy Stun the boss" in how
    sand, blood, _ = m10.stance_entries({"Gladiator's Prowess": (1.0, 0.0, "x", 0.1)})
    assert (sand, blood) == pytest.approx((0.1, 0.0))
    sand, blood, _ = m10.stance_entries({"Bloodied Blade": (1.0, 0.3, "x", 0.5)})  # (no Heavy Stun route for Blood)
    assert (sand, blood) == pytest.approx((0.0, 0.3))
    # stance_heavy_stuns: the main lands all; a side skill its share of the side Crushing Blow uses; none under a
    # Crushing main; 0 for a non-stunner or under 0.5
    monkeypatch.setattr(models, "heavy_stun_rate", lambda st: (0.08, "bar"))
    main = SimpleNamespace(name="Sand Scour")
    assert g.stance_heavy_stuns(None, main, {}, "Sand Scour", 1.5)[0] == pytest.approx(0.08)
    side = SimpleNamespace(name="Sword Slash")
    st = {"_crushing": (False, ""), "_primed_stun": (2.0, "Sand Scour 0.5 + Seismic Cry 1.5")}
    assert g.stance_heavy_stuns(None, side, st, "Sand Scour", 0.5)[0] == pytest.approx(0.08 * 0.25)
    assert g.stance_heavy_stuns(None, side, {**st, "_crushing": (True, "x")}, "Sand Scour", 0.5)[0] == 0.0
    assert g.stance_heavy_stuns(None, side, {"_crushing": (False, "")}, "Sand Scour", 0.5)[0] == 0.0
    assert g.stance_heavy_stuns(None, side, st, "Bloodied Blade", 0.5)[0] == 0.0
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert g.stance_heavy_stuns(None, main, {}, "Sand Scour", 1.5)[0] == 0.0


def test_gemr12_crystal_impale_hit_stores_only_the_impaling_parts():
    from builder.search import models
    # POE2T31098's shape: CALCULATOR mode writes no ColdEffMult; AverageDamage 600 holds a Fire part that can't Impale
    row = {"AverageDamage": 600.0, "CritChance": 10.0, "ColdHitAverage": 250.0, "ColdCritAverage": 500.0,
           "ColdEffMult": None, "PhysicalHitAverage": 0.0, "PhysicalCritAverage": 0.0}
    hit, how = models.crystal_impale_hit(row, True)
    assert hit == pytest.approx(250 * 0.9 + 500 * 0.1) and "after the boss's Cold resistance" in how and "0.000" not in how
    assert models.crystal_impale_hit({**row, "ColdEffMult": 0.5}, True)[0] == pytest.approx(275.0 / 0.5)
    assert models.crystal_impale_hit({**row, "PhysicalHitAverage": 100.0, "PhysicalCritAverage": 100.0}, True)[0] ==         pytest.approx(275.0 + 100.0)
    assert models.crystal_impale_hit(row, False)[0] == 0.0  # (no Cold line: only a Physical part could Impale)
    assert models.crystal_impale_hit({"AverageDamage": 600.0}, True)[0] == 600.0  # (an older bridge's row)


def test_gemr12_vipers_bite(monkeypatch):
    from builder import rules10
    from builder.search import r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    # PoB: 2 Poisons' worth uncapped (potential 2 x limit 1), capped at 1; 2 hits/s, 2 s Poisons -> each lives 2.5 s
    assert g.vb_necrotic_stacks(2.0, 1.0, 2.0, 2.0) == pytest.approx((2.5, 1.0))
    assert g.vb_necrotic_stacks(0.0, 1.0, 2.0, 2.0) == (0.0, 0.0)
    assert g.vb_serpent_share(100.0, 2.5, 1000.0) == 1.0 and g.vb_serpent_share(99.0, 2.5, 1000.0) == 0.0
    assert g.vb_serpent_share(90.0, 2.5, 1000.0, "remaining") == 1.0  # (90 x 1.25 s >= 100)
    main = SimpleNamespace(name="Viper's Bite")
    sets = [{"label": "Strike", "Speed": 2.0, "TotalDPS": 300.0, "PoisonDPS": 50.0, "PoisonStackPotential": 2.0,
             "PoisonStacksMax": 1, "PoisonDuration": 2.0},
            {"label": "Serpent", "Speed": 2.0, "TotalDPS": 800.0, "AverageDamage": 400.0, "PoisonDPS": 30.0,
             "PoisonStackPotential": 2.0, "PoisonStacksMax": 1, "PoisonDuration": 2.0}]
    stats = {"Speed": 2.0, "HitChance": 100, "EnemyAilmentThreshold": 1000.0}
    mods, added, notes = g.vipers_bite(None, main, stats, "Strike", sets)
    assert mods[0]["name"] == "AilmentMagnitude" and mods[0]["value"] == pytest.approx(150.0)  # (x2.5)
    assert added == pytest.approx(2.0 * 2 * (400.0 + 30.0 * 2.0))  # (Poison 125 DPS >= 100: a serpent every use)
    _, added, _ = g.vipers_bite(None, main, {**stats, "EnemyAilmentThreshold": 5000.0}, "Strike", sets)
    assert added == 0.0  # (not heavily Poisoned: no serpent)
    mods, added, _ = g.vipers_bite(None, main, stats, "Serpent", sets)  # (scored on the Serpent set: mixed down)
    assert added == 0.0 and mods[0]["name"] == "Damage"
    assert mods[0]["value"] == pytest.approx(100 * ((300 + 125 + 1840) / 830 - 1), abs=0.01)
    assert g.vipers_bite(None, SimpleNamespace(name="Sword Slash"), stats, "Strike", sets) == ([], 0.0, [])


def test_gemr13_vipers_bite_time_share(monkeypatch):
    from builder import rules10
    from builder.search import r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    # half the fight on the stabs: 1 hit/s; PoB's uncapped 2 -> 1, each waits 1 s then 2 s Necrotic: 1.5 on the boss
    assert g.vb_necrotic_stacks(2.0, 1.0, 2.0, 2.0, 0.5) == pytest.approx((1.5, 1.0))
    # a stab every 4 s with 2 s Poisons: a Poison runs out before the next stab, not refreshed (waits at most 2 s)
    assert g.vb_necrotic_stacks(2.0, 1.0, 2.0, 0.25) == pytest.approx((4.0, 1.0))
    main = SimpleNamespace(name="Viper's Bite")
    sets = [{"label": "Strike", "Speed": 2.0, "TotalDPS": 300.0, "PoisonDPS": 50.0, "PoisonStackPotential": 2.0,
             "PoisonStacksMax": 1, "PoisonDuration": 2.0},
            {"label": "Serpent", "Speed": 2.0, "TotalDPS": 800.0, "AverageDamage": 400.0, "PoisonDPS": 30.0,
             "PoisonStackPotential": 2.0, "PoisonStacksMax": 1, "PoisonDuration": 2.0}]
    stats = {"Speed": 2.0, "HitChance": 100, "EnemyAilmentThreshold": 1000.0, "_main_share": 0.5}
    mods, added, notes = g.vipers_bite(None, main, stats, "Strike", sets)
    # true 1.5 Poisons over PoB's 1 x 0.5 (the share objective.dps applies): x3.0
    assert mods[0]["value"] == pytest.approx(200.0)
    assert added == 0.0  # (on the boss 50 x 3 x 0.5 = 75 Poison DPS < 100: no serpent; it read 125 at the full pace)
    _, added, _ = g.vipers_bite(None, main, {**stats, "EnemyAilmentThreshold": 700.0}, "Strike", sets)
    assert added == pytest.approx(1.0 * 2 * (400.0 + 30.0 * 2.0))  # (serpents at the main's 1 use/s, not PoB's 2)


def test_gemr13_vipers_bite_other_poisons(monkeypatch):
    from builder import rules10
    from builder.search import r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    main = SimpleNamespace(name="Viper's Bite")
    sets = [{"label": "Strike", "Speed": 2.0, "TotalDPS": 300.0, "PoisonDPS": 50.0, "PoisonStackPotential": 2.0,
             "PoisonStacksMax": 1, "PoisonDuration": 2.0},
            {"label": "Serpent", "Speed": 2.0, "TotalDPS": 800.0, "AverageDamage": 400.0, "PoisonDPS": 30.0,
             "PoisonStackPotential": 2.0, "PoisonStacksMax": 1, "PoisonDuration": 2.0}]
    stats = {"Speed": 2.0, "HitChance": 100, "EnemyAilmentThreshold": 2000.0}
    build = SimpleNamespace()
    _, added, _ = g.vipers_bite(build, main, stats, "Strike", sets)
    assert added == 0.0 and build.vb_necrotic_lift is True  # (125 < 200: no serpent; a stab every 0.5 s < 2 s)
    _, added, _ = g.vipers_bite(build, main, stats, "Strike", sets, others=80.0)
    assert added > 0  # (125 + 80 other Poison DPS >= 200: heavily Poisoned)
    slow = [{**sets[0], "Speed": 0.25}, sets[1]]  # (a stab every 4 s, Poisons last 2 s: no other Poison is reached)
    g.vipers_bite(build, main, {**stats, "Speed": 0.25}, "Strike", slow)
    assert build.vb_necrotic_lift is False
    g.vipers_bite(build, SimpleNamespace(name="Sword Slash"), stats, "Strike", sets)
    assert build.vb_necrotic_lift is False


def test_gemr13_cobra_lash(monkeypatch):
    from builder import rules10
    from builder.search import models, r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    # (REL11: 1.0.0's skill, whichever build is live; patch 1.0.1's, without Necrotic Poison: test_rel10_live_stats)
    monkeypatch.setattr(g, "cobra_lash_necrotic", lambda: True)
    # 2 other Poisons held (2 s), a Lash a second: each finds 1 (applied 1 a second), makes 1 Necrotic for 2 s: 2 on the
    # boss; the regular ones live ~0.5 s of their 2 s: a quarter kept
    assert g.cl_necrotic(2.0, 1.0, 2.0, 2.0, 5) == pytest.approx((2.0, 0.25))
    assert g.cl_necrotic(0.0, 1.0, 2.0, 2.0, 5) == (0.0, 1.0)
    assert g.cl_necrotic(20.0, 1.0, 2.0, 2.0, 3)[0] == pytest.approx(6.0)  # (at most the limit found a hit)
    main = SimpleNamespace(name="Cobra Lash", group=1)
    row = {"Speed": 1.0, "PoisonDPS": 30.0, "PoisonStackPotential": 1.0, "PoisonStacksMax": 1, "PoisonDuration": 2.0}
    stats = {"Speed": 1.0, "HitChance": 100}
    mods, added, notes = g.cobra_lash(None, main, stats, row, [("Toxic Strike", 10.0, 2.0)])
    assert mods[0]["name"] == "CannotPoison" and mods[0]["type"] == "FLAG"  # (1.0: no Poison of its own)
    assert added == pytest.approx(2.0 * 30.0 - 20.0 * 0.75)
    mods, added, _ = g.cobra_lash(None, main, stats, row, [])
    assert added == 0.0 and mods  # (no other Poison source: nothing to turn, and its own Poison is gone)
    bare = {"Speed": 1.0, "PhysicalHitAverage": 100.0, "PoisonDuration": 2.0}  # (no Poison chance: PoB has no Poison)
    mods, added, _ = g.cobra_lash(None, main, stats, bare, [("Toxic Strike", 10.0, 2.0)])
    assert not mods and added == pytest.approx(max(models.necrotic_poison_dps(1.0, 100.0)[0] - 15.0, 0.0))
    assert g.cobra_lash(None, SimpleNamespace(name="Viper's Bite", group=1), stats, row, []) == ([], 0.0, [])


def test_gemr13_lunar_bombardment(monkeypatch):
    from builder import rules10
    from builder.search import conditions, r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert g.lunar_bombardment_model(0.3, 0.5, 100.0) == pytest.approx(30.0)  # (gains under the cooldown: each a beam)
    assert g.lunar_bombardment_model(2.0, 0.5, 100.0) == pytest.approx(50.0)  # (capped at one beam each 2 s)
    rates = {"Gain a Frenzy Charge when you Parry": (0.3, "0.3 Parries/s")}
    monkeypatch.setattr(conditions, "_charge_rate", lambda text, kind, stats: rates.get(text) if kind == "Frenzy" else None)
    lines = [{"source": "gem:Disengage", "text": "Gain a Frenzy Charge when you Parry"},
             {"source": "gem:Arc", "text": "Gain a Frenzy Charge when you Parry"}]  # (another skill's line: not counted)
    assert g.skill_frenzy_gains(lines, "Disengage", {})[0] == pytest.approx(0.3)

    class B:
        consume_gains = {}

        def groups(self):
            return [{"index": 2, "enabled": True, "gems": [{"name": "Disengage"}, {"name": "Lunar Bombardment"}],
                     "skills": [{"name": "Disengage", "id": "DisengagePlayer"},
                                {"name": "Moonbeam", "id": "TriggeredLunarBombardmentPlayer"}]}]

        def call(self, what, **kw):
            assert what == "useRates" and kw["actives"] == [2]
            return {"rates": [{"AverageHit": 200.0, "HitChance": 50, "speed": 1.0}]}

    main = SimpleNamespace(name="Whirling Blades", attack=True)
    dps, notes, held = g.lunar_bombardment(B(), main, {"Speed": 1.0}, lines)
    assert held and dps == pytest.approx(0.3 * 100.0)  # (0.3 gains/s under the 0.5/s cooldown; a beam 200 x 50%)
    dps, notes, held = g.lunar_bombardment(B(), SimpleNamespace(name="Arc", attack=False), {"Speed": 1.0}, lines)
    assert held and dps == 0.0  # (no Attack fires the beams)


def test_gemr14_shock_and_awe(monkeypatch):
    from builder import rules10
    from builder.search import assumptions, models, r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    # (the Glory tables: 50 a use, 5 a Shock, flat; the 10 s buff read as its instance, from the build's duration)
    assert models.GLORY_SKILLS["Shock and Awe"] == (50, {"shock": 5})
    assert ("Shock and Awe", "shock") in models.GLORY_FLAT_EVENTS
    assert models.glory_instance("Shock and Awe", {"_glory_instances": {"Shock and Awe": 13.0}}) == 13.0
    # (Charged Bolts: triggered by the buff, never a press or a 'used' Attack)
    # (GEMR38) the bridge's data flag (fixup-2 5ccae1e89) reads it triggered: no name list
    assert "Charged Bolts" not in assumptions.PRESS_TRIGGERED_NAMES and not models.TRIGGERED_BY_NAME
    assert g.shock_and_awe_shape(0.05, 10.0, 3.0, 10.0) == pytest.approx((0.5, 1.5))
    assert g.shock_and_awe_shape(0.2, 10.0, 30.0, 10.0) == pytest.approx((1.0, 10.0))  # (uptime 1; the 0.1 s cooldown)
    assert g.shock_and_awe_shape(0.0, 10.0, 3.0, 10.0) == (0.0, 0.0)
    assert g.SA_ADDED[20] == (2, 47) and len(g.SA_ADDED) == 40  # (the game's resolved values, StatSet 1055)
    groups = [{"index": 4, "enabled": True, "gems": [{"name": "Shock and Awe", "level": 20}],
               "skills": [{"name": "Shock and Awe"}, {"name": "Charged Bolts"}]}]

    def call(what, indices=(), actives=None, **kw):
        assert what == "useRates" and actives == [2]
        return {"rates": [{"AverageHit": 40.0, "HitChance": 50}]}
    build = SimpleNamespace(call=call, groups=lambda: groups)
    assume = SimpleNamespace(glory_caps=lambda: {"Shock and Awe": (0.05, "x")}, glory_instances=lambda: {})
    main = SimpleNamespace(name="Sword Slash", attack=True, melee=True)
    stats = {"Speed": 2.0, "HitChance": 100, "_main_share": 1.0}
    mods, dps, notes, held = g.shock_and_awe(build, main, stats, assume)
    assert held and [m["value"] for m in mods] == [pytest.approx(1.0), pytest.approx(23.5)]  # (2-47 x up 50%)
    assert dps == pytest.approx(0.5 * 2.0 * 20.0)  # (up 50% x 2 hits/s x a bolt 40 at 50%)
    mods, dps, notes, held = g.shock_and_awe(build, SimpleNamespace(name="Spark", attack=False, melee=False), stats, assume)
    assert held and dps == 0.0 and "isn't a Melee skill" in notes[0]["basis"]
    assume.glory_caps = lambda: {}
    mods, dps, notes, held = g.shock_and_awe(build, main, stats, assume)  # (no Shock: no Glory, no buff)
    assert held and not mods and dps == 0.0
    groups.clear()
    assert g.shock_and_awe(build, main, stats, assume) == ([], 0.0, [], False)


def test_gemr14_nightmare(monkeypatch):
    from builder import rules10
    from builder.preview import stealth
    from builder.search import models, r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert models.GLORY_SKILLS["Nightmare"] == (100, {}) and models.GLORY_FROM_SHADES["Nightmare"] == 10.0
    assert models.glory_instance("Nightmare") == 15.0 and "Shade Whip" not in models.TRIGGERED_BY_NAME  # (GEMR38: data)
    # (the Glory plan: 0.1 Shades a second x 10 = 1 Glory a second; a use per 15 s instance + 100 s)
    plan, how = models.glory_plan(["Nightmare"], {"_shades_made": (0.1, "Shroud")}, None)
    assert plan["Nightmare"][0] == pytest.approx(1 / 115.0, rel=0.02) and "Shades made" in how
    plan, _ = models.glory_plan(["Nightmare"], {}, None)
    assert plan.get("Nightmare", (0.0,))[0] == 0.0  # (no Shade maker: no Glory)
    # (shape: 0.6 Shades alive + its own new one; capped at the limit)
    assert g.nightmare_shape(0.01, 15.0, 0.1, 6.0, 3) == pytest.approx((0.15, 1.6))
    assert g.nightmare_shape(0.1, 15.0, 2.0, 6.0, 3) == pytest.approx((1.0, 3.0))
    assert g.nightmare_shape(0.0, 15.0, 2.0, 6.0, 3) == (0.0, 0.0)
    groups = [{"index": 5, "enabled": True, "gems": [{"name": "Nightmare"}],
               "skills": [{"name": "Nightmare"}, {"name": "Shade Whip"}]}]

    def call(what, indices=(), actives=None, **kw):
        assert what == "useRates" and actives == [2]
        return {"rates": [{"TotalDPS": 10.0}]}
    build = SimpleNamespace(call=call, groups=lambda: groups)
    monkeypatch.setattr(g, "shades_made", lambda b, m, s: (0.1, "Shroud 0.100/s"))
    monkeypatch.setattr(stealth, "shade_limit", lambda b: (3, "limit 3"))
    monkeypatch.setattr(stealth, "shade_inputs", lambda b: (6.0, 0.5, ""))
    assume = SimpleNamespace(glory_caps=lambda: {"Nightmare": (0.01, "x")}, glory_instances=lambda: {})
    main = SimpleNamespace(name="Viper's Bite", attack=True, melee=True)
    dps, notes, held = g.nightmare(build, main, {}, assume)
    assert held and dps == pytest.approx(0.15 * 1.6 * 10.0) and build.shades_made == (0.1, "Shroud 0.100/s")
    assume.glory_caps = lambda: {}
    dps, notes, held = g.nightmare(build, main, {}, assume)  # (no Glory: no demons)
    assert held and dps == 0.0
    groups.clear()
    assert g.nightmare(build, main, {}, assume) == (0.0, [], False) and build.shades_made is None


def test_gemr14_jagged_edge(monkeypatch):
    from builder import rules10
    from builder.search import r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert g.JE_LEVELS[20] == (21, 3, 4) and len(g.JE_LEVELS) == 40  # (game StatSet 1007)
    assert g.jagged_edge_shards(0.5, 8.0, 21) == pytest.approx(4.0)
    assert g.jagged_edge_shards(5.0, 8.0, 21) == pytest.approx(21.0)  # (at most the maximum)
    groups = [{"index": 3, "enabled": True, "gems": [{"name": "Jagged Edge", "level": 20, "quality": 0}]}]
    build = SimpleNamespace(groups=lambda: groups,
                            call=lambda what, **kw: {"rates": [{"name": "Jagged Edge", "durationMod": 1.5}]})
    mods, how = g.jagged_edge(build, 0.5)  # (0.5 x 12 s = 6 shards: 18-24 added Physical to Melee Attacks)
    assert [m["value"] for m in mods] == [pytest.approx(18.0), pytest.approx(24.0)]
    assert all(m["modFlags"] == ["Melee"] and m["tag"] == g.JE_TAG for m in mods)
    assert g.jagged_edge(build, 0.0)[0] == [] and "no shard" in g.jagged_edge(build, 0.0)[1]
    groups.clear()
    assert g.jagged_edge(build, 1.0) == ([], "")
