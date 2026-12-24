"""R10 GEMB1 (the GEM2 lane): 1.0 support changes and new supports (1.0.0 lines 675, 680, 1076-1157, 1306-1361).

Every test pins the 1.0 behaviour (rules10 on, the default) and, where the 0.5 path is kept, POE2_RULES=0.5's.
"""

from types import SimpleNamespace

import pytest

from builder.search import assumptions, models, support10
from builder.search.models import Skill


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


@pytest.fixture
def data05(monkeypatch):
    """(FIXUP9: STALE: a bolt read of 6 is PoB 0.5 data's (vendor act_int.lua 14222: +0.2 a quality point, +4 at 20); the
    approved 1.0.0c overlay data/pob-data-1_0/game-27464856 Skills/act_int.lua 14265 carries 1.0's 0.1 (+2 at 20), so
    conduit_bolts reads it as it is there (GAP3): right. These tests pin the 0.5-data path; the 1.0-data reads below.)"""
    monkeypatch.setattr(models, "POB_DATA_05", True)


# --- 1.0.0 line 675: Lightning Conduit's alternate quality +4 -> +2 bolts at 20 quality ---------------------------
def test_conduit_bolts_halve_the_alternate_quality_part_under_1_0(rules10, data05, monkeypatch):
    assert models.conduit_bolts(6) == pytest.approx(4.0)  # (own 2 + PoB's 0.5 +4 -> 1.0's +2)
    monkeypatch.setattr(models, "POB_DATA_05", False)  # (FIXUP9: the 1.0 data's read, own 2 + 1.0's +2: as read)
    assert models.conduit_bolts(4) == pytest.approx(4.0)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    assert models.conduit_bolts(2) == 2.0 and models.conduit_bolts(1) == 1.0  # (no alternate quality: as read)
    assert models.conduit_bolts(None) == 0.0


def test_conduit_bolts_keep_0_5s_read(rules05):
    assert models.conduit_bolts(6) == 6.0


def test_main_conduit_reads_1_0_bolts(rules10, data05):
    main = Skill(name=models.LIGHTNING_CONDUIT, level_stats={models.CONDUIT_BOLTS_STAT: 6})
    mods, notes = models.lightning_conduit_model(main, 0.5, "test")
    assert mods[0]["value"] == pytest.approx(200.0)  # (x(1 + 4 x 0.5))


def test_side_conduit_reads_1_0_bolts(rules10, data05):
    conduit = {"name": models.LIGHTNING_CONDUIT}
    groups = [{"index": 1, "gems": [{"name": "Spark"}]}, {"index": 2, "fullDPS": True, "gems": [conduit]}]
    build = SimpleNamespace(groups=lambda: groups,
                            call=lambda name, **kw: {"skills": [{"name": models.LIGHTNING_CONDUIT, "group": 2,
                                                                 "levelStats": {models.CONDUIT_BOLTS_STAT: 6}}]})
    me = SimpleNamespace(build=build, shock_set_share=lambda index, skill, consumes: (0.25, "x"))
    mods, notes = assumptions.Assumptions.side_lightning_conduit(me, 1, set())
    assert [m["value"] for m in mods] == [pytest.approx(100.0)]  # (4 bolts x 25%)
    assert build.conduit_side[2][0] == pytest.approx(2.0)


# --- 1.0.0 lines 1306, 1331-1332, 1333, 1316, 1360-1361: changed supports (builder/search/support10.py) ---------------
PM = {"support_stunning_magic_grant_spell_damage_+%_buff_on_heavy_stunning": 30,
      "support_stunning_magic_buff_duration_ms": 8000}
BOSS = {"HeavyStunBuildupAvg": 10, "Speed": 2, "HitChance": 100, "PhysicalHitAverage": 1000, "CritChance": 0}


def test_practical_magic_i_is_15_more_spell_damage_under_1_0(rules10):
    axe = Skill("Boneshatter", group=1, attack=True, support_stats=PM)
    rate = models.heavy_stun_rate(BOSS)[0]
    mods, notes = models.gem_stat_model([axe], stats=BOSS, main=axe)
    assert mods[0]["line"] == "1% more Spell Damage"
    assert mods[0]["scale"] == pytest.approx(15 * min(1.0, 8 * rate), rel=1e-4)
    legacy = Skill("Boneshatter", group=1, attack=True, support_stats={**PM, PM_STAT: 40})  # (Practical Magic II: 0.5)
    assert models.gem_stat_model([legacy], stats=BOSS, main=legacy)[0][0]["line"] == "1% increased Spell Damage"


PM_STAT = "support_stunning_magic_grant_spell_damage_+%_buff_on_heavy_stunning"


def test_practical_magic_i_keeps_0_5s_increased_line(rules05):
    axe = Skill("Boneshatter", group=1, attack=True, support_stats=PM)
    mods, _ = models.gem_stat_model([axe], stats=BOSS, main=axe)
    assert mods[0]["line"] == "1% increased Spell Damage"


def test_thrill_of_the_kill_is_all_damage_under_1_0(rules10):
    stats = {"support_thrill_of_the_kill_buff_grant_%_added_lightning_attack_damage": 25,
             "support_thrill_of_the_kill_buff_base_duration_ms": 8000}
    attack = Skill("Lightning Arrow", group=1, attack=True, support_stats=stats)
    mods, _ = models.gem_stat_model([attack], main=attack, stats={models.CULLS_STAT: 1 / 25, "ShockChanceOnHit": 100})
    assert [(m["line"], round(m["scale"], 6)) for m in mods] == [("Gain 1% of Damage as Extra Lightning Damage", 8.0)]
    # (RECHECK4, the 1.0 text: "on Culling a Shocked or Electrocuted target": the Culls x the main skill's Shock chance)
    mods, _ = models.gem_stat_model([attack], main=attack, stats={models.CULLS_STAT: 1 / 25, "ShockChanceOnHit": 25,
                                                                  "ShockChanceOnCrit": 75, "CritChance": 50})
    assert [(m["line"], round(m["scale"], 6)) for m in mods] == [("Gain 1% of Damage as Extra Lightning Damage", 4.0)]
    mods, notes = models.gem_stat_model([attack], main=attack, stats={models.CULLS_STAT: 1 / 25})
    assert mods == [] and any("Shocked or Electrocuted" in n["basis"] for n in notes)
    other = Skill("Spark", group=2, support_stats=stats)
    assert models.thrill_shocked_share(other, {"ShockChanceOnHit": 100}, attack)[0] == 0.0  # (a side skill: not read)


RET = {"support_max_attack_damage_+%_final_from_current_poise": 40}


def test_retaliate_under_1_0_counts_the_share_with_buildup_from_parries(rules10):
    strike = Skill("Falling Thunder", group=1, attack=True, support_stats=RET)
    mods, notes = models.gem_stat_model([strike], main=strike, stats={})
    assert mods == [] and "no buildup source" in notes[0]["basis"]  # (no Parry / shield: 0)
    parry = Skill("Parry", group=2, attack=True)
    mods, notes = models.gem_stat_model([strike, parry], main=strike, stats={})
    share = 2.0 / models.PARRY_EVERY  # (the 2 s delay alone: the lower reading, no buildup size reported)
    assert [(m["line"], m["scale"], m.get("skill")) for m in mods] == [
        ("1% more Attack Damage", pytest.approx(35 * share), "Falling Thunder")]
    two = Skill("Falling Thunder", group=1, attack=True,
                support_stats={**RET, "support_hit_damage_stun_multiplier_+%_final_from_current_poise": 100})
    mods, _ = models.gem_stat_model([two, parry], main=two, stats={})
    assert mods[0]["scale"] == pytest.approx(40 * share)


def test_retaliate_keeps_0_5s_stun_bar_reading(rules05):
    strike = Skill("Falling Thunder", group=1, attack=True, support_stats=RET)
    mods, _ = models.gem_stat_model([strike], main=strike, stats={models.STUN_BAR_STAT: 0.25})
    assert mods[0]["scale"] == 10.0


def test_retaliate_ii_marker_is_asked_of_the_bridge():
    assert support10.RETALIATE_II_MARK in models.gem_stat_support_stats()


def test_pursuit_and_retreat_iii_are_35_recently_under_1_0(rules10):
    assert support10.recently_10(support10.RETREAT_III_STAT, 30, 2.0) == (35.0, 4.0)
    assert support10.recently_10(support10.PURSUIT_III_STAT, 30, 2.0) == (35.0, 4.0)
    eight = next(s for s in models.RETREAT_STATS if "8_seconds" in s)
    assert support10.recently_10(eight, 25, 8.0) == (25, 8.0)
    mods, notes = models.pursuit_model({"Boneshatter": {support10.PURSUIT_III_STAT: 30}}, {"Spear Throw": (0.5, "x")})
    import math
    assert mods[0]["scale"] == pytest.approx(35 * (1 - math.exp(-0.5 * 4)), rel=1e-3)
    assert models._retreat(Skill("Twister", support_stats={support10.RETREAT_III_STAT: 30})) == (35.0, 4.0)


def test_pursuit_and_retreat_iii_keep_0_5(rules05):
    assert support10.recently_10(support10.RETREAT_III_STAT, 30, 2.0) == (30, 2.0)


def test_retreat_iii_with_pobs_box_on_adds_1_0s_rest(rules10):
    twister = Skill("Twister", group=1, support_stats={support10.RETREAT_III_STAT: 30})
    mods, notes = models.retreat_model([twister], {}, twister, {}, {"conditionHitMeleeRecently": True})
    assert mods[0]["scale"] == pytest.approx(100 * (1.35 / 1.30 - 1), rel=1e-3)


def test_retreat_iii_main_presses_a_melee_skill_every_4_s_under_1_0(rules10):
    # (test_gem55's Twister + Whirling Slash at 0.5 s a press: 1.0's 4 s window costs 12.5% for 35%: x1.18, pressed)
    from tests.test_gem55 import ROWS, WHIRL
    three = Skill("Twister", 1, attack=True, support_stats={support10.RETREAT_III_STAT: 30})
    mods, notes = models.retreat_model([three, WHIRL], {"Speed": 3.0}, three, ROWS, {})
    assert "pressed every 4 s" in notes[0]["value"] and any(m.get("line") == "1% more Projectile Damage" and
                                                             m["scale"] == 35.0 for m in mods)


# --- 1.0.0 lines 1076-1157: new supports (builder/preview/supports_gem2.json / .py) --------------------------------
def test_new_supports_join_the_preview_rows_and_the_catalog_covers_the_queue():
    from builder import preview

    names = {r["name"] for r in preview.gem_rows()}
    assert {"Amplification", "Open Wound", "Open Wound II", "From the Icy Brink"} <= names
    gem = next(g for g in preview.gems() if g["name"] == "Amplification")
    assert gem["support"] and gem["preview"]
    cat = preview._gem2_file()["catalog"]
    assert len(cat) == 67 and len({c["line"] for c in cat}) == 67
    assert all(c["status"] in {"INSTALLED (preview layer)", "LABELLED 0", "WAITS-1.0-DATA",
                               "MODELLED (search layer)"} for c in cat)  # (R10 GEMR1: Meginord's Pride)
    amp = next(r for r in preview.gem_rows() if r["name"] == "Amplification")
    assert amp["model"]["constantStats"] == [["shock_effect_+%", 30]]


def test_open_wound_debuffs_the_bleeding_boss_once():
    from builder.preview import supports_gem2

    def build(gems):
        return SimpleNamespace(call=lambda name, **kw: {"groups": [{"index": 1, "gems": [{"name": n} for n in gems]},
                                                                   {"index": 2, "gems": [{"name": "Open Wound II"}]}]})
    mods, notes = supports_gem2.support_model(build(["Boneshatter", "Open Wound"]))
    assert len(mods) == 1 and mods[0]["name"] == "PhysicalDamageTaken" and mods[0]["value"] == 15.0
    assert mods[0]["enemyCondition"] == "Bleeding"
    none = SimpleNamespace(call=lambda name, **kw: {"groups": [{"index": 1, "gems": [{"name": "Boneshatter"}]}]})
    assert supports_gem2.support_model(none) == ([], [])


def test_from_the_icy_brink_counts_at_the_revived_recently_share():
    stats = {"gemb1_icy_brink_minion_gain_cold_%_if_revived_recently": 40,
             "gemb1_icy_brink_minion_physical_to_cold_%_if_revived_recently": 100}
    zombies = Skill("Raise Zombie", group=1, support_stats=stats, summon={"persistent": True, "duration": 0, "limit": 4})
    mods, notes = models.gem_stat_model([zombies], main=zombies, stats={})
    assert mods == [] and any("Icy Brink" in n["label"] for n in notes)  # (nothing kills them: 0, said)
    arsonist = Skill(models.ARSONIST, group=2, summon={"persistent": True, "duration": 0, "limit": 1})
    mods, _ = models.gem_stat_model([zombies, arsonist], main=zombies, stats={})
    got = {m["line"]: round(m["scale"], 6) for m in mods if m.get("skill") == "Raise Zombie"}
    # (test_models' Crazed Minions case: a kill every 3 s over 5 minions on one revive timer, MECHR60; at an even pace, MECHR61)
    deaths, wait, _ = models.shared_field(5, 0.0, 1 / 3, 7.5, steady=1 / 3)
    share = 4 / (5 / deaths - wait)
    assert share == pytest.approx(0.5246, abs=1e-3)
    assert got == {"Minions Gain 1% of Damage as Extra Cold Damage": pytest.approx(40 * share, rel=1e-3),
                   "Minions Convert 1% of Physical Damage to Cold Damage": pytest.approx(100 * share, rel=1e-3)}
    assert "gemb1_icy_brink_minion_gain_cold_%_if_revived_recently" in models.gem_stat_support_stats()
    # (MISSING3, U27) the real gem's third line: 200% more Freeze Buildup, at the same share
    real = "support_crazed_minions_minion_hit_damage_freeze_multiplier_+%_final_if_revived_recently"
    freezing = Skill("Raise Zombie", group=1, support_stats={real: 200}, summon={"persistent": True, "duration": 0, "limit": 4})
    mods, _ = models.gem_stat_model([freezing, arsonist], main=freezing, stats={})
    assert {m["line"]: round(m["scale"], 6) for m in mods if m.get("skill") == "Raise Zombie"} == {
        "Minions have 1% more Freeze Buildup": pytest.approx(200 * share, rel=1e-3)}
    assert models.gem_stat_model([freezing], main=freezing, stats={})[0] == [] and real in models.gem_stat_support_stats()


# --- the 11 Dec fill (builder/search/support10_data.py) -------------------------------------------------------------
def test_the_reader_takes_a_support_from_the_export_tables():
    from builder.search import support10_data as d

    # (RECHECK4, 11 Dec, the manager's 10:20: GEMB1 retired) the reader reads the NEWEST export, the 1.0 one since
    # 27312575 (Crazed Minions 40 there, 30 in 0.5's 26650308): pinned to the value of the folder it reads, and 0.5's
    # folder read explicitly.
    value = 40 if d.is_1_0_export() else 30
    old = d.support_row("Crazed Minions", folder=d.ROOT / "game-26650308")
    if old is not None:  # (the 0.5 export kept on this machine)
        assert old["stats"] == {"support_crazed_minions_minion_damage_+%_final_if_revived_recently": 30}
    row = d.support_row("Crazed Minions")
    assert row["grantedEffectId"] == "SupportCrazedMinionsPlayer"
    assert row["stats"] == {"support_crazed_minions_minion_damage_+%_final_if_revived_recently": value}
    assert row["require"] == ["Minion", "Persistent", "AND"] and row["exclude"] == ["MinionsAreUndamagable"]
    assert "Revived" in row["texts"]["support_crazed_minions_minion_damage_+%_final_if_revived_recently"]
    assert set(row["require"]) <= d.pob_skill_types()
    gem = d.preview_row(row)
    assert gem["model"]["constantStats"] == [["support_crazed_minions_minion_damage_+%_final_if_revived_recently", value]]
    assert d.game_value("Crazed Minions", r"damage_\+%_final", 0)[0] == float(value)
    assert d.game_value("Crazed Minions", r"no_such", 7.0)[0] == 7.0  # (no matching stat: the provisional default)
    assert d.support_row("No Such Support") is None


def test_a_missing_1_0_support_fails_loudly():
    from builder.search import support10_data as d

    with pytest.raises(d.MissingSupports) as err:
        d.check_catalog(["Crazed Minions", "No Such Support"])
    assert "No Such Support" in str(err.value) and "Crazed Minions" not in str(err.value).split(": ", 1)[1]


def test_the_1_0_export_holds_every_catalog_support():
    """Fails loudly once a 1.0 export is the newest and any of the 67 new supports is missing from it."""
    from builder.search import support10_data as d

    if not d.is_1_0_export():
        pytest.skip(f"the newest export ({d.newest_game_dir().name}) is 0.5's: the 1.0 fill waits for REL1's export")
    d.check_catalog()


def test_on_a_0_5_export_the_constants_stay_provisional_and_no_export_rows():
    from builder.search import support10_data as d

    if d.is_1_0_export():
        pytest.skip("a 1.0 export is present")
    assert support10.filled("PURSUIT_III_MORE_1_0") == (35.0, "provisional (the newest export is 0.5's)")
    assert support10.value("PRACTICAL_MAGIC_I_MORE_1_0") == 15.0
    assert d.export_rows() == ()


def test_retaliate_reads_refutations_blocks_in_its_buff(rules10):
    from builder.search import boss_hits, recovery

    strike = Skill("Falling Thunder", group=1, attack=True, support_stats=RET)
    refute = Skill("Refutation", group=2, attack=True, cooldown=8.0)
    share, why, _ = support10.stun_buildup_share(strike, {"_skills": [strike, refute]}, strike)
    unavoidable, evadable = boss_hits.shares({})
    wait = 0.7 / max(1 - unavoidable - evadable, 0.0)
    own = min(1.0, (max(0.0, recovery.REFUTATION_BUFF_SECONDS - wait) + 2.0) / (recovery.REFUTATION_BUFF_SECONDS + 8.0))
    parry = 2.0 / models.PARRY_EVERY  # (its parries, the existing source: the larger one taken)
    assert share == pytest.approx(max(own, parry)) and "Refutation's blocks" in why
    raised = Skill("Raise Shield", group=3)
    assert "Raise Shield" in support10.stun_buildup_share(strike, {"_skills": [strike, raised]}, strike)[1]
