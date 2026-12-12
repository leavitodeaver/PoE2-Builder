"""REWORK1 (12 Dec 2026): the 1.0 gem reworks PoB's 1.0 data counts nothing for, or wrongly (models.py's REWORK1
section). Pure: no PoB."""
import math
from pathlib import Path

import pytest

from builder.search import assumptions, models
from builder.search.models import Skill


class FakeBuild:
    """build.call("activeSkills", supportStats=...) with fixed rows."""

    def __init__(self, rows):
        self.rows = rows

    def call(self, what, **kw):
        assert what == "activeSkills"
        return {"skills": self.rows}


# --- Chain I-III: "less Hit damage after Chaining" --------------------------------------------------------------------

def test_chain_after_factor_reads_the_1_0_stat_or_0_5s():
    assert models.chain_after_factor({models.CHAIN_AFTER_STAT_10: -30}, True)[0] == pytest.approx(0.7)
    assert models.chain_after_factor({models.CHAIN_HIT_STAT_05: -50}, True)[0] == pytest.approx(0.5)
    assert models.chain_after_factor({models.CHAIN_AFTER_STAT_10: -40}, False) == (1.0, "")  # 0.5 rules: PoB has it
    assert models.chain_after_factor({}, True) == (1.0, "")


def test_chain_after_10_follows_the_rules_and_the_skill(monkeypatch):
    rows = [{"name": "Rolling Magma", "supportStats": {models.CHAIN_AFTER_STAT_10: -30}},
            {"name": "Spark", "supportStats": {}}]
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert assumptions.chain_after_10(FakeBuild(rows), "Rolling Magma")[0] == pytest.approx(0.7)
    assert assumptions.chain_after_10(FakeBuild(rows), "Spark") == (1.0, "")
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.chain_after_10(FakeBuild(rows), "Rolling Magma") == (1.0, "")


def test_rolling_magma_chained_bounces_keep_chains_penalty_not_the_first_impact():
    magma = Skill("Rolling Magma", attack=True)
    # test_covp2's case: impacts k = 0 and 1 reach (x(1 + 1.1) before); k = 1 is chained: 1 + 1.1 x 0.7
    plain = models.rolling_magma_model(magma, 3, 10.0, 1.4, 1.5)[0][0]["value"]
    mods, notes = models.rolling_magma_model(magma, 3, 10.0, 1.4, 1.5, after_chain=0.7, after_how="Chain I")
    assert math.isclose(plain, 110.0, abs_tol=1e-3)
    assert math.isclose(mods[0]["value"], 100 * (1 + 1.1 * 0.7 - 1), abs_tol=1e-3)
    assert "each chained impact x0.70 (Chain I)" in notes[0]["basis"]
    # one impact reaching: nothing chained, nothing changes
    assert models.rolling_magma_model(magma, 3, 0.0, 0.2, 0.5, after_chain=0.7)[0] == []


def test_shockchain_rod_waves_keep_chains_penalty():
    sc = Skill(name="Shockchain Arrow")
    plain = models.added_total(models.shockchain_rod_model(sc, 1.0, 3, 5000.0, 2000.0, "t")[0])
    mods, notes = models.shockchain_rod_model(sc, 1.0, 3, 5000.0, 2000.0, "t", after_chain=0.5, after_how="Chain II")
    assert models.added_total(mods) == pytest.approx(plain * 0.5)
    assert "x0.50, Chain II" in notes[0]["basis"]


# --- the five triggered skills that scale with the supported skill's level (1.0) ---------------------------------------

class FakeGroupsBuild:
    def __init__(self, rows, groups):
        self.rows, self._groups = rows, groups

    def call(self, what, **kw):
        assert what == "activeSkills"
        return {"skills": self.rows}

    def groups(self):
        return self._groups


def test_triggered_level_tables_match_the_1_0_notes_at_level_20():
    t = models.TRIGGERED_LEVEL_SCALING_10
    assert {k: len(v) for k, v in t.items()} == dict.fromkeys(t, 40)
    # 1.0.0 Support Gem Changes: 109% / 234% / 109% / 156% / 62% at level 20; level 1 = 0.5's fixed %
    assert [t[k][19] for k in ("Brambles", "Caltrops", "Crater", "Stomping Ground Shockwave", "Volcanic Eruption")] \
        == [1.09, 2.34, 1.09, 1.56, 0.62]
    assert [t[k][0] for k in ("Brambles", "Caltrops", "Crater", "Stomping Ground Shockwave", "Volcanic Eruption")] \
        == [0.35, 0.75, 0.35, 0.5, 0.2]
    assert models.triggered_level_more_10("Brambles", 20) == pytest.approx(100 * (1.09 / 0.35 - 1))
    assert models.triggered_level_more_10("Brambles", 99) == pytest.approx(100 * (2.9 / 0.35 - 1))  # clamped to 40
    assert models.triggered_level_more_10("Brambles", 1) == 0.0
    assert models.triggered_level_more_10("Spark", 20) == 0.0


def _bramble_build():
    rows = [{"name": "Brambles", "group": 2}, {"name": "Boneshatter", "group": 2}]
    groups = [{"index": 2, "gems": [{"name": "Brambleslam", "support": True, "level": 1},
                                    {"name": "Boneshatter", "support": False, "level": 20}]}]
    return FakeGroupsBuild(rows, groups)


def test_triggered_level_10_only_over_0_5_data_under_1_0_rules(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    mods, notes = assumptions.triggered_level_10(_bramble_build())
    assert len(mods) == 1 and mods[0]["skill"] == "Brambles" and mods[0]["group"] == 2
    assert mods[0]["value"] == pytest.approx(100 * (1.09 / 0.35 - 1), abs=0.01)
    assert "level 20: x3.11" in notes[0]["value"]
    monkeypatch.setattr(models, "POB_DATA_05", False)  # the overlay: PoB's 40 levels + installGrantedLevel
    assert assumptions.triggered_level_10(_bramble_build()) == ([], [])
    monkeypatch.setattr(models, "POB_DATA_05", True)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.triggered_level_10(_bramble_build()) == ([], [])


# --- Fresh Clip I / II ---------------------------------------------------------------------------------------------

CLIP = {"BoltCount": 5, "TotalFiringTime": 1.0, "EffectiveReloadTime": 1.0, "ChanceToNotConsumeAmmo": 0}


def test_bolts_reloaded_is_pobs_average_floored():
    assert models.bolts_reloaded(CLIP, 6.0) == 15.0 and models.bolts_reloaded(CLIP, 8.0) == 20.0
    assert models.bolts_reloaded({**CLIP, "ChanceToNotConsumeAmmo": 101}, 8.0) == 0.0
    assert models.bolts_reloaded({**CLIP, "TotalFiringTime": 1.3}, 8.0) == 17.0  # 17.39 floored


def test_fresh_clip_i_moves_from_6_to_8_seconds():
    more, how = models.fresh_clip_i_more_10(1.0, CLIP)
    assert more == pytest.approx(100 * (1.20 / 1.15 - 1))
    assert "20 bolts in 8 s (0.5's 6 s: 15)" in how
    assert models.fresh_clip_i_more_10(0.0, CLIP)[0] == 0.0


class FakeClipBuild:
    def __init__(self, per_bolt):
        self.per_bolt = per_bolt

    def call(self, what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": "Fragmentation Rounds", "group": 1,
                                "supportStats": {models.FRESH_CLIP_I_STAT_05: self.per_bolt}}]}
        return CLIP


def test_fresh_clip_10_gates(monkeypatch):
    main = Skill("Fragmentation Rounds", group=1, attack=True)
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    mods, notes = assumptions.fresh_clip_10(FakeClipBuild(1), main)
    assert mods[0]["skill"] == "Fragmentation Rounds" and mods[0]["group"] == 1
    assert mods[0]["value"] == pytest.approx(100 * (1.20 / 1.15 - 1), abs=0.01)
    assert assumptions.fresh_clip_10(FakeClipBuild(0), main) == ([], [])
    monkeypatch.setattr(models, "POB_DATA_05", False)  # the overlay: stat_maps_10.txt counts it
    assert assumptions.fresh_clip_10(FakeClipBuild(1), main) == ([], [])
    monkeypatch.setattr(models, "POB_DATA_05", True)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.fresh_clip_10(FakeClipBuild(1), main) == ([], [])


def test_fresh_clip_stat_maps_10_entries():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "tools" / "pbexport" / "stat_maps_10.txt").read_text(encoding="utf-8")
    assert ("@@ support_damage_+%_final_per_crossbow_bolt_reloaded_in_past_8_seconds | skill:SupportFreshClipPlayer\n"
            'mod("Damage", "MORE", nil, 0, 0, { type = "Multiplier", var = "BoltsReloadedPastEightSeconds" }),') in text
    assert ("@@ support_damage_+%_final_per_crossbow_bolt_reloaded_in_past_4_seconds | skill:SupportFreshClipPlayerTwo\n"
            'mod("Damage", "MORE", nil, 0, 0, { type = "Multiplier", var = "BoltsReloadedPastEightSeconds", div = 2 }),'
            ) in text


# --- Brutality I / II / III ------------------------------------------------------------------------------------------

def test_brutality_stat_maps_10_entries():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "tools" / "pbexport" / "stat_maps_10.txt").read_text(encoding="utf-8")
    assert ('@@ non_skill_base_all_damage_%_to_gain_as_physical | SkillStatMap\n'
            'mod("DamageGainAsPhysical", "BASE", nil),') in text
    assert ('@@ support_steel_infusion_elemental_damage_+%_final | SkillStatMap\n'
            'mod("ElementalDamage", "MORE", nil),') in text


class FakeBrutalityBuild:
    def call(self, what, **kw):
        assert what == "activeSkills"
        return {"skills": [{"name": "Boneshatter", "group": 1, "supportStats": {models.BRUTALITY_IGNORE_STAT_05: 20}},
                           {"name": "Boneshatter", "group": 1, "supportStats": {models.BRUTALITY_IGNORE_STAT_05: 20}},
                           {"name": "Spark", "group": 2, "supportStats": {}}]}


def test_brutality_iii_chance_taken_back_over_0_5_data_only(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    mods, notes = assumptions.brutality_10(FakeBrutalityBuild())
    assert mods == [{**models.raw_mod("ChanceToIgnoreEnemyPhysicalDamageReduction", "BASE", -20, skill="Boneshatter",
                                      tag=models.BRUTALITY_TAG), "group": 1}]
    assert "Boneshatter: -20%" in notes[0]["value"]
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert assumptions.brutality_10(FakeBrutalityBuild()) == ([], [])
    monkeypatch.setattr(models, "POB_DATA_05", True)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.brutality_10(FakeBrutalityBuild()) == ([], [])


# --- Charge Inhibitor ------------------------------------------------------------------------------------------------

def test_charge_inhibitor_more_10():
    assert models.charge_inhibitor_more_10(4, {"PowerCharges": 3})[0] == pytest.approx(100 * (1.15 / 1.04 - 1))
    two = {"PowerCharges": 3, "FrenzyCharges": 1, "EnduranceCharges": 0}
    assert models.charge_inhibitor_more_10(4, two) == (pytest.approx(100 * (1.15 / 1.04 ** 2 - 1)), 2)
    assert models.charge_inhibitor_more_10(4, {}) == (0.0, 0)


class FakeInhibitorBuild:
    def call(self, what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": "Spark", "group": 3, "supportStats": {models.CHARGE_INHIBITOR_STAT_05: 4}}]}
        return {"PowerCharges": 2}


def test_charge_inhibitor_10_gates(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    mods, notes = assumptions.charge_inhibitor_10(FakeInhibitorBuild())
    assert mods[0]["skill"] == "Spark" and mods[0]["group"] == 3
    assert mods[0]["value"] == pytest.approx(100 * (1.15 / 1.04 - 1), abs=0.01)
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert assumptions.charge_inhibitor_10(FakeInhibitorBuild()) == ([], [])


def test_charge_inhibitor_stat_maps_10_entry():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "tools" / "pbexport" / "stat_maps_10.txt").read_text(encoding="utf-8")
    assert ('@@ support_charge_inhibitor_damage_+%_final_if_you_have_charge | skill:SupportChargeInhibitionPlayer\n'
            'mod("Damage", "MORE", nil, 0, 0, { type = "MultiplierThreshold", varList = { "FrenzyCharge", "PowerCharge", '
            '"EnduranceCharge" }, threshold = 1 }),') in text


# --- Pin II ----------------------------------------------------------------------------------------------------------

class FakePinBuild:
    def call(self, what, **kw):
        return {"skills": [{"name": "Lightning Spear", "group": 2, "supportStats": {models.PIN_II_STAT_05: 50}},
                           {"name": "Spark", "group": 4, "supportStats": {models.PIN_II_STAT_05: 50}}]}

    def groups(self):
        return [{"index": 2, "gems": [{"name": "Lightning Spear"}, {"name": "Pin II", "support": True}]},
                {"index": 4, "gems": [{"name": "Spark"}]}]


def test_pin_ii_moves_from_immobilised_to_pinned_over_0_5_data(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    mods, notes = assumptions.pin_ii_10(FakePinBuild())
    assert [(m["value"], m["enemyCondition"], m["group"]) for m in mods] == [(-50, "Immobilised", 2), (30, "Pinned", 2)]
    assert notes[0]["value"].startswith("Lightning Spear: +30%")
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert assumptions.pin_ii_10(FakePinBuild()) == ([], [])


def test_pin_ii_stat_maps_10_entry():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "tools" / "pbexport" / "stat_maps_10.txt").read_text(encoding="utf-8")
    assert ('@@ pinned_enemies_have_enemy_critical_strike_chance_+%_against_self | skill:SupportPinPlayerTwo\n'
            'mod("CritChance", "INC", nil, 0, 0, { type = "ActorCondition", actor = "enemy", var = "Pinned" }),') in text


# --- Innocence's Ambition (was Flamepierce) ----------------------------------------------------------------------

class FakeFlameBuild:
    def call(self, what, **kw):
        return {"skills": [{"name": "Lightning Arrow", "group": 1, "supportStats": {models.FLAMEPIERCE_STAT_05: 100}},
                           {"name": "Spark", "group": 2, "supportStats": {}}]}


def test_innocences_ambition_headline_0_on_a_lone_boss_the_piercing_hit_a_row(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    for data05, build in ((True, FakeFlameBuild()), (False, FakeFlameBuild10())):
        monkeypatch.setattr(models, "POB_DATA_05", data05)
        mods, notes = assumptions.innocences_ambition_10(build)
        assert mods == [] and "Lightning Arrow: 0 against a lone boss" in notes[0]["value"]
        assert "+20 to 30 added Fire" in notes[0]["basis"] and "UNVERIFIED" in notes[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.innocences_ambition_10(FakeFlameBuild()) == ([], [])


class FakeFlameBuild10:
    def call(self, what, **kw):
        return {"skills": [{"name": "Lightning Arrow", "group": 1, "supportStats": {models.FLAMEPIERCE_STAT_10: 20}}]}


def test_innocences_ambition_not_in_stat_maps_10():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "tools" / "pbexport" / "stat_maps_10.txt").read_text(encoding="utf-8")
    assert "@@ flamepierce_" not in text


# --- Olroth's Conviction ---------------------------------------------------------------------------------------

class FakeOlrothBuild:
    def call(self, what, **kw):
        return {"skills": [{"name": "Infernal Cry", "group": 3, "supportStats": {models.OLROTH_EMPOWERS: 2}},
                           {"name": "Spark", "group": 2, "supportStats": {}},
                           {"name": "Barrage", "group": 4, "supportStats": {models.OLROTH_EMPOWERS: 2},
                            "disabled": True}]}


def test_olroth_ward_cost_flat_500_over_0_5_data_only(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    mods, notes = assumptions.olroth_ward_cost_10(FakeOlrothBuild())
    assert [(m["name"], m["value"], m["group"]) for m in mods] == [
        ("WardCostAsPercentOfManaCost", -100, 3), ("WardCostAsPercentOfLifeCost", -100, 3), ("WardCostNoMult", 500, 3)]
    assert "Infernal Cry" in notes[0]["value"] and "Barrage" not in notes[0]["value"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.olroth_ward_cost_10(FakeOlrothBuild()) == ([], [])
    monkeypatch.delenv("POE2_RULES")
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert assumptions.olroth_ward_cost_10(FakeOlrothBuild()) == ([], [])


def test_olroth_stat_maps_10_entry():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "tools" / "pbexport" / "stat_maps_10.txt").read_text(encoding="utf-8")
    assert '@@ base_ward_cost_+ | skill:SupportOlrothsConvictionPlayer\nmod("WardCostNoMult", "BASE", nil),' in text


# --- Uhtred's Rite's Mana Cost Efficiency (its Life-flask MORE is GAP6's flasks.uhtred_rite_10) ---------------------

def test_uhtred_rite_mana_efficiency_8_seconds_after_a_mana_flask_use(monkeypatch):
    from types import SimpleNamespace

    from builder.search import flasks

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(flasks, "uses_per_second", lambda info, gain, raw, pool: (0.1, "every 10 s"))
    monkeypatch.setattr(flasks.Charges, "of", classmethod(lambda cls, build: None))
    flask = SimpleNamespace(name="Ultimate Mana Flask", raw="Ultimate Mana Flask")
    skills_05 = [{"name": "Herald of Ice", "group": 2, "supportStats": {flasks.UHTRED_MANA_STATS[0]: 20}},
                 {"name": "Spark", "group": 1, "supportStats": {}}]

    def call(what, **kw):
        return {"skills": skills} if what == "activeSkills" else {"results": [{"kind": "Mana"}]}
    build = SimpleNamespace(equipped={"Flask 2": flask}, call=call)
    skills = skills_05
    monkeypatch.setattr(models, "POB_DATA_05", True)
    mods, rows = flasks.uhtred_rite_mana_10(build)
    assert [(m["name"], m["value"], m.get("condition"), m["group"]) for m in mods] == [
        ("ManaCostEfficiency", -20, "UsingManaFlask", 2), ("ManaCostEfficiency", pytest.approx(16.0), None, 2)]
    assert "80%" in rows[0]["value"] and "Herald of Ice" in rows[0]["value"]
    # over PoB's 1.0 data: its 1.0 stat, nothing to take back
    skills = [{"name": "Herald of Ice", "group": 2, "supportStats": {flasks.UHTRED_MANA_STATS[1]: 20}}]
    monkeypatch.setattr(models, "POB_DATA_05", False)
    mods, rows = flasks.uhtred_rite_mana_10(build)
    assert [(m["value"], m.get("condition")) for m in mods] == [(pytest.approx(16.0), None)]
    # no Mana flask: 0 (and the take-back alone over 0.5 data)
    build.equipped = {}
    mods, rows = flasks.uhtred_rite_mana_10(build)
    assert mods == [] and "no Mana flask" in rows[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert flasks.uhtred_rite_mana_10(build) == ([], [])


# --- Rising Tempest (Tempestuous Tempo): 1.0's 8 s window and its 1.0 id (AUDIT87) -----------------------------------

@pytest.mark.parametrize("stat", [models.RISING_TEMPEST_STAT, models.RISING_TEMPEST_STAT_10])
def test_rising_tempest_8_seconds_under_1_0_rules_on_either_id(monkeypatch, stat):
    main = Skill("Spark", 1, spell=True, support_stats={stat: 12})  # Lightning, used nonstop
    nova = Skill("Ice Nova", 2, spell=True)  # Cold, pressed 0.125 a second
    rows = {2: {"index": 2, "name": "Ice Nova", "speed": 1.5, "_press": None}}
    stats = {"Speed": 1.0, models.PRESS_CHOICES_KEY: {"Ice Nova": 0.125}}
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = models.rising_tempest_model([main, nova], stats, main, rows)
    assert mods[0]["value"] == pytest.approx(24.0)  # Cold all the time: 8 s x 0.125 = 1
    assert "past 8 s" in notes[0]["basis"] and "every 8 s" in notes[0]["play"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    mods, notes = models.rising_tempest_model([main, nova], stats, main, rows)
    assert mods[0]["value"] == pytest.approx(18.0)  # 0.5's 4 s: Cold half the time


def test_rising_tempest_both_ids_answering_count_once(monkeypatch):
    """AUDIT87 A80-46: over a regenerated overlay both ids can answer 12: still 12% a type, not 24%."""
    both = Skill("Spark", 1, spell=True, support_stats={models.RISING_TEMPEST_STAT: 12, models.RISING_TEMPEST_STAT_10: 12})
    assert models.tempest_per(both) == 12.0
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, _ = models.rising_tempest_model([both], {"Speed": 1.0}, both, {})
    assert mods[0]["value"] == pytest.approx(12.0)  # Lightning only, its own type: 1 x 12


# --- AUDIT87 pass 32: the readers of base_skill_effect_duration over the 1.0 overlay ----------------------------------

_OVERLAY_27335028 = Path(__file__).resolve().parents[1].parent.parent.parent / "data" / "pob-data-1_0" / "game-27335028"
# Each reader of base_skill_effect_duration (by meaning: the tool's code that reads it from a skill's level stats) and
# the skill(s) it reads: all keep the id in 1.0 but Emergency Reload (renamed: base_osm_duration, reader_renames.txt's
# alias) and Hammer of the Gods (1.0: unscalable, models.GLORY_UNSCALABLE_10).
DURATION_READERS = {
    "assumptions.rite_of_restoration": ["Rite of Restoration"],
    "assumptions.glory_instances": ["Walking Calamity", "Apocalypse", "Skyfall", "Starborn Onslaught"],
    "conditions.WITHERING_PRESENCE_STATS": ["Withering Presence"],
    "conditions.SHOCKED_GROUND_DURATION_STAT": ["Vivid Stampede", "Gathering Storm", "Blade Conduit"],
    "conditions (Arcane Surge's Unbound read)": ["Unbound Avatar"],
    "models._lunar_blessing_times": ["Lunar Blessing"],
    "models.TORNADO_DURATION_STAT": ["Tornado Shot"],
    "recovery.BARKSKIN_DURATION_STAT": ["Barkskin"],
}


def _overlay_skills_by_name():
    import re
    out = {}
    for f in (_OVERLAY_27335028 / "Data" / "Skills").glob("*.lua"):
        text = f.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'^skills\["([^"]+Player)"\] = \{\n\tname = "([^"]+)"(.*?)(?=^skills\[|\Z)', text, re.S | re.M):
            out.setdefault(m.group(2), []).append(m.group(3))
    return out


def test_every_duration_reader_still_reads_its_skill_over_the_overlay():
    if not (_OVERLAY_27335028 / "Data" / "Skills").is_dir():
        pytest.skip("no 27335028 overlay")
    skills = _overlay_skills_by_name()
    for reader, names in DURATION_READERS.items():
        for name in names:
            assert any('"base_skill_effect_duration"' in b for b in skills[name]), (reader, name)
    # the two that lost it: renamed (the alias answers it) / made unscalable (the reader skips it under 1.0)
    assert not any('"base_skill_effect_duration"' in b for b in skills["Emergency Reload"])
    assert any('{ "base_osm_duration", 6000 }' in b for b in skills["Emergency Reload"])
    assert any('{ "skill_unscalable_fall_time_ms", 2500 }' in b for b in skills["Hammer of the Gods"])


def test_the_regen_aliases_base_skill_effect_duration_to_base_osm_duration(tmp_path):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "pbexport"))
    import regen_pob_data as regen
    tables = Path(__file__).resolve().parents[1].parent.parent.parent / "data" / "game-27335028" / "tables"
    if not (tables / "Stats.json").is_file():
        pytest.skip("no 27335028 tables")
    written, skipped = regen.write_bridge_stat_renames(tmp_path, tables)
    assert "base_skill_effect_duration -> base_osm_duration" in written and skipped == []


def test_emergency_reload_reads_the_aliased_seconds():
    """Over the overlay the bridge answers base_skill_effect_duration with base_osm_duration's value (6000 at every
    level): the reader takes what it is given (4000 here, to tell it from its 6 s fallback); none: the 6 s."""
    from builder.search.models import emergency_reload_clip
    got = Skill("Emergency Reload", 2, level_stats={"base_skill_effect_duration": 4000})
    assert "within 4 s" in emergency_reload_clip(got, {"Speed": 1.0})[2]
    assert "within 6 s" in emergency_reload_clip(Skill("Emergency Reload", 2), {"Speed": 1.0})[2]


class _GloryBuild:
    def __init__(self):
        self.glory_instances = None

    def groups(self):
        return [{"index": 1, "skills": [{"name": "Hammer of the Gods"}]},
                {"index": 2, "skills": [{"name": "Walking Calamity"}]}]

    def call(self, what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": "Hammer of the Gods", "group": 1,
                                "levelStats": {"base_skill_effect_duration": 2500}},
                               {"name": "Walking Calamity", "group": 2,
                                "levelStats": {"base_skill_effect_duration": 10000}}]}
        return {"rates": [{"duration": 3.75 if kw["indices"] == [1] else 15.0}]}  # the build's +50% duration


def test_glory_instances_hammer_of_the_gods_unscalable_under_1_0(monkeypatch):
    a = object.__new__(assumptions.Assumptions)
    a.build = _GloryBuild()
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert a.glory_instances() == {"Walking Calamity": 15.0}  # Hammerfall: its base 2.5 s (GLORY_INSTANCE)
    assert models.glory_instance("Hammer of the Gods", {"_glory_instances": a.glory_instances()}) == 2.5
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert a.glory_instances() == {"Hammer of the Gods": 3.75, "Walking Calamity": 15.0}
