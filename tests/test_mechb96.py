"""MECHB96: a side Grim Pillars' eruptions (RESEARCH84 R84-4 on a Full DPS copy), and a granted main's trigger rate
read under the mods its pass installs (Assumptions.regrant; MECHC86's POE2T0885 drift on 67daeb5342)."""
import pytest

from builder.search import assumptions, models


def test_a_side_pillars_copy_takes_the_mains_eruption_reading_on_its_own_group():
    copies = [{"group": 4, "scored": "Pillars", "made": 8, "field": 4.0, "erupt": 1.2, "at_boss": False, "where": ""}]
    mods, notes = models.side_grim_pillars_model(copies, 2.0, 1.0)
    want = 8 * models.pillar_eruption_share(4.0, 1.2, 1.0, 2.0)
    assert float(notes[0]["value"][1:]) == pytest.approx(want, abs=1e-3)
    assert len(mods) == 1 and mods[0]["group"] == 4 and mods[0]["skill"] == models.GRIM_PILLARS
    assert mods[0]["value"] == pytest.approx(100 * (want - 1), abs=0.01)
    basis = notes[0]["basis"]
    assert "R84-4" in basis and "one hit a cast when any reaches it" in basis and "all 8 spears" in basis


def test_each_side_copy_reads_its_own_numbers_and_an_explosion_copy_is_a_labelled_gap():
    copies = [
        {"group": 4, "scored": "Pillars", "made": 8, "field": 4.0, "erupt": 1.2, "at_boss": False, "where": ""},
        {"group": 5, "scored": "Pillars", "made": 10, "field": 5.0, "erupt": 1.5, "at_boss": False, "where": ""},
        {"group": 6, "scored": "Pillars", "made": 8, "field": 4.0, "erupt": 1.2, "at_boss": True,
         "where": "a support casts it at the target"},
        {"group": 7, "scored": "Explosion", "made": 8, "field": 4.0, "erupt": 1.2, "at_boss": False, "where": ""}]
    mods, notes = models.side_grim_pillars_model(copies, 3.0, 1.0)
    by_group = {m["group"]: m["value"] for m in mods}
    assert set(by_group) == {4, 5, 6}  # (the Explosion copy: no mod)
    assert by_group[5] == pytest.approx(100 * (10 * models.pillar_eruption_share(5.0, 1.5, 1.0, 3.0) - 1), abs=0.01)
    assert by_group[6] == pytest.approx(100 * (8 * models.pillar_eruption_share(4.0, 1.2, 1.0, 0.0) - 1), abs=0.01)
    gap = next(n for n in notes if "group 7" in n["label"])
    assert "not modelled" in gap["value"] and "GAP" in gap["basis"]
    # no distance read: the minion standoff stand-in, said
    _, far = models.side_grim_pillars_model(copies[:1], None, 1.0)
    assert "MINION_STANDOFF" in far[0]["basis"]
    # switched off by its ledger entry or the main's
    assert models.side_grim_pillars_model(copies, 3.0, 1.0, {models.GRIM_PILLARS_ENTRY}) == ([], [])
    assert models.side_grim_pillars_model(copies, 3.0, 1.0, {models.GRIM_PILLARS_SIDE_ENTRY}) == ([], [])


def test_same_mod_compares_numbers_within_a_tolerance():
    a = {"kind": "SkillData", "skill": "Lightning Bolt", "key": "triggerRate", "value": 2.4895, "group": 3}
    assert assumptions._same_mod(a, {**a, "value": 2.4895 * (1 + 1e-9)})
    assert not assumptions._same_mod(a, {**a, "value": 2.372})
    assert not assumptions._same_mod(a, {**a, "group": 4})
    assert not assumptions._same_mod(a, {k: v for k, v in a.items() if k != "group"})


class _Objective:
    fields = ["TotalDPS"]


class _Build:
    def __init__(self):
        self.objective = _Objective()
        self.installs = []

    def call(self, what, **kw):
        assert what == "setAssumptions"
        self.installs.append([dict(m) for m in kw["mods"]])
        return {}

    def _committed(self, _):
        pass


def _rate(value):
    return {"kind": "SkillData", "skill": "Lightning Bolt", "key": "triggerRate", "value": value, "group": 3}


def _regrant(reads):
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = _Build()
    old_note = {"label": "Lightning Bolt (the main skill) triggers a second*", "value": 2.372}
    other = {"kind": "Raw", "name": "Speed", "type": "INC", "value": -14.7}
    a.mods = [other, _rate(2.372)]
    a.active = [{"label": "something else"}, old_note]
    a.granted_pass = ("Lightning Bolt", ([_rate(2.372)], [old_note]))
    calls = iter(reads)
    a.granted_main = lambda name: ([_rate(v := next(calls))], [{**old_note, "value": v}])
    a.regrant()
    return a


def test_regrant_reads_the_granted_main_again_under_the_mods_just_installed():
    # (POE2T10964: 2.372 read under the charm-OFF pass's Speed; 2.4895 under the ON pass's own mods)
    a = _regrant([2.4895, 2.4895])
    assert a.mods[0]["name"] == "Speed" and a.mods[1]["value"] == 2.4895  # (in place; the others untouched)
    assert len(a.build.installs) == 1 and a.build.installs[0][1]["value"] == 2.4895
    assert a.active[1]["value"] == 2.4895 and a.active[0] == {"label": "something else"}
    assert a.granted_pass[1][0][0]["value"] == 2.4895


def test_regrant_leaves_a_settled_rate_alone_and_stops_after_its_rounds():
    a = _regrant([2.372])
    assert a.build.installs == [] and a.mods[1]["value"] == 2.372
    b = _regrant([2.40, 2.45, 2.47])  # (never settles: REGRANT_ROUNDS reinstalls at most)
    assert len(b.build.installs) == assumptions.Assumptions.REGRANT_ROUNDS
    assert b.mods[1]["value"] == 2.45


def test_regrant_keeps_the_pass_reading_when_its_mods_were_changed_after_the_model():
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = _Build()
    a.mods = [{**_rate(2.372), "copied": True}]
    a.active = []
    a.granted_pass = ("Lightning Bolt", ([_rate(2.372)], []))
    a.granted_main = lambda name: ([_rate(2.4895)], [])
    a.regrant()
    assert a.build.installs == [] and a.mods[0]["value"] == 2.372
    a.granted_pass = None
    a.regrant()  # (no granted main this pass: nothing)
    assert a.build.installs == []


def _minions(name, group, limit, revive_speed=1.0):
    return models.Skill(name, group=group, summon={"limit": limit, "persistent": True, "reviveSpeed": revive_speed})


def test_each_reviving_copy_dies_at_its_own_boss_rate_not_a_pooled_one():
    # (MECHB96, BEAST6's routing: the boss reaches a melee pack at its feet more than a ranged one)
    melee, ranged = _minions("Summon Skeletal Warriors", 3, 4), _minions("Summon Skeletal Snipers", 4, 4)
    main = models.Skill("Spark", group=1, spell=True)
    boss = {("Summon Skeletal Warriors", 3): (0.05, "melee"), ("Summon Skeletal Snipers", 4): (0.005, "ranged")}
    stats = {"Speed": 1.0, models.MINION_BOSS_KILLS_STAT: boss}
    copies = models.minion_alive_copies([melee, ranged, main], main, stats, [melee, ranged], 0.0)
    t = models.shared_wait(8, 4 * 0.05 + 4 * 0.005, models.RESUMMON_SECONDS)  # (MECHR60: both wait on one timer)
    assert t > models.RESUMMON_SECONDS
    assert copies[("Summon Skeletal Warriors", 3)][0] == pytest.approx(1 / (1 + 0.05 * t))
    assert copies[("Summon Skeletal Snipers", 4)][0] == pytest.approx(1 / (1 + 0.005 * t))
    mods, notes = models.minion_alive_model([melee, ranged, main], main, stats)
    by = {(m["skill"], m["group"]): (models.minion_alive_share(m) - 1.0) * 100.0 for m in mods}
    assert by[("Summon Skeletal Warriors", 3)] == pytest.approx(-100 * (1 - 1 / (1 + 0.05 * t)), abs=0.01)
    assert by[("Summon Skeletal Snipers", 4)] == pytest.approx(-100 * (1 - 1 / (1 + 0.005 * t)), abs=0.01)
    assert "by copy" in notes[0]["basis"] and "pooled" in notes[0]["basis"]
    # (alike copies: the pooled reading exactly)
    same = {("Summon Skeletal Warriors", 3): (0.02, "a"), ("Summon Skeletal Snipers", 4): (0.02, "a")}
    alike = models.minion_alive_copies([melee, ranged, main], main, {**stats, models.MINION_BOSS_KILLS_STAT: same},
                                       [melee, ranged], 0.0)
    rate = models.minion_deaths([melee, ranged, main], main, {**stats, models.MINION_BOSS_KILLS_STAT: same})[0]
    pooled = 1 - rate * models.shared_wait(8, 8 * 0.02, models.RESUMMON_SECONDS) / 8
    assert all(a == pytest.approx(pooled) for a, _, _ in alike.values())


def test_a_copys_own_revival_and_the_builds_own_kills_by_count():
    # (Sacrifice's slower revival on one copy: that copy is dead longer; the build's own kills spread by count)
    slow, fast = _minions("Summon Skeletal Warriors", 3, 6, 0.6), _minions("Summon Skeletal Snipers", 4, 2)
    slow.summon["undead"] = fast.summon["undead"] = True
    sacrifice = models.Skill("Sacrifice", group=5)
    detonate = models.Skill("Detonate Dead", group=1, spell=True, corpses=True)
    stats = {"Speed": 1.0}
    copies = models.minion_alive_copies([slow, fast, sacrifice, detonate], detonate, stats, [slow, fast], 0.0)
    rate = models.minion_deaths([slow, fast, sacrifice, detonate], detonate, stats)[0]
    pool_t = models.revive_seconds([slow, fast])[0]
    deaths, wait, _ = models.shared_field(8, 0.0, 1.0, pool_t, steady=1.0)  # (MECHR61: one corpse a use, an even pace)
    assert deaths == pytest.approx(rate)
    own = 8 * deaths / (8 - deaths * wait)  # (the kills on a living minion: the deaths over the living ones)
    held = wait / pool_t  # (MECHR60: how much longer the shared timer keeps them waiting)
    for key, n, t in ((("Summon Skeletal Warriors", 3), 6, models.RESUMMON_SECONDS / 0.6),
                      (("Summon Skeletal Snipers", 4), 2, models.RESUMMON_SECONDS)):
        lam = own / 8
        assert copies[key][0] == pytest.approx(1 / (1 + lam * t * held)) and copies[key][1] == n
    assert copies[("Summon Skeletal Warriors", 3)][0] < copies[("Summon Skeletal Snipers", 4)][0]
