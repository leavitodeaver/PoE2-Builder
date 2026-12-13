"""SEARCHB32 (for UI13; the manager 12 Dec 12:24): a saved result's code scored with today's search (builder.search.rescore,
inner.rescore_task), as finalize's reload check scores a delivered build: the passive corrections on (SEARCH63), the
delivered press choices and the 1.0 virtual ascendancy put back; the saved result now carries that virtual state."""
from __future__ import annotations

import inspect
import json
from types import SimpleNamespace

import pytest

from builder.search import inner, rescore


def test_rescore_task_scores_the_code_with_fresh_score_and_its_press_and_virtual(monkeypatch):
    seen = {}

    def fake_fresh(engine, payload, skeleton, xml, report=None, virtual=None, press=None, keep=None):
        seen.update(xml=xml, virtual=virtual, press=press, payload=payload, skeleton=skeleton)
        keep["search"] = SimpleNamespace(press_dropped=["Gone Skill"])
        return 1234.5

    monkeypatch.setattr(inner, "fresh_score", fake_fresh)
    monkeypatch.setattr(inner.codes, "decode", lambda code: f"<xml {code}>")
    monkeypatch.setattr(inner, "made_with", lambda: {"commit": "abc"})
    out = inner.rescore_task(None, None, {"p": 1}, {"s": 2}, "CODE", press={"Chaos Bolt": 0.25},
                             virtual={"maa_alloc": {"tradition": "Karui"}})
    assert out == {"dps": 1234.5, "press_dropped": ["Gone Skill"], "made_with": {"commit": "abc"}}
    assert seen["xml"] == "<xml CODE>" and seen["press"] == {"Chaos Bolt": 0.25}
    assert seen["virtual"] == {"maa_alloc": {"tradition": "Karui"}}


def test_fresh_score_still_puts_the_passive_corrections_on_and_hands_back_its_search():
    # (GGG1's note: met since SEARCH63's 9181e5b56; pinned here for the re-score path too)
    source = inspect.getsource(inner.fresh_score)
    assert source.index('build.call("loadXml"') < source.index("fresh.correct_passives()")
    assert 'keep["search"] = fresh' in source


class FakePool:
    def __init__(self, answer):
        self.answer, self.tasks = answer, None

    def run_tasks(self, tasks, **_):
        self.tasks = tasks
        return [self.answer]


def saved(**extra):
    return {"request": {}, "skeleton": {"main_skill": "Arc"}, "code": "CODE", "dps": {"full": 406.1},
            "press_choices": {"Chaos Bolt": 0.25}, **extra}


def test_rescore_saved_sends_one_task_and_compares_with_the_saved_dps(monkeypatch):
    monkeypatch.setattr(rescore, "rescore_payload", lambda result, table=None: {
        "payload": {}, "skeleton": result["skeleton"], "code": result["code"],
        "press": result.get("press_choices"), "virtual": result.get("virtual") or None})
    pool = FakePool({"dps": 416.9, "press_dropped": [], "made_with": {"commit": "c9f"}})
    out = rescore.rescore_saved(saved(virtual={"knight_alloc": {}}), pool)
    assert pool.tasks[0][0] == "builder.search.inner:rescore_task"
    assert pool.tasks[0][1]["press"] == {"Chaos Bolt": 0.25}
    assert out["saved_dps"] == 406.1 and out["today_dps"] == 416.9 and out["differs"] is True
    assert out["change"] == pytest.approx(416.9 / 406.1 - 1)
    assert out["virtual_unsaved"] is False and out["made_with_now"] == {"commit": "c9f"}
    same = rescore.rescore_saved(saved(), FakePool({"dps": 406.1 * 1.004}))
    assert same["differs"] is False and same["virtual_unsaved"] is True  # (an older result: no "virtual" key)


def test_rescore_saved_raises_a_failed_or_cancelled_task():
    from builder.pob.pool import WorkerError

    with pytest.raises(WorkerError):
        rescore.rescore_saved(saved(), FakePool(WorkerError("boom")))
    with pytest.raises(RuntimeError):
        rescore.rescore_saved(saved(), FakePool(None))


def test_rescore_payload_reads_the_saved_request_and_keeps_old_results_press_free(monkeypatch):
    import builder.search.context as context

    monkeypatch.setattr(context, "make_payload", lambda request, table: {"league": "x"})
    import builder.request.schema as schema

    monkeypatch.setattr(schema.BuildRequest, "model_validate", classmethod(lambda cls, d: SimpleNamespace(**d)))
    old = rescore.rescore_payload({"request": {}, "skeleton": {}, "code": "C", "dps": {"full": 1}})
    assert old["press"] is None and old["virtual"] is None  # (before FINALIZE5 / this change)
    new = rescore.rescore_payload(saved(virtual={"maa_alloc": {"fan": []}}))
    assert new["press"] == {"Chaos Bolt": 0.25} and new["virtual"] == {"maa_alloc": {"fan": []}}


def test_the_result_carries_the_virtual_state_and_it_survives_json():
    from builder.preview import master_at_arms
    from builder.search import run

    assert 'result["virtual"] = virtual' in inspect.getsource(inner.finalize_task)
    assert '"virtual": final.get("virtual") or {}' in inspect.getsource(run)
    build = SimpleNamespace(virtual_ascendancy="Master at Arms", maa_alloc=master_at_arms.default_allocation(),
                            maa_chosen_for="Spear Stab")
    state = master_at_arms.virtual_state(build)
    back = json.loads(json.dumps(state, default=str))
    assert back == state
    put = SimpleNamespace()
    master_at_arms.put_virtual_state(put, back)
    assert put.maa_alloc == build.maa_alloc and put.virtual_ascendancy == "Master at Arms"
