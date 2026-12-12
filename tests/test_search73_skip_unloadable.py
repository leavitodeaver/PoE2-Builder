"""(SEARCH73; FASTA2's POE2T17783 / 17784 via the manager 10 Dec 14:59) A gemDeltas batch failing on "unknown gem <name>"
after the preview reinstall (or with the preview off) is sent again without that gem's cases; each dropped case reads no
damage (NO_DAMAGE_OFFSET: never picked). Other methods and errors are raised as before."""
from types import SimpleNamespace

import pytest

from builder import preview
from builder.pob.engine import PobError
from builder.search import state
from builder.search.state import Build, UNLOADABLE_RESULT


class Engine:
    """PoB that doesn't know the gems in `unknown` (fails the whole batch on the first, as bridge.gemDeltas does)."""

    def __init__(self, unknown):
        self.unknown, self.batches = set(unknown), []
        self.lua = SimpleNamespace(run=lambda code, name: None)

    def call(self, method, **kwargs):
        cases = kwargs.get("cases") or []
        self.batches.append([c.get("gem") or c.get("newGroup") for c in cases])
        for case in cases:
            for name in [case.get("gem"), *(case.get("newGroup") or ())]:
                if name in self.unknown:
                    raise PobError(f"gemDeltas: bridge.lua:6980: unknown gem {name}\nstack traceback:\n...")
        return {"results": [{"FullDPS": 100.0 + i} for i in range(len(cases))]}


def build(engine):
    b = Build.__new__(Build)
    b.engine, b._stonefist = engine, None
    b.ctx = SimpleNamespace(request=SimpleNamespace(preview_1_0=False))
    return b


CASES = [{"group": 1, "slot": 2, "gem": "Martial Tempo"}, {"group": 1, "slot": 2, "gem": "Abundant Remnants I"},
         {"newGroup": ["Fireball", "Abundant Remnants I"]}, {"group": 1, "slot": 3, "gem": "Unknown Two"},
         {"group": 1, "slot": 2, "remove": True}]


def test_unloadable_gems_are_dropped_and_read_no_damage(monkeypatch):
    monkeypatch.setattr(preview, "on", lambda request: False)
    e = Engine({"Abundant Remnants I", "Unknown Two"})
    b = build(e)
    got = b.call("gemDeltas", cases=CASES, fields=["FullDPS"])["results"]
    assert len(got) == len(CASES)
    assert got[0] == {"FullDPS": 100.0} and got[4] == {"FullDPS": 101.0}  # (the loadable cases, in their places)
    for i in (1, 2, 3):
        assert got[i]["FullDPS"] == 0.0 and got[i]["SkillDPS"] == [] and got[i]["unloadableGem"]
    assert got[1]["unloadableGem"] == "Abundant Remnants I" and got[3]["unloadableGem"] == "Unknown Two"
    assert b.unloadable_gems == {"Abundant Remnants I": 2, "Unknown Two": 1}
    assert e.batches[-1] == ["Martial Tempo", None]


def test_after_a_reinstall_that_did_not_help_the_cases_are_still_dropped(monkeypatch):
    monkeypatch.setattr(preview, "on", lambda request: True)
    monkeypatch.setattr(preview, "install", lambda engine, request: True)
    b = build(Engine({"Abundant Remnants I"}))
    got = b.call("gemDeltas", cases=CASES[:2])["results"]
    assert got[0] == {"FullDPS": 100.0} and got[1]["unloadableGem"] == "Abundant Remnants I"
    assert b.preview_reinstalls == 1


def test_every_case_unloadable_needs_no_engine_call(monkeypatch):
    monkeypatch.setattr(preview, "on", lambda request: False)
    e = Engine({"Abundant Remnants I"})
    got = build(e).call("gemDeltas", cases=[CASES[1]])["results"]
    assert got == [dict(UNLOADABLE_RESULT, unloadableGem="Abundant Remnants I")] and len(e.batches) == 1


def test_other_methods_errors_and_the_switch_raise(monkeypatch):
    monkeypatch.setattr(preview, "on", lambda request: False)
    with pytest.raises(PobError):
        build(Engine({"Abundant Remnants I"})).call("setGroup", cases=CASES)  # (a commit stays an error)
    e = Engine(set())
    e.call = lambda method, **kw: (_ for _ in ()).throw(PobError("boom"))
    with pytest.raises(PobError):
        build(e).call("gemDeltas", cases=CASES)
    monkeypatch.setattr(state, "SKIP_UNLOADABLE", False)
    with pytest.raises(PobError):
        build(Engine({"Abundant Remnants I"})).call("gemDeltas", cases=CASES)


def test_a_dropped_case_scores_below_every_damaging_case():
    from builder.search.objective import NO_DAMAGE_OFFSET
    assert UNLOADABLE_RESULT["FullDPS"] == 0.0 and NO_DAMAGE_OFFSET >= 1e6
