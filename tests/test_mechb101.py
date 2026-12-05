"""MECHB101: a side Cast on Critical / Elemental Ailment gem (its spell not the main skill) is fed by every skill you use at
the rate the build uses it, and a triggered main's hits feed none (RAMP11's note, models.SIDE_META_FEED)."""
from types import SimpleNamespace

import pytest

from builder.search import models
from builder.search.assumptions import Assumptions
from builder.search.models import Inputs, Skill


@pytest.fixture(autouse=True)
def _old_energy_reading(monkeypatch):
    """(MECHB107) these tests check other readings on stand-in stats: the meta-gem Energy factor k, the base threshold
    and the pre-mitigation damage held at the old reading (tests/test_mechb107_energy_k.py tests them)."""
    monkeypatch.setattr(models, "META_ENERGY_K", "1")
    monkeypatch.setattr(models, "META_ENERGY_BASE_THRESHOLD", False)
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", False)

STATS = {"EnemyAilmentThreshold": 1000.0, "_boss_power": (20.0, ""), "Speed": 2.0, "HitChance": 100.0,
         "CritChance": 0.0}


def _feeder(name="Frost Darts", uses=1.0, **row):
    return {"name": name, "uses": uses, "speed": 3.0, "why": "test", "final": 0.0,
            "row": {"HitChance": 100.0, "CritChance": 50.0, "ColdCritAverage": 500.0, **row}}


def _rate(mods, name):
    return next(m["value"] for m in mods if m.get("kind") == "SkillData" and m.get("key") == "triggerRate"
                and m.get("skill") == name)


def _side_build(main):
    meta = Skill("Cast on Critical", group=13, energy=True, level=20)
    sky = Skill("Skyfall", group=13, spell=True, triggered=True, cast_time=1.0)
    return [main, meta, sky]


def test_side_feed_sums_the_granted_uses_and_names_the_idle_ones():
    gain, crits, how = models.side_feed("crit", [_feeder(), _feeder("Ice Nova", 0.0)], STATS)
    # 1 use/s x 50% crit x Power 20 x (500 / 1000 of the Ailment Threshold)
    assert (gain, crits) == pytest.approx((5.0, 0.5))
    assert "Frost Darts 1.00 uses/s" in how and "not used by the build's time: Ice Nova: 0" in how


def test_a_side_meta_is_fed_by_the_other_skills_beside_a_main_that_never_crits():
    main = Skill("Cast on Critical", group=4, energy=True, level=20)  # (5b81ee7c0b: PoB's main is the bare meta)
    skills = _side_build(main)
    before, _, _ = models.energy_model(Inputs(), dict(STATS), skills, main)
    after, notes, groups = models.energy_model(Inputs(), dict(STATS), skills, main, side_feeders={13: [_feeder()]})
    assert _rate(before, "Skyfall") == 0.0
    assert _rate(after, "Skyfall") > 0 and 13 in groups
    note = next(n for n in notes if n["label"].startswith("Cast on Critical triggers per second (Skyfall)"))
    assert "the other skills you use feed it too (5.00 Energy a second" in note["basis"]
    assert "row, the old reading (the main skill's hits alone): 0.00 Energy a second, here 5.00" in note["basis"]


def test_a_triggered_main_feeds_a_side_meta_nothing_and_its_feeders_do_at_their_fed_uses(monkeypatch):
    stats = {**STATS, "ShockChancePerHit": 100.0}
    main = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.0)
    coc = Skill("Cast on Critical", group=2, energy=True, level=20)
    coea = Skill("Cast on Elemental Ailment", group=6, energy=True, level=20)
    bomb = Skill("Living Bomb", group=6, spell=True, triggered=True, cast_time=0.5)
    skills = [main, coc, coea, bomb]
    spark = _feeder("Spark", 0.0, ShockChancePerHit=50.0)  # (an at-will filler: energy_feed gives it the time left)
    fed = [dict(spark)]
    mods, notes, _ = models.energy_model(Inputs(), dict(stats), skills, main, feeders={2: fed})
    note = next(n for n in notes if n["label"].startswith("Cast on Elemental Ailment triggers per second"))
    assert "Comet is Triggered: its hits give no Energy" in note["basis"]
    # Spark used 3/s (the whole time left) x 50% Shock x Power 20 = 30 Energy a second; Comet's own 2/s x 100% Shock gone
    assert "the other skills you use feed it too (30.00 Energy a second" in note["basis"]
    assert "the uses its fed main's feeding gives them" in note["basis"]
    assert fed[0]["used"] == pytest.approx(3.0)
    assert _rate(mods, "Living Bomb") > 0
    monkeypatch.setattr(models, "SIDE_META_FEED", False)  # (the old reading: the triggered main's own hits alone)
    old, notes, _ = models.energy_model(Inputs(), dict(stats), skills, main, feeders={2: [dict(spark)]})
    assert "Comet shocks" in next(n for n in notes if n["label"].startswith("Cast on Elemental Ailment"))["basis"]


def test_the_switch_off_keeps_the_main_alone(monkeypatch):
    monkeypatch.setattr(models, "SIDE_META_FEED", False)
    main = Skill("Cast on Critical", group=4, energy=True, level=20)
    mods, _, _ = models.energy_model(Inputs(), dict(STATS), _side_build(main), main, side_feeders={13: [_feeder()]})
    assert _rate(mods, "Skyfall") == 0.0


def test_the_main_meta_is_unchanged_by_the_side_feed():
    main = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.0)
    coc = Skill("Cast on Critical", group=2, energy=True, level=20)
    feed = {2: [_feeder("Spark", 0.0)]}
    a, _, _ = models.energy_model(Inputs(), dict(STATS), [main, coc], main, feeders={2: [dict(f) for f in feed[2]]})
    b, _, _ = models.energy_model(Inputs(), dict(STATS), [main, coc], main, feeders={2: [dict(f) for f in feed[2]]},
                                  side_feeders={2: [_feeder()]})
    assert _rate(a, "Comet") == pytest.approx(_rate(b, "Comet")) and _rate(a, "Comet") > 0


class _Build:
    def __init__(self, press):
        self.objective = SimpleNamespace(press_scales=press)
        self.ctx = SimpleNamespace(gems={}, all_gems={})

    def call(self, what, **kw):
        if what == "activeSkills":
            return {"skills": []}
        if what == "groups":
            return {"groups": [{"index": i} for i in (8, 11, 4)]}
        if what == "useRates":
            return {"rates": [{"index": 8, "name": "Ice Nova", "speed": 2.0},
                              {"index": 11, "name": "Frost Darts", "speed": 3.0}]}
        raise KeyError(what)


def test_side_feeders_read_the_ledgers_granted_presses(monkeypatch):
    from builder.search import conditions
    monkeypatch.setattr(conditions, "daze_hitter", lambda gem, raw: True)
    monkeypatch.setattr(conditions, "use_ceiling", lambda row: models.number(row.get("speed")))
    a = Assumptions.__new__(Assumptions)
    a.build = _Build({"Frost Darts": 0.5})
    main = Skill("Cast on Critical", group=4, energy=True)
    found = [main, Skill("Ice Nova", group=8, spell=True), Skill("Frost Darts", group=11, spell=True),
             Skill("Cast on Critical", group=13, energy=True), Skill("Skyfall", group=13, spell=True, triggered=True)]
    out = a.side_feeders(found, main)
    assert set(out) == {13}
    uses = {f["name"]: f["uses"] for f in out[13]}
    assert uses == pytest.approx({"Ice Nova": 0.0, "Frost Darts": 1.5})


def test_a_bare_meta_main_reads_the_ledgers_grants_not_its_own_feeding():
    # (5b81ee7c0b: PoB's main is a Cast on Critical with no spell; its group's feeders are fed by energy_feed, but it
    # triggers nothing, so a side meta reads the ledger's granted presses)
    main = Skill("Cast on Critical", group=4, energy=True, level=20)
    own = {4: [_feeder("Frost Darts", 0.0)]}  # (energy_feed would give it 3 uses/s, the whole time)
    mods, notes, _ = models.energy_model(Inputs(), dict(STATS), _side_build(main), main, feeders=own,
                                         side_feeders={13: [_feeder("Frost Darts", 1.0)]})
    note = next(n for n in notes if n["label"].startswith("Cast on Critical triggers per second (Skyfall)"))
    assert "Frost Darts 1.00 uses/s" in note["basis"] and "the player-time ledger's granted presses" in note["basis"]
