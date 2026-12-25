"""SEARCHB48 row 4 (the manager, 22 Dec 20:18; THE USER's Ice Shot request, POE2T37277): a build with no damage source scores 0; a
setup whose own main skill isn't there is never tried, finished or delivered; the unused-skill rule judges by sources. Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.pob.pool import WorkerError
from builder.request.constraints import presses
from builder.search import inner, involvement, objective, required_use, trial_pick
from builder.search.run import Run, relaxations
from builder.search.skeletons import NoMainSkill

ELEMENTAL = {"FullDPS": 0.0, "CombinedDPS": 2126.1, "SkillDPS": [], "SkillName": "Elemental Discharge"}


def scorer(full=True, **more):
    o = objective.Objective.__new__(objective.Objective)
    o.__dict__.update({"base_full": full, "extra": False, "added_dps": 0.0, "added_parts": {}, "entry_scales": {}, "press_scales": {}, "on_death": set(), "life_factor": 1.0,
                       "uptime_factor": 1.0, "whole_scales": {}, "cull_scale": 1.0, "involvement": {"main": "Ice Shot", "mains": ["Ice Shot"]}, **more})
    return o


def test_a_build_with_nothing_in_full_dps_scores_only_what_our_models_add():
    assert scorer().dps(ELEMENTAL) == 0.0 and scorer().clear_damage(ELEMENTAL) == 0.0
    assert scorer(added_dps=50.0).dps(ELEMENTAL) == pytest.approx(50.0)
    assert scorer(added_dps=50.0).clear_damage(ELEMENTAL) == pytest.approx(50.0)
    assert scorer(full=False).dps(ELEMENTAL) == pytest.approx(2126.1)  # (a trial on the main skill alone)
    counted = {"FullDPS": 300.0, "CombinedDPS": 100.0, "SkillDPS": [{"name": "Ice Shot", "dps": 300.0, "count": 1}]}
    assert scorer().dps(counted) == pytest.approx(300.0)


def test_a_what_if_on_an_empty_base_reads_the_main_skill():
    """PoB leaves Full DPS out of a what-if when the build it starts from has nothing in it: a weapon that gives the main its damage counts."""
    case = {k: v for k, v in ELEMENTAL.items() if k != "FullDPS"}
    assert scorer().dps(case) == pytest.approx(2126.1)
    from builder.search.state import Build

    b = SimpleNamespace(evals=0, stats={"FullDPS": 0.0, "Life": 900.0}, added_stats=dict, tick=lambda: None,
                        objective=SimpleNamespace(prepare=lambda s: s, score=lambda s: s.get("FullDPS", "left out"), alt_recorder=None))
    (score, stats), = Build._scored(b, [dict(case)], fill_from_base=True)
    assert score == "left out" and stats["Life"] == 900.0


def test_no_source_is_no_share():
    assert scorer().involved_rows(ELEMENTAL) == []
    assert inner.dps_sources(scorer(), ELEMENTAL, {}) == [] and inner.involvement_report(scorer(), ELEMENTAL) is None
    main_alone, = scorer(full=False).involved_rows(ELEMENTAL)
    assert main_alone["dps"] == pytest.approx(2126.1)


# the setup's own skill ------------------------------------------------------------------------------------------------


def malice(*groups, granted="unique:Font of Power"):
    build = SimpleNamespace(groups=lambda: list(groups), set_group=lambda **k: None)
    s = SimpleNamespace(build=build, skeleton=SimpleNamespace(main_skill="Malice", granted_by=granted), problems=["Font of Power can't go in the hands"],
                        tree=SimpleNamespace(ascendancy_round=lambda: None))
    return s


BOW = {"index": 1, "enabled": True, "main": True, "gems": [{"name": "Ice Shot"}], "skills": [{"name": "Ice Shot"}]}
FONT = {"index": 2, "enabled": True, "main": False, "gems": [{"name": "Malice"}], "skills": [{"name": "Malice"}]}


def test_a_setup_without_its_own_main_skill_ends_there():
    with pytest.raises(NoMainSkill, match="Malice didn't appear after taking Font of Power; Font of Power can't go in the hands"):
        inner.Search.adopt_granted_skill(malice(BOW), "Font of Power")
    inner.Search.adopt_granted_skill(malice(BOW, FONT), "Font of Power")


def test_a_main_skill_lost_later_ranks_the_build_last_and_fails_its_result():
    missing = inner.Search.main_missing
    assert missing(malice(BOW)) == "Font of Power, which grants it, isn't in the build"
    assert missing(malice(BOW, FONT)) is None and missing(malice(BOW, granted=None)) is None
    assert missing(malice({**FONT, "enabled": False}, BOW)) is not None
    assert missing(malice({"index": 1})) is None  # (no skill listed at all: it can't tell)
    row, = trial_pick.main_deficit("Malice", "gone")
    assert trial_pick.main_deficit("Malice", None) == []
    whole = {"dps": 10.0, "value": 10.0, "deficits": [{"label": "Life", "amount": 9.0, "hard": False}]}
    lost = {"dps": 9e9, "value": 9e9, "deficits": [row]}
    for key in (trial_pick.trial_key, trial_pick.floor_order):
        assert key(whole) < key(lost)
    check = trial_pick.main_row("Malice", "Font of Power, which grants it, isn't in the build")
    assert check["ok"] is False and trial_pick.reason(check) == (
        "The build is set up around Malice, which isn't in it: Font of Power, which grants it, isn't in the build.")
    assert relaxations([check]) == ["allow the item or passive that grants Malice, or another skill"]


def test_the_run_leaves_a_refused_setup_out_and_says_why():
    run = Run.__new__(Run)
    run.__dict__.update({"notes": [], "seen": [], "probes": {}, "best": None, "live": {}, "emit": lambda *a, **k: None})
    text = ("Traceback (most recent call last):\n  File \"inner.py\", line 1\n"
            "builder.search.skeletons.NoMainSkill: Malice didn't appear after taking Font of Power")
    assert run._record([WorkerError(text), WorkerError(text)]) == [] and run.best is None
    assert run.notes == run.refused == ["A setup was left out: Malice didn't appear after taking Font of Power."]
    assert Run.refused == []


# the unused-skill rule by sources -----------------------------------------------------------------------------------------

GEMS = {"Ice Shot": {"name": "Ice Shot", "support": False, "skillTypes": ["Attack", "Damage", "Projectile"]},
        "Blink": {"name": "Blink", "support": False, "skillTypes": ["Spell", "Travel"]}}


def read(damage, main=True, full=True, skill="Ice Shot"):
    shares = {"main": 1.0, "free": False, "presses": {skill: 0.5}, "uses": {}, "deducted": {}, "charged": {}}
    final = {"skeleton": {"main_skill": "Ice Shot"}, "press_choices": {}, "assumptions": [{"label": trial_pick.TIME_LEDGER_LABEL, "shares": shares}]}
    group = {"index": 1, "enabled": True, "fullDPS": full, "main": main, "gems": [{"name": skill, "enabled": True, "support": False}]}
    return trial_pick.reading([skill], final, GEMS, presses, set(), {"groups": [group], "damage": damage})


def test_a_build_whose_every_source_is_excluded_scores_0_too():
    """An explosion that needs enemies to die (Fiery Death) is all of its Full DPS: the main skill doesn't stand in for it."""
    stats = {"FullDPS": 1000.0, "CombinedDPS": 60.0, "SkillDPS": [{"name": "Fiery Death", "dps": 1000.0, "count": 1}]}
    assert scorer(on_death={"Fiery Death"}).dps(stats) == 0.0
    assert scorer(on_death={"Fiery Death"}).dps({**stats, "FullDPS": None}) == pytest.approx(60.0)


def test_a_required_damage_skill_none_of_the_damage_comes_from_fails():
    why = read({"Ice Shot": 0.0})["unused"]["Ice Shot"]
    assert why == "none of the boss damage comes from it (its sources add up to 0)"
    check = trial_pick.check_row("Ice Shot", why)
    assert check["delivered"] == "0 damage" and trial_pick.is_unused_row(check)
    assert trial_pick.reason(check) == f"Ice Shot is in the build as you asked, but {why}."
    assert read({"Ice Shot": 0.7})["unused"] == {}
    assert read(None)["unused"] == {}  # (sources not read: judged by its use alone)
    assert read({"Ice Shot": 0.0}, main=False, full=False)["unused"] == {}  # (kept out of the damage sum: its presses say)
    assert read({"Blink": 0.0}, skill="Blink") == {"unused": {}, "idle": {}}  # (a skill that needn't deal damage)


def test_its_damage_is_read_from_the_builds_sources():
    def by(stats, **more):
        return required_use.by_source(SimpleNamespace(objective=scorer(**more), stats=stats))

    assert by(ELEMENTAL) == {"Ice Shot": 0.0}
    assert by({"FullDPS": 300.0, "CombinedDPS": 100.0, "SkillDPS": [{"name": "Ice Shot", "dps": 100.0, "count": 1},
                                                                  {"name": "Tornado", "dps": 200.0, "count": 1}]}) == {"Ice Shot": pytest.approx(100.0)}
    assert by(ELEMENTAL, full=False) is None and by(ELEMENTAL, involvement=None) is None
    assert required_use.by_source(SimpleNamespace(objective=None, stats={})) is None


def test_a_build_that_deals_nothing_ranks_behind_every_one_that_does():
    met = {"dps": 0.0, "value": 0.0, "deficits": []}
    short = {"dps": 5.0, "value": 5.0, "deficits": [{"label": "Life", "amount": 3.0, "hard": False}]}
    unused = {**short, "deficits": [*short["deficits"], *trial_pick.deficits({"Ice Shot": "x"})]}
    for key in (trial_pick.trial_key, trial_pick.floor_order):
        assert key(short) < key(unused) < key(met)


@pytest.mark.parametrize("stats,dps", [({"FullDPS": 0.0, "CombinedDPS": 2126.1}, 0.0), ({"FullDPS": 640.0, "CombinedDPS": 2126.1}, 640.0)])
def test_the_charm_advice_reads_the_dps_gate_on_the_headline(stats, dps):
    from builder.search import charm_feed

    build = SimpleNamespace(stats=stats, objective=SimpleNamespace(dps=lambda got: got["FullDPS"]),
                            call=lambda name, **_: dict(stats) if name == "stats" else {})
    row = charm_feed.build_weaknesses(build, SimpleNamespace(dps_gate=1000.0))[0]
    assert row["weakness"] == "DPS" and row["how"].startswith(f"your DPS {dps:,.0f} is under the DPS gate 1,000")
