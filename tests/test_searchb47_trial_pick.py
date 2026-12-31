"""SEARCHB47 row 1 (FRESH_AUDIT D59, THE USER's own Ice Shot request): how unfinished builds rank, which are finished side
by side, and a required damage skill pressed 0 times never comes back under "every requirement is met". Pure: no PoB."""
from __future__ import annotations

import inspect
import math
from types import SimpleNamespace

import pytest

from builder.search import inner, run as run_module, trial_pick
from builder.search.objective import rank_key
from builder.search.run import TIME_LEDGER_LABEL, relaxations
from builder.search.trial_pick import USED_LABEL, trial_key

GEMS = {name: {"name": name, "support": False, "skillTypes": types} for name, types in {
    "Ice Shot": ["Attack", "Damage", "Projectile"], "Plague Bearer": ["Persistent", "Buff"], "Leap Slam": ["Attack", "Damage", "Travel"],
    "Despair": ["Spell", "AppliesCurse"], "Spark": ["Spell", "Damage", "Triggerable"], "Herald of Ice": ["Persistent", "Buff", "Damage"],
    "Cast on Critical": ["Persistent", "Meta", "GeneratesEnergy"]}.items()}
pressed = lambda gem: not set(gem["skillTypes"]) & {"Persistent", "Meta", "Triggered"}  # noqa: E731


def trial(dps, gap, main="Ice Shot", xml=None, unused=()):
    return {"dps": dps, "value": dps, "score": 0.0, "label": main, "skeleton": {"main_skill": main, "label": main},
            "state": {"xml": xml or f"{main}{dps}"},
            "deficits": ([{"label": "Life", "amount": gap, "hard": False}] if gap else [])
            + trial_pick.deficits({s: "" for s in unused})}


def stub_run(required=("Ice Shot",), cpu_clock=False, workers=3):
    run = run_module.Run.__new__(run_module.Run)
    run.request = SimpleNamespace(objective="boss")
    run.payload = {"screen_required": list(required)}
    run.ctx = SimpleNamespace(gems=GEMS)
    run.cpu_clock, run.workers, run.seen, run.notes = cpu_clock, workers, [], []
    return run


def test_a_trial_far_from_its_requirements_is_weighed_not_ranked_by_a_hair_of_gap():
    ice, plague = trial(395, 12.10), trial(27, 11.98, "Plague Bearer")  # (FRESH1's two readings)
    assert rank_key(plague) < rank_key(ice)  # (as finished builds: the smaller gap first)
    assert trial_key(ice) < trial_key(plague)
    # a big difference in gap still counts: a unit of gap is worth half the damage
    assert trial_key(trial(1000, 3.0)) < trial_key(trial(1900, 4.0))
    assert trial_key(trial(2100, 4.0)) < trial_key(trial(1000, 3.0))
    assert trial_pick.GAP == pytest.approx(math.log(2))


def test_near_its_requirements_a_trial_ranks_as_a_finished_build():
    met, short, far = trial(1000, 0), trial(50_000, 0.05), trial(90_000, 1.2)
    assert sorted([far, short, met], key=trial_key) == [met, short, far] == sorted([far, short, met], key=rank_key)


def test_the_switches_put_the_old_order_back(monkeypatch):
    monkeypatch.setattr(trial_pick, "TRIAL_RANK", False)
    a = trial(395, 12.10)
    assert trial_key(a) == rank_key(a)
    monkeypatch.setattr(trial_pick, "REQUIRED_USED", False)
    assert worker(final()).unused_required({"unused": {"Ice Shot": "why"}}) == []


def final(share=None, choices=None, central="Plague Bearer", cut=None, presses=None):
    shares = {"main": 0.5, "free": False, "presses": presses or {}, "uses": {}, "deducted": {}, "charged": {}}
    if share is not None and central == "Ice Shot":
        shares["main"] = share
    return {"skeleton": {"main_skill": central}, "press_choices": choices or {}, "main_cost_cut": cut,
            "assumptions": [{"label": TIME_LEDGER_LABEL, "shares": shares}]}


def test_a_required_damage_skill_never_pressed_is_unused():
    def read(f):
        return {**trial_pick.unpaid(["Ice Shot"], f, GEMS, pressed),
                **trial_pick.reading(["Ice Shot"], f, GEMS, pressed, set(), {})["unused"]}
    assert "0 times" in read(final(choices={"Ice Shot": 0.0}))["Ice Shot"]
    assert "isn't part of the boss rotation" in read(final())["Ice Shot"]
    assert read(final(presses={"Ice Shot (group 2)": 0.3})) == {}
    # as the central skill: used, unless the other presses or its own costs leave it none
    assert read(final(0.6, central="Ice Shot")) == {}
    assert "take all of the fight's time" in read(final(0.0, central="Ice Shot"))["Ice Shot"]
    assert "can't pay its costs" in read(final(0.6, central="Ice Shot", cut=0.0))["Ice Shot"]
    assert read(final(0.6, central="Ice Shot", cut=0.2)) == {}
    # a travel skill isn't judged here (run.required_time_flags flags it)
    got = trial_pick.reading(["Leap Slam"], final(choices={"Leap Slam": 0.0}), GEMS, pressed, set(), {})
    assert got["unused"] == {} and "0 times" in got["idle"]["Leap Slam"]


def test_an_unused_required_skill_fails_the_check_and_ranks_last():
    row = trial_pick.check_row("Ice Shot", "why")
    assert row["ok"] is False and row["label"] == "Required skill used: Ice Shot"
    assert "take Ice Shot off the required skills" in relaxations([row])[0]
    uses, unused = trial(395, 2.0), trial(9000, 0, "Plague Bearer", unused=["Ice Shot"])
    assert trial_key(uses) < trial_key(unused)
    source = inspect.getsource(run_module.Run.result)
    assert source.index("trial_pick.check_row(skill, why)") < source.index('failing = [c for c in checks if c["ok"] is False]')


def worker(read, item=False):
    search = inner.Search.__new__(inner.Search)
    search.ctx = SimpleNamespace(gems=GEMS, request=SimpleNamespace(require=SimpleNamespace(skills=["Ice Shot"])))
    search.skeleton = SimpleNamespace(as_dict=lambda: {"main_skill": "Plague Bearer"})
    search.assumptions = SimpleNamespace(active=read["assumptions"])
    group = {"index": 2, "enabled": True, "fullDPS": not item, "fromItem": item, "main": False, "gems": [{"name": "Ice Shot"}]}
    search.build = SimpleNamespace(objective=SimpleNamespace(full=True), press_rates={}, groups=lambda: [group])
    return search


def test_a_worker_judges_use_on_full_dps_only():
    search = worker(final())
    search.build.objective.full = False
    assert search.required_reading() is None and search.unused_required(None) == []
    search.build.objective.full = True
    assert [d["label"] for d in search.unused_required(search.required_reading())] == [f"{USED_LABEL}: Ice Shot"]


def test_a_granted_skill_is_held_against_the_finished_build_only():
    """(It joins Full DPS on the finished build alone: Search.include_granted, which leaves `granted_failed`.)"""
    search = worker(final(), item=True)
    assert "Ice Shot" in search.required_reading()["unused"] and search.unused_required(search.required_reading()) == []
    search.granted_failed = {}
    assert len(search.unused_required(search.required_reading())) == 1


def test_the_required_skills_own_setup_is_kept_and_finished():
    run = stub_run()
    ice, others = trial(5, 14.0), [trial(900 - i, 9.0, f"Other {i}") for i in range(4)]
    ranked = [*others, ice]
    assert run.with_required(ranked[:1], ranked) == [others[0], ice]
    assert run.with_required([ice], ranked) == [ice]
    run.seen = ranked
    assert run.finalists(others[0], 3) == [others[0], others[1], ice]
    assert run.finalists(others[0], 1) == [ice]  # (one engine: the line that is sure to use it)
    assert stub_run(required=()).with_required(ranked[:1], ranked) == ranked[:1]
    assert stub_run(required=("Leap Slam",)).required_setups() == set()


def test_finalists_are_other_setups_before_second_states():
    a, a2, b, c = trial(900, 0, "A"), trial(800, 0, "A"), trial(700, 0, "B"), trial(600, 0, "C")
    pick = lambda n, seen=(a, a2, b, c): trial_pick.finalists(list(seen), a, n, lambda xml: xml)  # noqa: E731
    assert pick(3) == [a, b, c] and pick(4) == [a, b, c, a2] and pick(1) == [a]
    assert pick(3, (a, a2, {**a, "dps": 1})) == [a, a2]  # (the same state is never finished twice)


def test_a_real_run_finishes_three_on_idle_engines_and_the_gates_clock_one():
    if not __import__("os").environ.get("POE2_SEARCH_FINAL_LINES"):
        assert run_module.final_lines(False) == 3 and run_module.final_lines(True) == 1


@pytest.mark.parametrize("setups, replicas, workers, extra", [(5, 1, 3, 1), (3, 1, 3, 0), (2, 1, 3, 1), (5, 1, 6, 1), (1, 6, 6, 0),
                                                              (4, 1, 6, 2), (12, 1, 6, 0)])
def test_a_rounds_idle_engines_get_a_second_search(setups, replicas, workers, extra):
    assert stub_run(workers=workers).idle_places(setups, replicas) == extra
    assert stub_run(workers=workers, cpu_clock=True).idle_places(setups, replicas) == 0


def test_the_reason_is_one_plain_sentence():
    """(The manager, 22 Dec 17:17: the build is still delivered, labelled, with the reason in one plain sentence)"""
    row = trial_pick.check_row("Ice Shot", "the build can't pay its costs: it is used at x0.001 of its pace")
    assert trial_pick.reason(row) == ("Ice Shot is in the build as you asked, but never used in the boss fight: the build can't pay "
                                      "its costs: it is used at x0.001 of its pace.")
    assert trial_pick.reason({"label": "Life", "ok": False}) is None


def test_a_setup_far_behind_isnt_finished_in_place_of_the_best_ones_next_build():
    """(U330 A) Ice Shot, POE2T39960: 189,864 was finished with 35,912 and 30,970 of two other setups beside it, not with its own 151,547."""
    def built(label: str, dps: float, short: float = 0.0) -> dict:
        return {"label": label, "dps": dps, "score": 0.0, "state": {"xml": f"{label} {dps}"},
                "deficits": [{"label": "Life", "amount": short, "hard": False}] if short else []}

    best, second, third = built("Amazon", 189_864), built("Amazon", 151_547), built("Amazon", 146_229)
    far, further, close = built("Acolyte", 35_912), built("Lich", 30_970), built("Deadeye", 120_000)
    pick = lambda seen, count=3, near=True: trial_pick.finalists(seen, best, count, lambda xml: xml, key=lambda r: -r["dps"], near=near)  # noqa: E731
    seen = [further, third, far, second, best]
    assert pick(seen, near=False) == [best, far, further]  # (as it was)
    assert pick(seen) == [best, second, third]
    assert pick([*seen, close]) == [best, close, second]  # (another setup that may still win goes first, as it was)
    assert pick([best, second, far, further], 4) == [best, second, far, further]  # (nothing else left to finish)
    assert trial_pick.behind(far, best) and not trial_pick.behind(far, built("Amazon", 189_864, 0.5))  # (closer to its requirements)
