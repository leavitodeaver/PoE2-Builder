"""RAMP5 (RAMP4's (5) 2, an OVERCOUNT on short fights): the other steady 'used in the last N s' readers read family 10's
real-fight timeline (fight_ramp.recent_fight / cooldown_recent_count): Escalation's 'different Warcries used Recently'
(Assumptions.warcries_recently), Deafening Cries' 'each time you've Warcried Recently' (warcries_used_recently) and the
'Different Non-Instant Spells / Attacks used per 8 s' counts (models.different_skills_counts, different_spells_cast_speed).
A skill the timeline doesn't know keeps its steady reading; the steady row's hold reads none. Pure: no PoB."""
import pytest

from builder.search import assumptions, fight_ramp, models, passive_models
from builder.search.models import Skill


def test_periodic_count_mean_counts_each_use_from_when_it_lands():
    # one use at 1.0 s in a 6 s fight, an 8 s cooldown: in the last 4 s for 4 of the 6 s (steady 4 / 8 = 0.5)
    assert fight_ramp.periodic_count_mean(1 / 8, 4.0, 6.0, 1.0) == pytest.approx(4 / 6)
    # a 2 s cooldown, first at 0.5 s, a 5 s fight: uses 0.5, 2.5, 4.5 count 4 + 2.5 + 0.5 s (steady 4 x 0.5 = 2)
    assert fight_ramp.periodic_count_mean(0.5, 4.0, 5.0, 0.5) == pytest.approx(7 / 5)
    # a long fight: the steady count
    assert fight_ramp.periodic_count_mean(0.5, 4.0, 3600.0, 0.5) == pytest.approx(2.0, abs=0.003)
    assert fight_ramp.periodic_count_mean(0.5, 4.0, 5.0, 6.0) == 0.0  # (first use after the kill)


def test_cooldown_recent_count_only_for_a_skill_the_timeline_knows():
    fight = {"seconds": 6.0, "first": {"Infernal Cry": (1.0, 8.0)}}
    count, share, how = fight_ramp.cooldown_recent_count(fight, "Infernal Cry", 8.0, 4.0)
    assert count == pytest.approx(4 / 6) and share == pytest.approx(4 / 6) and "1.00 s" in how
    assert fight_ramp.cooldown_recent_count(fight, "Seismic Cry", 8.0, 4.0) is None  # (unknown: steady stands)
    assert fight_ramp.cooldown_recent_count(None, "Infernal Cry", 8.0, 4.0) is None


class _Build:
    def __init__(self, fight, rows, hold=False):
        self.press_fight_ctx = fight
        self.press_fight_hold = hold
        self.rows = rows
        self.ctx = None
        self.recent_fight_moved = False

    def groups(self):
        return [{"index": r["index"], "gems": [{"name": r["name"], "support": False}]} for r in self.rows]

    def call(self, name, **kw):
        assert name == "useRates"
        return {"rates": [r for r in self.rows if r["index"] in kw["indices"]]}


def test_recent_fight_is_none_under_the_steady_rows_hold():
    fight = {"seconds": 6.0, "first": {}}
    assert fight_ramp.recent_fight(_Build(fight, [])) is fight
    assert fight_ramp.recent_fight(_Build(fight, [], hold=True)) is None
    assert fight_ramp.recent_fight(_Build({"seconds": 0.0}, [])) is None
    assert fight_ramp.recent_fight(None) is None


@pytest.fixture
def warcry_gems(monkeypatch):
    monkeypatch.setattr(assumptions, "gem_of", lambda ctx, name, skill_id=None: {"skillTypes": ["Warcry"]})
    monkeypatch.setattr(models, "press_choices", lambda build: {})


ROWS = [{"index": 2, "name": "Infernal Cry", "cooldown": 8.0}, {"index": 3, "name": "Seismic Cry", "cooldown": 8.0}]


def test_escalation_reads_each_warcry_from_its_first_use(warcry_gems):
    a = object.__new__(assumptions.Assumptions)
    a.build = _Build(None, ROWS)
    steady, _ = a.warcries_recently()
    assert steady == pytest.approx(1.0)  # (each 4 s of every 8: 0.5 + 0.5)
    fight = {"seconds": 6.0, "first": {"Infernal Cry": (1.0, 8.0)}}  # (Seismic Cry not on the timeline: steady)
    a.build = _Build(fight, ROWS)
    real, how = a.warcries_recently()
    assert real == pytest.approx(4 / 6 + 0.5) and a.build.recent_fight_moved and "sustained row" in how
    a.build = _Build(fight, ROWS, hold=True)  # (the steady row: no context read)
    assert a.warcries_recently()[0] == pytest.approx(1.0) and not a.build.recent_fight_moved


def test_deafening_cries_counts_the_uses_in_the_last_4_s_from_the_first(warcry_gems):
    rows = [{"index": 2, "name": "Infernal Cry", "cooldown": 2.0}]
    steady, *_ = assumptions.warcries_used_recently(_Build(None, rows))
    assert steady == pytest.approx(2.0)  # (4 s x 0.5 a second)
    build = _Build({"seconds": 5.0, "first": {"Infernal Cry": (0.5, 2.0)}}, rows)
    real, how, both = assumptions.warcries_used_recently(build)
    assert real == pytest.approx(7 / 5) and both == pytest.approx(real) and build.recent_fight_moved
    assert "sustained row" in how


def test_different_skills_per_8_s_count_from_the_first_use():
    main = Skill("Fireball", group=1, spell=True, cast_time=0.75)
    wall = Skill("Frost Wall", group=2, spell=True, cast_time=0.5, cooldown=3.0)
    nova = Skill("Nova", group=3, spell=True, cast_time=0.6, cooldown=6.0)
    skills = [main, wall, nova]
    values = {m.get("name"): m["value"] for m in models.different_skills_counts(skills, main, set())[0]}
    assert values["DifferentNonInstantSpells8s"] == 3 * models.UNIT  # (steady: 3)
    fight = {"seconds": 4.0, "first": {"Frost Wall": (1.0, 3.0)}}  # (Nova unknown: 1; the main: 1)
    mods, notes = models.different_skills_counts(skills, main, set(), fight)
    values = {m.get("name"): m["value"] for m in mods}
    assert values["DifferentNonInstantSpells8s"] == round((2 + 3 / 4) * models.UNIT)
    assert values["Multiplier:NonInstantSpellCastRecently"] == 2  # (PoB floors it: the steady count, a GAP)
    assert "sustained row" in notes[0]["basis"] and "GAP" in notes[-1]["basis"]
    # Emboldening Casts reads the count x UNIT back to a whole percent per skill
    line = passive_models.different_skills_model(
        models.Inputs(flags={"EmboldeningCasts"}),
        ["12% increased Attack Damage for each different Non-Instant Spell you've used in the past 8 seconds"])[0][0]
    assert line["scale"] * values["DifferentNonInstantSpells8s"] == pytest.approx(12 * 2.75)


def test_casting_cascade_counts_from_the_first_use():
    main = Skill("Fireball", group=1, spell=True, cast_time=0.75)
    wall = Skill("Frost Wall", group=2, spell=True, cast_time=0.5, cooldown=3.0)
    texts = ["6% increased Cast Speed for each different Spell you've Cast in the last eight seconds"]
    mods, _ = models.different_spells_cast_speed(texts, [main, wall], main, set())
    assert mods[0]["scale"] == pytest.approx(12)
    fight = {"seconds": 4.0, "first": {"Frost Wall": (1.0, 3.0)}}
    mods, notes = models.different_spells_cast_speed(texts, [main, wall], main, set(), fight)
    assert mods[0]["scale"] == pytest.approx(6 * 1.75) and "sustained row" in notes[0]["basis"]


class _SideCraterBuild:
    """A fake build: a side Leap Slam on a 4 s cooldown (0.5 s use) supported by Crater; the main skill elsewhere."""
    press_fight_hold = False

    def __init__(self):
        self.objective = type("O", (), {"full": True, "entry_scales": {}})()

    def groups(self):
        return [{"index": 2, "label": "side", "enabled": True, "fullDPS": True,
                 "skills": [{"name": "Leap Slam"}, {"name": "Crater"}], "gems": [{"name": "Leap Slam"}, {"name": "Crater"}]}]

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": []}
        if name == "getConfig":
            return {"input": {}}
        assert name == "useRates"
        if kw["actives"] == [2]:
            return {"rates": [{"name": "Crater", "speed": 1.0}]}
        return {"rates": [{"name": "Leap Slam", "index": 2, "cooldown": 4.0, "castRate": 2.0, "speed": 2.0}]}


def test_crater_counts_a_ready_side_leaps_whole_landings_in_the_real_fight(monkeypatch):
    """RAMP5 (family 12's counting readers): a side leap READY at the start lands at 0.5 s and 4.5 s in a 5 s fight:
    2 landings, x3 Fissures each, where the steady 1 / 4 s gives 1.25."""
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    build = _SideCraterBuild()
    assumptions.Assumptions(build).crater_fissures(Skill("Fireball", 1, spell=True), 1.0)
    assert build.objective.entry_scales["Crater"] == pytest.approx(3 / 4)  # (no fight context: steady)
    build = _SideCraterBuild()
    token = fight_ramp._USE_FIGHT.set({"seconds": 5.0, "how": "", "moved": False, "build": id(build)})
    try:
        assumptions.Assumptions(build).crater_fissures(Skill("Fireball", 1, spell=True), 1.0)
    finally:
        fight_ramp._USE_FIGHT.reset(token)
    assert build.objective.entry_scales["Crater"] == pytest.approx(2 / 5 * 3)


def test_stored_uses_are_an_opening_stock_refilled_one_at_a_time():
    """RAMP5 (R77-2, the manager 1 Dec 04:04): 3 stored uses of a 5 s cooldown, a 0.5 s use, first at 0.5 s: they land
    at 0.5, 1.0, 1.5, then the refills at 5.5, 10.5 (one at a time from the first use)."""
    assert fight_ramp.stock_times(0.5, 1 / 5, 6.0, 3, 0.5)[:5] == pytest.approx([0.5, 1.0, 1.5, 5.5, 10.5])
    assert fight_ramp.ready_uses(0.5, 1 / 5, 6.0, stored=3, use_time=0.5) == 4.0
    assert fight_ramp.ready_uses(0.5, 1 / 5, 1.2, stored=3, use_time=0.5) == 2.0
    assert fight_ramp.ready_uses(0.5, 1 / 5, 6.0, whole=False, stored=3, use_time=0.5) == pytest.approx(4 + 0.5 / 5)
    assert fight_ramp.ready_uses(0.5, 1 / 5, 6.0, stored=1) == fight_ramp.ready_uses(0.5, 1 / 5, 6.0)  # (unchanged)
    # a long fight: the steady rate, 1 / cooldown, plus the stock's head start (not N / cooldown)
    assert fight_ramp.ready_uses(0.5, 1 / 5, 1000.5, stored=3, use_time=0.5) == pytest.approx(1000 / 5 + 3, abs=1)


def test_family_10_and_12_read_the_rows_stored_uses():
    fight = {"seconds": 6.0, "precast": set(), "gap": 0.0}
    row = {"index": 2, "name": "Explosive Grenade", "cooldown": 5.0, "repeats": 1, "storedUses": 3}
    k, time_k, words = fight_ramp.press_fight_factor(row, 0.2, 0.5, fight)
    assert k == pytest.approx(4 / (0.2 * 6.0)) and "stored uses" in words
    token = fight_ramp._USE_FIGHT.set({"seconds": 6.0, "how": "", "moved": False, "build": 1})
    try:
        with fight_ramp.counting_uses():
            each, why = fight_ramp.cooldown_fight_rate({"cooldown": 5.0, "castRate": 2.0, "storedUses": 3}, 0.2, 5.0)
    finally:
        fight_ramp._USE_FIGHT.reset(token)
    assert each * 6.0 == pytest.approx(4.0) and "stored uses" in why
