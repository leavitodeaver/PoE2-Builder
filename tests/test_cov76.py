"""COV76 (coverage worker, list coverage82_A, 9 Dec 2026): pure tests (no PoB)."""
from pathlib import Path

import pytest

from builder.search import models


def test_lightning_mirage_body_grows_its_hit_with_the_beasts_level():
    one = models.beast_mirage_body("MonsterLightningMirage1", None)
    assert one["type"] == "mirage" and one["hit"] == {"Lightning": [8.0, 23.0]} and one["cooldown"] == 2.0
    high = models.beast_mirage_body("MonsterLightningMirage2", 80)
    assert high["skill"] == "GSMonsterModLightningMirageAOE2" and high["hit"]["Lightning"][0] > 8.0 * 10


def test_lightning_mirage_explodes_once_a_cooldown_after_the_next_landed_hit():
    """Manager's ruling 9 Dec 00:27: 'it works' is the headline. One landed hit a second on the beast: a clone every
    2 + 1 = 3 s; the fewest landed hits of several presets (the lower reading); no hit: 0."""
    body = {"hit": {"Lightning": [100.0, 300.0]}, "cooldown": 2.0}
    presets = {"a": (2.0, [(1.0, 500.0), (1.0, 200.0)]), "b": (4.0, [(0.5, 900.0)])}
    dps, how = models.beast_mirage_model(body, presets, {"Lightning": 50}, 1.0)
    # preset b: 0.125 hits a second -> a clone every 2 + 8 = 10 s; 200 x 0.5 = 100 a clone
    assert dps == pytest.approx(100 / 10) and "b lands" in how and "row: 0" in how
    assert models.beast_mirage_model(body, {"a": (2.0, [(1.0, 1.0)])}, {}, 0.5)[0] == pytest.approx(200 / 4 * 0.5)  # (0.5 hits a second: every 2 + 2 s)
    assert models.beast_mirage_model(body, {}, {}, 1.0)[0] == 0.0


def test_beast_grounds_carries_a_mirage_body_for_the_mod():
    catalog = {"mods": {"MonsterLightningMirage1": {"kind": "reported", "label": "Lightning Mirage"}}, "monsters": {}}
    out = models.beast_grounds([{"mods": ["MonsterLightningMirage1"], "group": 3, "level": 1, "beast": "Wolf"}], catalog)
    assert [g["type"] for g in out] == ["mirage"] and out[0]["group"] == 3


def test_abyss_meteor_and_soulcano_take_the_users_stand_in_clocks_as_bursts():
    """THE USER 9 Dec 00:47: the stand-ins are the headline (LOW): Meteor every 6 s, Soulcano every 3.25 s, each hit
    split by its own Fire conversion, grown to the beast's level, rows half / double / 0."""
    catalog = models.beast_catalog()
    out = models.beast_grounds([{"mods": ["MonsterAbyssMeteor", "MonsterAbyssSoulcano1"], "group": 2, "level": 1,
                                 "beast": "Wolf"}], catalog)
    meteor, soulcano = out
    assert meteor["type"] == "burst" and meteor["every"] == 6.0 and soulcano["every"] == 3.25
    assert meteor["hit"]["Fire"] == pytest.approx([9.6, 14.4]) and meteor["hit"]["Physical"] == pytest.approx([6.4, 9.6])
    assert soulcano["hit"]["Fire"] == pytest.approx([7.0, 10.5])
    assert [r[0] for r in meteor["every_rows"]] == [3.0, 12.0, 0.0]
    high = models.beast_grounds([{"mods": ["MonsterAbyssMeteor"], "group": 2, "level": 80}], catalog)[0]
    assert high["hit"]["Fire"][0] > 9.6 * 10


def test_incinerate_consumes_one_fire_infusion_a_sustain_step_not_a_cast():
    """RESEARCH101 R101-78: Incinerate re-runs its 'on use' every 500% of its cast time while channelled, each step
    consuming a held Fire Infusion: its consume checks are its casts / 5 (before: every cast)."""
    from builder.search import conditions

    checks, how = conditions.incinerate_infusion_uses(4.0, 500.0)
    assert checks == pytest.approx(0.8) and "R101-78" in how
    assert conditions.incinerate_infusion_uses(4.0, 0.0)[0] == pytest.approx(0.8)  # (no stat read: the 500% default)
    assert conditions.incinerate_infusion_uses(4.0, 250.0)[0] == pytest.approx(1.6)


def test_grim_pillars_press_cap_divides_its_limit_by_the_pillars_a_press():
    """COV76-V2 (the manager 9 Dec 01:26): 8 pillars a press against a Limit of 20 over 10 s -> 0.25 presses a
    second, not 2.0 (an OVERCOUNT before)."""
    row = {"name": "Grim Pillars", "duration": 10.0, "instanceLimit": 20, "instancesPerPress": 8}
    presses, how = models.duration_press_rate(row, 3.0)
    assert presses == pytest.approx(0.25) and "8 a press" in how
    assert models.duration_press_rate(row, 0.2)[0] == pytest.approx(0.2)  # (under the cap: the chosen rate)


def test_a_one_object_skill_keeps_its_limit_over_duration_cap():
    row = {"name": "Frozen Locus", "duration": 8.0, "instanceLimit": 4, "projectileCount": 3}
    presses, how = models.duration_press_rate(row, 3.0)
    assert presses == pytest.approx(0.5) and "a press" not in how
    assert models.instances_per_press(row) == (1.0, "")


def test_lightning_rod_counts_one_rod_a_projectile_and_never_falls_below_keeping_one_up():
    row = {"name": "Lightning Rod", "duration": 20.0, "instanceLimit": 10, "projectileCount": 4}
    assert models.instances_per_press(row)[0] == 4.0
    assert models.duration_press_rate(row, 3.0)[0] == pytest.approx(10 / (4 * 20))
    big = {"name": "Grim Pillars", "duration": 10.0, "instanceLimit": 4, "instancesPerPress": 8}
    assert models.duration_press_rate(big, 3.0)[0] == pytest.approx(0.1)  # (once per its duration, the floor)


def test_lodged_spears_count_every_thrown_projectile():
    from builder.search import conditions
    row = {"name": "Storm Lance", "projectileCount": 2}
    zap = {"ShockChancePerHit": 50, "duration": 6.0, "instanceLimit": 10, "HitChance": 100}
    got = conditions.lodged_zap_source(row, zap, 1.0, "always", 0.5)
    assert got[1] == pytest.approx(min(10, 0.5 * 2 * 6) / 0.8) and "2 spears" in got[5]


def test_frozen_spite_headline_reads_the_bosss_frozen_share():
    """COV76-V6 (the manager 9 Dec 01:26): an UNDERCOUNT before (headline 0 with a source at hand)."""
    notes = models.frozen_spite_model(0.2, 5000.0, 0.3, "test")
    assert notes[0]["value"] == "30.0 DPS" and notes[0]["confidence"] == "MEDIUM-LOW" and "Frozen" in notes[0]["basis"]
    assert models.frozen_spite_model(0.2, 5000.0, 0.0)[0]["value"] == "0.0 DPS"  # (no Freeze source: 0)


def test_kills_of_frozen_or_chilled_enemies_are_gated_by_those_shares(monkeypatch):
    from builder.search import conditions
    base = {"_kills": (0.5, 0.5, "the adds")}
    monkeypatch.setattr(conditions.models, "immobilised_share", lambda stats, ailment: (0.2, "x"))
    monkeypatch.setattr(conditions, "chilled_share", lambda stats: 0.5)
    rate, how = conditions.kill_events("on killing a frozen enemy", dict(base))
    assert rate == pytest.approx(0.1) and "Frozen" in how
    assert conditions.kill_events("on killing a chilled enemy", dict(base))[0] == pytest.approx(0.25)
    both, how = conditions.kill_events("on killing a chilled or frozen enemy", dict(base))
    assert both == pytest.approx(0.5 * (1 - 0.8 * 0.5)) and "Chilled or Frozen" in how
    assert conditions.kill_events("on killing a cursed enemy", dict(base))[0] == 0.5  # (still ungated, labelled)


def test_sacrifice_of_sight_leaves_ball_lightning_whole_and_labels_landing_projectiles():
    """COV76-V8: Ball Lightning's projectile moves through enemies and never Hits, so 'Cannot collide' changes nothing."""
    from types import SimpleNamespace
    texts = ["Projectiles do one of the following at random:"]
    mods, notes = models.sacrifice_sight_model(texts, SimpleNamespace(name="Ball Lightning"), True)
    assert mods == [] and notes[0]["value"] == "x1.00" and "moves through" in notes[0]["basis"]
    mods, notes = models.sacrifice_sight_model(texts, SimpleNamespace(name="Gas Arrow"), True)
    assert mods == [] and notes[0]["value"] == "x1.00" and "R101-88" in notes[0]["basis"]  # (landing whole)
    mods, notes = models.sacrifice_sight_model(texts, SimpleNamespace(name="Lightning Arrow"), True)
    assert mods and "fired at the ground" not in notes[0]["basis"]


def test_frozen_spite_headline_is_a_scored_damage_source_after_the_bosss_cold_resistance():
    """AUDIT67 A67-45: the headline enters the score (frozen_spite_dps, added by Assumptions), after Cold resistance."""
    assert models.frozen_spite_dps(0.2, 5000.0, 0.3, 50.0) == pytest.approx(0.2 * 500 * 0.3 * 0.5)
    assert models.frozen_spite_dps(0.2, 5000.0, None, 0.0) == 0.0
    notes = models.frozen_spite_model(0.2, 5000.0, 0.3, "", 50.0)
    assert notes[0]["value"] == "15.0 DPS" and "added to the score" in notes[0]["basis"]


def test_vine_arrow_and_toxic_growth_make_one_object_a_projectile():
    """AUDIT67 A67-44: objects a press for the readers that count them (Vine Arrow's plants, the cloud skills)."""
    assert models.instances_per_press({"name": "Vine Arrow", "projectileCount": 3})[0] == 3.0
    assert models.instances_per_press({"name": "Toxic Growth", "projectileCount": 5})[0] == 5.0
    assert models.instances_per_press({"name": "Gas Grenade", "projectileCount": 1})[0] == 1.0
    row = {"name": "Toxic Growth", "duration": 4.0, "instanceLimit": 20, "projectileCount": 5}
    assert models.duration_press_rate(row, 3.0)[0] == pytest.approx(20 / (5 * 4))


def test_bitter_dead_rune_dot_goes_with_its_uptime():
    """COV76-V9: PoB keeps a non-stacking DoT whole at any cast rate; the Rune set goes x the rune's share."""
    mods, notes = models.bitter_rune_dot_mods(0.0)
    assert mods[0]["scale"] == pytest.approx(-100.0) and mods[0]["line"] == "1% more Damage over Time"
    assert "statSets" not in mods[0] and notes[0]["value"] == "x0.00"  # (POE2T16208: a set line misses DoT)
    mods, _ = models.bitter_rune_dot_mods(0.25)
    assert mods[0]["scale"] == pytest.approx(-75.0) and mods[0].get("skill") == "Bitter Dead"
    assert models.bitter_rune_dot_mods(1.0)[0] == []
    up, runes, _ = models.bitter_rune_up(3, 0.05, 0.04, 2)
    assert runes == pytest.approx(0.02) and up == pytest.approx(0.2)


def test_fluke_refunds_a_meta_triggered_skill_at_its_trigger_rate():
    """COV76-V23: a skill Fluke's meta triggers is read at PoB's trigger rate (its Speed), not skill_use_rate's 0."""
    from builder.search import assumptions

    class FakeBuild:
        def groups(self):
            return [{"index": 3, "gems": [{"name": "Fluke", "support": True}],
                     "skills": [{"name": "Cast on Critical"}, {"name": "Frostbolt"}]}]

        def call(self, name, **kw):
            assert name == "useRates"
            return {"rates": [{"name": "Cast on Critical", "manaCost": 0.0, "speed": 1.5},
                              {"name": "Frostbolt", "manaCost": 30.0, "speed": 2.0, "triggered": True}]}

    rows = assumptions.fluke_refunds(FakeBuild(), "Spark", 1.0)
    assert len(rows) == 1 and rows[0].per_second == pytest.approx(0.1 * 30.0 * 2.0)

    class Untriggered(FakeBuild):
        def call(self, name, **kw):
            return {"rates": [{"name": "Cast on Critical", "manaCost": 0.0},
                              {"name": "Frostbolt", "manaCost": 30.0, "speed": 2.0}]}

    assert sum(r.per_second for r in assumptions.fluke_refunds(Untriggered(), "Spark", 1.0)) == pytest.approx(0.0)


def test_own_dot_goes_with_its_uptime():
    """COV76 bt1: a DoT main used less often than it lasts (Essence Drain + Hourglass: every 10.03 s, 4.75 s) keeps
    min(1, Duration x rate) of PoB's whole TotalDot, through the bridge's DERIVED.owndot."""
    mods, notes = models.own_dot_uptime_mods("Essence Drain", 47360.0, 4.752, 1 / 10.032)
    up = 4.752 / 10.032
    assert mods[0]["fn"] == models.OWN_DOT_FN and mods[0]["fn"] in models.ADDED_FNS
    assert mods[0]["value"] == round(47360.0 * (up - 1) * 100)
    assert models.added_total(mods) == pytest.approx(47360.0 * (up - 1), abs=0.01)
    assert notes and notes[0]["entry"] == models.OWN_DOT_ENTRY and "x0.47" in notes[0]["value"]
    # always up: the source stays (what-ifs can still cut it), no note
    kept, none = models.own_dot_uptime_mods("Essence Drain", 47360.0, 4.752, 0.355)
    assert kept and kept[0]["value"] == 0 and none == []
    # no DoT, no duration, or forbidden: nothing
    assert models.own_dot_uptime_mods("Spark", 0.0, 4.0, 1.0) == ([], [])
    assert models.own_dot_uptime_mods("Essence Drain", 100.0, 0.0, 1.0) == ([], [])
    assert models.own_dot_uptime_mods("Essence Drain", 100.0, 4.0, 0.1, forbidden={models.OWN_DOT_ENTRY}) == ([], [])
    # a trap passes its via
    assert models.own_dot_uptime_mods("X", 100.0, 1.0, 0.5, via="trap")[0][0]["args"] == {"via": "trap"}


def test_bridge_owndot_matches_the_model():
    import re
    from pathlib import Path

    lua = Path(__file__).resolve().parents[1].joinpath("engine", "bridge.lua").read_text(encoding="utf-8")
    assert re.search(r"local ADDED_DPS = \{[^}]*owndot = true", lua)
    assert "function DERIVED.owndot(out, a)" in lua
    assert "dot * (math.min(1, duration * rate * k) - 1) * 100" in lua
    assert "k = (type(k) == \"number\" and k == k) and math.max(0, math.min(1, k)) or 1" in lua
    # (AUDIT78 A67-141) only the search's two use-cut lines, not PoB's whole DpsMultiplier
    assert "local k = out.LedgerUseShare" in lua and "out.DpsMultiplier" not in lua
    assert ('bridge.USE_CUT_SOURCES = { ["Assumption:ManaCap"] = true, ["Assumption:PressCap"] = true, '
            '["Assumption:WardCap"] = true }') in lua  # (R10 MODEL23, A67-242: the Ward cap's line too)
    assert "bridge.setUseShare(env)  --" in lua
    from builder.search import assumptions

    assert (assumptions.MANA_CAP_TAG, assumptions.PRESS_CAP_TAG, assumptions.WARD_CAP_TAG) == ("ManaCap", "PressCap",
                                                                                               "WardCap")
    src = Path(assumptions.__file__).read_text(encoding="utf-8")
    assert 'models.raw_mod("DPS", "MORE", 100 * (share - 1), main, tag=PRESS_CAP_TAG)' in src


def test_own_dot_reads_the_searchs_use_cuts_as_fewer_uses():
    """BUILDTEST5 bt29 (an OVERCOUNT): the cost cap and the Combo / walking share are "DPS" MORE lines (PoB's
    DpsMultiplier), which PoB never applies to a skill's one DoT instance; the own-DoT uptime reads them as uses."""
    # bt29: Essence Drain paying x0.000 of its Energy Shield cost: never used, its whole DoT goes
    mods, notes = models.own_dot_uptime_mods("Essence Drain", 5351.4, 3.8, 1.075, multiplier=0.0)
    assert models.added_total(mods) == pytest.approx(-5351.4, abs=0.01)
    assert notes and "x0.00" in notes[0]["value"] and "never used" in notes[0]["basis"]
    assert "can't pay its cost" in notes[0]["play"]
    # paying x0.30: a cast every 3.10 s against a 3.8 s drain, still always up: no cut
    kept, none = models.own_dot_uptime_mods("Essence Drain", 5351.4, 3.8, 1.075, multiplier=0.3)
    assert kept[0]["value"] == 0 and none == []
    # paying x0.10: up 3.8 x 1.075 x 0.1 = 40.85% of the fight
    cut, words = models.own_dot_uptime_mods("Essence Drain", 1000.0, 3.8, 1.075, multiplier=0.1)
    assert models.added_total(cut) == pytest.approx(1000.0 * (3.8 * 1.075 * 0.1 - 1), abs=0.01)
    assert "at x0.100" in words[0]["basis"]
    # over 1 (repeats, stages) is no longer uptime; nothing read (None, NaN) is 1: as before
    for k in (2.5, None, float("nan"), "x"):
        assert models.own_dot_uptime_mods("Essence Drain", 47360.0, 4.752, 1 / 10.032, multiplier=k) ==             models.own_dot_uptime_mods("Essence Drain", 47360.0, 4.752, 1 / 10.032)
    assert models.own_dot_use_share(-0.5) == 0.0 and models.own_dot_use_share(0.25) == 0.25


def test_own_dot_of_a_main_never_used_goes_whole():
    """BUILDTEST5 (the manager's 9 Dec 07:30 / 12:41 order; SEARCHD12's POE2T17144): a main PoB reads 0 uses a second
    under MECH148's conditions (bridge.setNoUseAilments' LedgerNoUse) loses its whole own DoT; a rate of 0 without the
    mark keeps the old reading (no cut)."""
    mods, notes = models.own_dot_uptime_mods("Profane Ritual", 1700.0, 4.0, 0.0, unused=True)
    assert models.added_total(mods) == pytest.approx(-1700.0, abs=0.01)
    assert notes and "x0.00" in notes[0]["value"] and "no use rate" in notes[0]["basis"]
    kept, none = models.own_dot_uptime_mods("Profane Ritual", 1700.0, 4.0, 0.0)
    assert kept[0]["value"] == 0 and none == []
    # the mark doesn't move a main that has a rate
    assert models.own_dot_uptime_mods("Essence Drain", 47360.0, 4.752, 0.355, unused=True)[0][0]["value"] == 0
    lua = Path(__file__).resolve().parents[1].joinpath("engine", "bridge.lua").read_text(encoding="utf-8")
    assert "return num(out.LedgerNoUse) > 0 and -math.floor(dot * 100 + 0.5) or 0" in lua
    assert "\toutput.LedgerNoUse = 1\n" in lua
