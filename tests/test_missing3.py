"""(MISSING3) What could still read too high on patch 1.0.1, and small mechanics nothing read (builder/search/missing3.py). Each
number read from the game's files is checked on both exports, 27491293 (1.0.0) and 27643583 (1.0.1). No PoB."""
from types import SimpleNamespace

import pytest

from builder import ROOT, rules10
from builder.search import bosses, live_stats, missing3 as m3, models, r10_gemr1, r10_patch101 as p101

OLD, NEW = "27491293", "27643583"


@pytest.fixture(autouse=True)
def on_1_0(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)


@pytest.fixture
def export(monkeypatch):
    """Reads one export's own tables (skips where this copy lacks it)."""
    def use(game):
        folder = next((q for q in sorted((ROOT / "data").glob(f"*{game}"))
                       if (q / "tables" / "GrantedEffectStatSets.json").is_file()), None)
        if folder is None:
            pytest.skip(f"no export of game {game} here")
        monkeypatch.setattr(live_stats, "_folder", lambda: str(folder))
    return use


def gem(name):
    return {"name": name, "enabled": True}


def group(*names, index=1):
    return {"index": index, "enabled": True, "gems": [gem(n) for n in names], "skills": [{"name": names[0]}]}


# --- how far a Fragment is thrown -------------------------------------------------------------------------------------
@pytest.mark.parametrize("game, dismember, ice_tipped, shred", [(OLD, 3.5, 3.5, 4.0), (NEW, 2.5, 2.5, 1.2)])
def test_each_export_gives_its_own_throw(export, game, dismember, ice_tipped, shred):
    export(game)
    assert r10_gemr1.dismember_land_max() == dismember
    assert m3.throw("Ice-Tipped Arrows") == (0.1, ice_tipped) and m3.throw("Shred") == (0.1, shred)
    assert m3.throw("Escape Shot") == m3.throw("Fragments of the Past") == m3.throw("Frozen Spite") == (0.1, 3.5)
    # a chunk of an add killed beside the boss (2 m of reach): a shorter throw keeps more of them on it ...
    assert r10_gemr1.dismember_reach(0.5, 1.5) == pytest.approx((4 - 0.01) / (dismember ** 2 - 0.01))
    # ... and none comes from an add farther away than the throw and the reach together
    assert r10_gemr1.dismember_land_hits(dismember + 2.01, 2.0) == 0.0
    assert r10_gemr1.dismember_land_hits(dismember + 1.5, 2.0) > 0.0


def test_an_add_killed_farther_off_throws_fewer_chunks_at_the_boss_on_1_0_1(export):
    def share():
        return r10_gemr1.dismember_kill_share("x", 2.0, near=lambda name, m: (0.0, 1.0 if m >= 4.0 else 0.0, "4 m off"))[0]
    export(OLD)
    before = share()
    export(NEW)
    assert 0 < share() < before


def test_a_salvo_maker_throws_its_own_distance():
    salvo = {"gain": 0.5, "most": 12.0, "per_seal": 1.0, "extra": 0.0, "t0": 1.0, "radius": 1.2, "radius2": 3.0}
    maker = {"name": models.ICE_TIPPED, "index": 2, "uses": 1.0, "each": 5.0, "fuse": 2.5}

    def there(**kw):
        return models.salvo_repeats({**salvo, "makers": [{**maker, **kw}]}, 0.5)["fragments"]
    usual = there()
    assert there(land=models.FRAGMENT_LAND) == usual
    assert there(land=(0.1, 2.5)) == pytest.approx(usual * 3.4 / 2.4)  # (1.0.1's Ice-Tipped Arrows: closer together)
    assert there(land=(0.1, 9.0)) == pytest.approx(usual * 3.4 / 8.9)  # (with Scattered Fragments)
    volcano = {"name": models.FRAGMENTS_OF_THE_PAST, "index": 3, "uses": 0.1, "each": 34.0, "fuse": 2.5,
               "volcano": (2.0, 8.0, 0.1, 5.0)}
    a, b = (models.salvo_repeats({**salvo, "makers": [{**volcano, "land": land}]}, 0.5)["fragments"]
            for land in (None, (0.1, 9.0)))
    assert b == pytest.approx(a * 3.4 / 8.9)


def test_scattered_fragments_reaches_shred_frozen_spite_and_the_salvos_makers(export, monkeypatch):
    export(NEW)
    monkeypatch.setattr(bosses, "hit_radius", lambda stats: (0.5, "r"))
    build = SimpleNamespace(ctx=None, groups=lambda: [group("Pounce", "Frozen Spite", p101.SCATTERED)])
    bare, wide = group("Shred"), group("Shred", p101.SCATTERED)
    assert m3.shred_spread(build, bare, {"areaRadius": 18}) == (1.0, "")
    scale, how = m3.shred_spread(build, wide, {"areaRadius": 18})
    # its own 1.2 m throw always reaches (1.8 + 0.5 m); out to 9 m one of three does 1 - (1 - 2.2 / 8.9)^3 of the time
    assert scale == pytest.approx(1 - (1 - 2.2 / 8.9) ** 3) and p101.SCATTERED in how
    spite, how = m3.spite_spread(build)
    assert spite == pytest.approx((1 - (1 - 1.9 / 8.9) ** 3) / (1 - (1 - 1.9 / 3.4) ** 3)) and p101.SCATTERED in how
    build.groups = lambda: [group("Pounce", "Frozen Spite"), group("Comet", p101.SCATTERED)]
    assert m3.spite_spread(build) == (1.0, "")
    assert m3.maker_throw("Escape Shot", group("Escape Shot", p101.SCATTERED)) == (0.1, 9.0)
    assert m3.maker_throw("Escape Shot", group("Escape Shot")) == (0.1, 3.5)


# --- Siege of Sands / Time: 1.0.1's channel limit ----------------------------------------------------------------------
@pytest.mark.parametrize("name", ["Siege of Sands", "Siege of Time"])
def test_the_siege_channel_ends_after_3_5_seconds_on_1_0_1(export, name):
    start = r10_gemr1.SIEGE_DEFAULTS[name][1] / 100
    export(OLD)
    assert r10_gemr1.siege_top(name, 9, 1.5, start) == (9, 0.0)  # (1.0.0: no limit)
    export(NEW)
    assert r10_gemr1.siege_top(name, 9, 0.5, start) == (9, 3.5)  # (2.83 s of Stages + 0.4 s of start: all of them)
    assert r10_gemr1.siege_top(name, 9, 0.85, start) == (8, 3.5)  # (a slow sword: 3.52 s for the ninth)
    assert r10_gemr1.siege_top(name, 9, 5.0, start) == (0, 3.5)
    assert r10_gemr1.siege_top("Whirling Slash", 9, 0.85, 0.8) == (9, 0.0)


# --- Queen's Procession: the main skill's Extractions while you sprint --------------------------------------------------
def test_the_main_skill_extracts_nothing_while_you_sprint(monkeypatch):
    from test_mechr67_patch101 import swarm_build
    from builder.search import assumptions, conditions

    monkeypatch.setattr(models, "press_choices", lambda build: None)
    for name, to in (("minion_impale_sources", lambda build: []), ("crystal_impale_sources", lambda *a, **k: []),
                     ("pob_disabled", lambda build: set()), ("impale_poisoned_share", lambda build: (0.0, ""))):
        monkeypatch.setattr(assumptions, name, to)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda rate, choices, *a, **k: (2.0, "nonstop"))
    main = models.Skill("Whirling Slash", 1)
    # 5 swarm hits a second x 2 Impales of 90 each; the main's 2 hits a second Extract them, but only for the 60% of the fight
    # you don't sprint: 1.2 a second (180 before, at the full 2)
    for bout, worth in (((5.0, False, True, 0.4), 108.0), ((5.0, False, True, 0.0), 180.0), ((5.0, False, True), 180.0)):
        build = swarm_build(bout=bout)
        assert assumptions.impale(build, main, [])[1] == 0
        assert build.queens_procession_impales == pytest.approx(worth)
    assert assumptions.impale(swarm_build(bout=(5.0, True, True, 0.4)), main, [])[1] == pytest.approx(108.0)


def test_lost_extractions_weigh_against_the_sprint():
    row = {"name": models.QUEENS_PROCESSION, "TotalDPS": 1000.0, "speed": 2.0, "cooldown": 0.33}  # (500 a hit: beats the main)
    stats = {"StunThreshold": 1e5}
    good = models.queens_procession_model(90, stats, 100.0, pob_row=row)[0]
    assert good["bout"][1] and 0 < good["sprint"] < 1
    bad = models.queens_procession_model(90, stats, 100.0, pob_row=row, impales=-1e6)[0]
    assert not bad["bout"][1] and bad["added"] == 0 and bad["value"] == 0 and "outweigh" in bad["basis"]


# --- MECHR67's leftovers ------------------------------------------------------------------------------------------------
def test_each_hit_of_a_sand_disk_can_trigger_not_each_use():
    """(A67-591) 0.5 uses a second, 12 hits a use, 50% crits, a 0.25 s Cooldown: 2 a second, where one a use gave 0.5."""
    blast = models.Skill("Sandblast", group=1, attack=True, melee=True)
    stats = {"Speed": 0.5, "HitChance": 100, "CritChance": 50, models.SPREAD_HITS: 12.0}
    expression = models.Skill("Elemental Expression", group=3, spell=True, triggered=True, cooldown=0.25)
    assert models.expression_rate(blast, stats, expression)[0] == pytest.approx(2.0)
    # while a disk is up only: 0.1 uses a second, 1.8 s each = 18% of the fight, at 6.67 hits a second in it
    rare = {**stats, "Speed": 0.1, models.SPREAD_LIFE: 1.8}
    assert models.expression_rate(blast, rare, expression)[0] == pytest.approx(0.18 * (12 / 1.8) / (2 + 1))
    bell = models.Skill("Hollow Resonance", group=4, attack=True, triggered=True)
    texts = ["Grants Skill: Hollow Resonance"]
    mods, notes, groups = models.hollow_resonance_model(texts, stats, [blast, bell], blast, 0.5)
    assert groups == {4} and mods[0]["value"] > 1.4 and "x 12.0 hits" in notes[0]["basis"]
    bolt = models.Skill("Lightning Bolt", group=5, spell=True, triggered=True)
    choir = ["Trigger Lightning Bolt Skill on Critical Hit"]
    assert models.item_trigger_model(choir, stats, [blast, bolt], blast)[0][0]["value"] > 1.4
    # one hit a use, as every other skill: unchanged
    plain = {k: v for k, v in stats.items() if k != models.SPREAD_HITS}
    assert models.main_trigger_rate(plain, 0.25, 0.25) == pytest.approx(models.cooldown_trigger_rate(0.5, 0.5, 0.25))
    assert models.main_trigger_rate({"Speed": 0.0}, 1.0, 0.25) == 0.0


def test_a_starved_archer_fires_a_free_shot_for_each_mirage():
    """(A67-584) one paid shot every 24 s: Bow Shot (0.8 s, no Mana) as each Mirage comes ready."""
    main = models.Skill("Lightning Arrow", group=1, attack=True)
    eye, rain = models.Skill("Mirage Deadeye", group=3), models.Skill("Rain of Arrows", group=3, attack=True)

    def deadeye(rate, **kw):
        return models.mirage_model([main, eye, rain], main, {"Mirage Deadeye": (20, 0)}, shots=(rate, 1.25, "test"),
                                   free_shot="Bow Shot", **kw)
    mods, notes, groups = deadeye(1 / 24, free_time=0.8)
    period = 10 + 0.4 + 0.8
    assert groups == {3} and notes[0]["value"] == round(5 / period, 2) and "fire Bow Shot" in notes[0]["play"]
    time_, cut = mods
    assert time_["skill"] == "Lightning Arrow" and time_[models.PLAYER_TIME_KEY] == "Bow Shot for Mirage Deadeye"
    assert time_["scale"] == pytest.approx(-100 * 0.8 / period, abs=1e-3)
    assert cut["scale"] == pytest.approx(100 * (5 / period - 1), abs=1e-3)
    # under a button cap (no free_time), or with shots enough of its own: as before
    assert deadeye(1 / 24)[1][0]["value"] == round(5 / 24, 2) and len(deadeye(1 / 24)[0]) == 1
    assert len(deadeye(1.25, free_time=0.8)[0]) == 1


def test_a_stance_entry_goes_to_a_side_cyclone_that_gains_more(monkeypatch):
    """(A67-584) 40% Critical Damage Bonus is worth at most 40% of one use's damage to the main skill."""
    from builder.preview import buried
    from builder.search import assumptions, mechr1, r10_models10

    lines = ["Skills used while Readied have 40% increased Critical Damage Bonus"]
    assert m3.readied_worth(lines, False, 1000.0, 2.0) == pytest.approx(200.0)
    echo = ["Sword Skills used from Ready Stance have 20% chance to be Echoed"]
    assert m3.readied_worth(echo, True, 1000.0, 1.0) == pytest.approx(100.0) and m3.readied_worth(echo, False, 1000.0, 1.0) == 0.0
    name = "Gladiator's Prowess"
    row = {"name": name, "speed": 1.0}
    monkeypatch.setattr(buried, "_uses", lambda build, main, stats, n: (0.5, "asked", row) if n == name else (0.0, "", {}))
    monkeypatch.setattr(mechr1, "cleaving_supported", lambda build, enters: set())
    monkeypatch.setattr(r10_models10, "build_lines", lambda b: lines)
    build = SimpleNamespace(objective=SimpleNamespace(press_scales={name: 0.02}), ctx=None,
                            call=lambda method, **kw: {"CombinedDPS": 1000.0})
    main, stats = models.Skill("Boneshatter", group=1, attack=True), {"Speed": 2.0}
    build.side_stance_worth = (0.02, 5000.0, "Cyclone")
    enter, why = assumptions.stance_for_main(build, main, stats)
    assert enter == {} and "Cyclone" in why and "at most +200" in why
    build.side_stance_worth = (0.02, 150.0, "Cyclone")  # (less than the main's most: the main keeps it)
    assert assumptions.stance_for_main(build, main, stats)[0][name][0] == pytest.approx(0.02)


def test_the_electrified_beam_is_a_row_not_damage(monkeypatch):
    row = {"LedgerImpaleChance": 100, "LedgerImpaleChanceCrit": 100, "LedgerImpaleEffect": 1.0, "LedgerImpaleCount": 1,
           "LedgerImpaleExtract": 0.0, "AverageHit": 1000.0, "TotalDPS": 2000.0, "CritChance": 0, "speed": 2.0,
           "PhysicalHitAverage": 600.0, "PhysicalCritAverage": 600.0, "PhysicalStoredHitAvg": 800.0,
           "PhysicalStoredCritAvg": 800.0, "LedgerImpaleElectrified": 1, "LedgerImpaleLightningMult": 0.5}
    taker = {"LedgerImpaleExtract": 1.0, "AverageHit": 10.0, "TotalDPS": 20.0, "speed": 2.0, "HitChance": 100}
    monkeypatch.setattr(live_stats, "since_1_0_1", lambda: False)
    before, how = models.impale_others(row, [("Whirling Slash", 2.0, taker)])
    assert before == pytest.approx(2 * 0.3 * 800 * 0.5 * 1.4) and "beam" not in how
    monkeypatch.setattr(live_stats, "since_1_0_1", lambda: True)
    after, how = models.impale_others(row, [("Whirling Slash", 2.0, taker)])
    assert after == before and "UNVERIFIED whether it can hit the same boss" in how
    assert f"{2 * 0.3 * 800 * 0.5 * 1.8:,.0f} DPS" in how
