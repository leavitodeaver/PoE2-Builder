"""SEARCH56 (the manager 2 Dec 12:51; TIME4's d7e729d7 for bypass_round; MECHC86's charge state): Build.snapshot / restore
carry the values the models set on the build object (every attribute outside Build.OWN_FIELDS / CARRY_SKIP), deep-copied,
so a restore after a rejected trial no longer leaves the trial's round-behind values (POE2T10238: 2b75d seed 2's
delivered build, 14 of 106 carried values leaked by a group-off trial; one settle after the restore read 71,756 DPS
against 88,090-91,540 at rest). Pure: a stand-in engine."""
from __future__ import annotations

from builder.search import state
from builder.search.state import Build


class _Stub(Build):
    """A Build whose PoB calls answer from a dict (the XML string is the whole build)."""

    def call(self, method, **kwargs):
        if method == "exportXml":
            return {"xml": self.__dict__.setdefault("_xml_now", "<a/>")}
        if method == "loadXml":
            self.__dict__["_xml_now"] = kwargs["xml"]
            return {}
        if method == "getConfig":
            return {"input": {}}
        return {}

    def refresh(self):
        return 0.0


def _stub():
    build = _Stub(None, None, None)
    return build


_Stub.OWN_FIELDS = Build.OWN_FIELDS | {"_xml_now"}  # (the stand-in's own XML holder)


def test_own_fields_are_exactly_the_attributes_build_init_sets():
    assert set(vars(Build(None, None, None))) == set(Build.OWN_FIELDS)


def test_a_restore_puts_back_the_carried_values_and_drops_ones_set_since(monkeypatch):
    monkeypatch.setattr(state, "CARRY", True)
    build = _stub()
    build.kills = 3.0
    build.side_rows = [{"name": "Leap Slam", "dps": 100.0, "parts": {"hit": 1.0}}]
    snap = build.snapshot()
    build.kills = 9.0
    build.side_rows[0]["parts"]["hit"] = 5.0  # (changed in place two levels down: d7e729d7's one-level copy leaked it)
    build.orb_presses = 2.0  # (first set during the trial)
    build.restore(snap)
    assert build.kills == 3.0
    assert build.side_rows == [{"name": "Leap Slam", "dps": 100.0, "parts": {"hit": 1.0}}]
    assert not hasattr(build, "orb_presses")
    build.side_rows[0]["dps"] = 1.0  # (the restored copy isn't the snapshot's: a second restore reads the same)
    build.restore(snap)
    assert build.side_rows[0]["dps"] == 100.0


def test_own_fields_and_caches_are_never_rewound(monkeypatch):
    monkeypatch.setattr(state, "CARRY", True)
    build = _stub()
    build._stock_fights = {"k": 1}
    snap = build.snapshot()
    build.evals, build.judge_seconds = 40, 3.5
    build._stock_fights["k2"] = 2
    build.restore(snap)
    assert (build.evals, build.judge_seconds) == (40, 3.5)
    assert build._stock_fights == {"k": 1, "k2": 2}


def test_switched_off_the_snapshot_carries_nothing(monkeypatch):
    monkeypatch.setattr(state, "CARRY", False)
    build = _stub()
    build.kills = 3.0
    snap = build.snapshot()
    assert "carried" not in snap
    build.kills = 9.0
    build.restore(snap)
    assert build.kills == 9.0
