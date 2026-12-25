"""GEMR19 (17 Dec): the Bloodforged suffixes' granted triggered skills (r10_gemr1.bloodforged_triggers), pure."""
from types import SimpleNamespace

import pytest


def _build(skills, rows, monkey=None):
    groups = [{"index": 7, "enabled": True, "fullDPS": True, "skills": skills, "gems": []}]

    def call(what, indices=(), actives=None, **kw):
        if what == "useRates":
            return {"rates": [rows[actives[0] - 1]]}
        if what == "minionTypes":  # (MISSING2 U13: one stone's own damage)
            assert kw == {"index": 7, "active": 5}
            return {"types": [{"id": "SkitteringStone", "TotalDPS": 10.0}]}
        raise AssertionError(what)
    return SimpleNamespace(groups=lambda: groups, call=call, main_group=lambda: {"index": 1},
                           ctx=SimpleNamespace(gems={"Rolling Slam": {"skillTypes": ["Attack", "Slam"]}},
                                               request=SimpleNamespace(boss=None)))


def test_bf_trigger_rate_and_moonbeam_asks(monkeypatch):
    from builder import rules10
    from builder.search import r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert g.bf_trigger_rate("x", 0.2, 0.0) == 0.0  # (no event: 0, never a flat rate)
    assert g.bf_trigger_rate("x", 0.2, 1.0) == pytest.approx(1 / (5 + 0.5))  # (cooldown, then half a gap)
    assert g.bf_trigger_rate("x", 1.0, 2.0, fuse=15.0) == pytest.approx(1 / (15 + 0.25))  # (a Pustule's fuse)
    line = "Spend a Power Charge if able when you Hit an enemy to Trigger Moonbeams"
    st = {"Speed": 3.0, "HitChance": 100.0}
    # (RESEARCH120 B32 / A67-398) headline: a Power Charge asked on every landing Hit; row: only when it fires
    assert g.BF_MOONBEAM_EVERY_HIT is True
    assert g.bf_moonbeam_asks([line], st) == pytest.approx(3.0)
    assert g.bf_moonbeam_asks([line], st, every_hit=False) == pytest.approx(0.5)  # (one a 2 s cooldown)
    assert g.bf_moonbeam_asks([line.replace("an enemy", "a Target")], {"Speed": 0.3, "HitChance": 50.0}) == \
        pytest.approx(0.15)
    # beams: the first spend after each 2 s cooldown (headline) / each spend, at most one a cooldown (row)
    assert g.bf_moonbeams(3.0, 3.0) == pytest.approx(1 / (2 + 0.5 / 3.0))
    assert g.bf_moonbeams(3.0, 3.0, every_hit=False) == pytest.approx(0.5)
    assert g.bf_moonbeams(0.0, 3.0) == 0.0 and g.bf_moonbeams(0.2, 3.0, every_hit=False) == pytest.approx(0.2)
    assert g.bf_moonbeam_asks(["Trigger Flesh Chunks on kill"], st) == 0.0
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert g.bf_moonbeam_asks([line], st) == 0.0


def test_bloodforged_triggers(monkeypatch):
    from builder import rules10
    from builder.search import bosses, conditions, models, r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    skills = [{"name": "Toxic Pustules", "id": g.BF_PUSTULE_ID}, {"name": "Moonbeam", "id": g.BF_MOONBEAM_ID},
              {"name": "Impaling Blade", "id": g.BF_IMPALING_ID}, {"name": "Flesh Chunks", "id": g.BF_CHUNKS_ID},
              {"name": "Skittering Stone", "id": g.BF_SKITTER_ID}]
    rows = [{"speed": 1.0, "AverageHit": 100.0, "detonationTime": 15.0},
            {"cooldown": 2.0, "MainHand.AverageHit": 400.0, "hitChanceUse": 50},  # (POE2T31332: no speed outside Full DPS)
            {"speed": 0.2, "AverageHit": 300.0},
            {"speed": 10.0, "AverageHit": 50.0, "areaRadius": 15},
            {}]
    build = _build(skills, rows)
    monkeypatch.setattr(models, "heavy_stun_rate", lambda st: (0.1, "bar"))
    monkeypatch.setattr(models, "dazed_stats", lambda b: {})
    monkeypatch.setattr(conditions, "charges_reaching", lambda b, kind, name: (0.3, "flow") if
                        (kind, name) == ("Power", g.BF_MOONBEAM_CONSUMER) else (0.0, ""))
    monkeypatch.setattr(bosses, "kills_per_second", lambda boss: (0.05, "adds"))
    monkeypatch.setattr(bosses, "hit_radius", lambda st: (1.0, "r"))
    stats = {"Speed": 2.0, "HitChance": 100.0, "PoisonChancePerHit": 50.0, "PoisonDPS": 0.0}
    main = SimpleNamespace(name="Rolling Slam", attack=True)
    dps, notes, owned = g.bloodforged_triggers(build, main, stats)
    assert owned == [(7, 1), (7, 2), (7, 3), (7, 4), (7, 5)]
    pustule = 1 / (15 + 0.5 / 1.0) * 100  # (1 Poison/s: 2 hits x 50%)
    beam = 1 / (2 + 0.5 / 0.3) * 400 * 0.5  # (0.3 spent/s; a beam on the first spend after each cooldown)
    blade = 1 / (5 + 0.5 / 0.1) * 300
    chunk = 0.05 * g.chunk_reach(1.0, 1.5) * 50
    assert dps == pytest.approx(pustule + beam + blade + chunk + 12 * 10.0)  # (MISSING2 U13: 12 stones at 10 each)
    assert build.bf_rates == {g.BF_IMPALING_ID: pytest.approx(1 / 10)}  # (published for impale())
    stones = next(n for n in notes if n["label"].startswith("Skittering Stone"))
    assert stones["value"] == "+120.0 DPS" and "12.0 stones" in stones["label"]  # (2 Slams/s x 20 s, at most 12)
    # no Heavy Stun, no Power Charge, no adds, no Poison: every one 0 (no flat rate)
    monkeypatch.setattr(models, "heavy_stun_rate", lambda st: (0.0, "none"))
    monkeypatch.setattr(conditions, "charges_reaching", lambda b, kind, name: (0.0, "none"))
    monkeypatch.setattr(bosses, "kills_per_second", lambda boss: (0.0, "none"))
    dps, notes, owned = g.bloodforged_triggers(build, main, {**stats, "PoisonChancePerHit": 0.0, "Speed": 0.0})
    assert dps == 0.0 and len(owned) == 5 and build.bf_rates == {g.BF_IMPALING_ID: 0.0}
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert g.bloodforged_triggers(build, main, stats) == (0.0, [], [])
    assert build.bf_rates == {}


def test_bf_groups_and_no_copy():
    from builder.search import r10_gemr1 as g
    build = _build([{"name": "Moonbeam", "id": "TriggeredLunarBombardmentPlayer"}], [{}])
    assert g.bf_spots(build) == [] and g.bf_groups(build, g.BF_PUSTULE_ID) == set()
    build = _build([{"name": "Toxic Pustules", "id": g.BF_PUSTULE_ID}], [{}])
    assert g.bf_groups(build, g.BF_PUSTULE_ID) == {7}


def test_blood_ground_strongest_only():
    """(RESEARCH120 B33) Blood Ground from several makers: only the strongest applies, never the sum."""
    from builder.search import r10_gemr1 as g
    assert g.blood_ground_dps([]) == 0.0
    assert g.blood_ground_dps([(100.0, 1.0), (60.0, 1.0)]) == pytest.approx(100.0)  # (full uptimes: the max)
    assert g.blood_ground_dps([(60.0, 0.5), (100.0, 0.5)]) == pytest.approx(100 * 0.5 + 60 * 0.5 * 0.5)
    # Blood Pool beside the Vaal Blood Fields: only what it adds beyond them
    added, notes = g.blood_pool_model(100.0, 4.0, 0.25, "disks", 0.0, [(60.0, 1.0, "Vaal Standard's Blood Fields")])
    assert added == pytest.approx(100.0 - 60.0) and "only the strongest Blood Ground applies" in notes[0]["basis"]
    added, _ = g.blood_pool_model(50.0, 4.0, 0.25, "disks", 0.0, [(60.0, 1.0, "Vaal")])
    assert added == pytest.approx(0.0)  # (a weaker pool under an always-up stronger field adds nothing)
    added, _ = g.blood_pool_model(100.0, 4.0, 0.125, "disks", 10.0)  # (alone: as before, less PoB's always-up count)
    assert added == pytest.approx(100 * 0.5 - 10.0)


def test_trigger_rate_never_above_the_events():
    """(AUDIT101 A67-399) Sparse events: each fires at most one trigger, for every caller of impaling_blade_rate."""
    from builder.search import r10_gemr1 as g
    from builder.search.inner import Search
    assert g.impaling_blade_rate(0.2, 0.02) == pytest.approx(0.02)  # (Impaling Blade: 0.02 Heavy Stuns/s, was 0.033)
    assert g.impaling_blade_rate(0.25, 0.01) == pytest.approx(0.01)  # (Sevira's Devotion: 4 s cooldown, sparse hits)
    assert g.impaling_blade_rate(0.2, 2.0) == pytest.approx(1 / (5 + 0.25))  # (dense hits: unchanged)
    assert g.bf_trigger_rate("x", 0.2, 0.02) == pytest.approx(0.02)  # (Bloodforged Impaling Blade)
    assert g.bf_trigger_rate("x", 1.0, 0.03, fuse=15.0) == pytest.approx(0.03)  # (Toxic Pustules: was x1.54)
    assert g.bf_moonbeams(0.05, 3.0) == pytest.approx(0.05)  # (Moonbeams: 0.05 charges/s, was 0.083)
    assert {"vaal_blood_ground", "bf_rates"} <= set(Search.BUILD_FIELDS)
