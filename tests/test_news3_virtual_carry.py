"""(R10 NEWS3, the manager 10 Dec 13:09 grant) A 1.0 virtual class / ascendancy (the Shadow's Infiltrator / Assassin,
the Duelist's Master at Arms / Knight) survives a worker hand-over (inner.Search.state -> a fresh Search.load) and the
reloads of the exported code (inner.reload_code, fresh_score). POE2T15140's Infiltrator search delivered "Monk / None"
with no Infiltrator node: PoB's XML holds only the host class, and master_at_arms.before_call clears the virtual
fields on every loadXml.

Pure: the real state.Build.call wrapper on a fake engine whose XML, like PoB's, holds only the host class."""
from __future__ import annotations

import inspect
import re
from types import SimpleNamespace

import pytest

from builder.preview import master_at_arms as maa
from builder.search import inner
from builder.search.state import Build

pytestmark = pytest.mark.usefixtures("old_tree_file")  # (the classes as previews: the old tree alone has them so)


class FakeEngine:
    """PoB's side: the class it was sent, an XML holding only that, facts reading it back."""

    def __init__(self) -> None:
        self.cls, self.asc = "Scion", "None"

    def call(self, method, **kwargs):
        if method == "setClass":
            self.cls, self.asc = kwargs["className"], kwargs.get("ascendancy") or "None"
            return {}
        if method == "exportXml":
            return {"xml": f'<PathOfBuilding class="{self.cls}" ascend="{self.asc}"/>'}
        if method == "loadXml":
            self.cls, self.asc = re.search(r'class="([^"]*)" ascend="([^"]*)"', kwargs["xml"]).groups()
            return {}
        if method == "facts":
            return {"className": self.cls, "ascendClassName": self.asc, "level": 90, "warnings": [], "stats": {}}
        if method == "resetConfig":
            raise Reached(method)
        if method == "getConfig":
            return {"input": {}}
        return {}


class Reached(Exception):
    """Stops a real inner function at the step after the one under test."""


def fresh_build() -> Build:
    build = Build.__new__(Build)  # (only Build.call's wrapper is under test: no ctx, no objective)
    build.engine, build._stonefist = FakeEngine(), None
    build.squire_gear = {}  # (ITEMS22: Build.__init__ sets it; snapshot reads it. TRAIN185 t185fix)
    return build


CASES = [("Shadow", "Infiltrator", "Monk"), ("Shadow", "Assassin", "Monk"),
         ("Duelist", "Master at Arms", "Mercenary"), ("Duelist", "Knight", "Mercenary")]


def made(class_name: str, ascendancy: str) -> Build:
    """A worker's build: the virtual class set, its allocation read (made), a choice cache set."""
    build = fresh_build()
    build.call("setClass", className=class_name, ascendancy=ascendancy)
    if class_name == "Shadow":
        from builder.preview import shadow

        shadow.allocation(build)
        build.shadow_chosen_for = (ascendancy, "Main Skill")
    facts = build.call("facts")
    assert (facts["className"], facts["ascendClassName"]) == (class_name, ascendancy)
    return build


def load_into(build: Build, state: dict) -> None:
    """inner.Search.load on a fresh worker's Search, stopped after its loadXml (at correct_passives)."""
    def stop():
        raise Reached("correct_passives")
    with pytest.raises(Reached):
        ctx = SimpleNamespace(request=None)  # (SEARCHB50: load reads the enemy from the request)
        inner.Search.load(SimpleNamespace(build=build, correct_passives=stop, ctx=ctx), state)


@pytest.mark.parametrize("class_name,ascendancy,host", CASES)
def test_a_worker_hand_over_keeps_the_virtual_ascendancy(class_name, ascendancy, host):
    one = made(class_name, ascendancy)
    state = {"xml": one.call("exportXml")["xml"], "virtual": inner._virtual_state(one)}
    assert host in state["xml"] and class_name not in state["xml"]  # (PoB's XML: the host class only)
    two = fresh_build()
    load_into(two, state)
    facts = two.call("facts")
    assert (facts["className"], facts["ascendClassName"]) == (class_name, ascendancy)
    assert inner._virtual_state(two) == inner._virtual_state(one)  # (the allocation and its choice cache too)
    # Without the carried fields (a state from before this fix): the host class with no ascendancy, as POE2T15140
    three = fresh_build()
    load_into(three, {"xml": state["xml"]})
    assert three.call("facts")["className"] == host


@pytest.mark.parametrize("class_name,ascendancy,host", CASES)
def test_the_export_reload_keeps_the_virtual_ascendancy(class_name, ascendancy, host, monkeypatch):
    build = made(class_name, ascendancy)
    before = inner._virtual_state(build)
    code = inner.codes.encode(build.call("exportXml")["xml"])
    search = SimpleNamespace(build=build, assumptions=SimpleNamespace(reinstall=lambda: None))
    monkeypatch.setattr(inner, "replaced_cost_warnings", lambda facts, _pools: facts)
    _joined, reloaded, _mismatched = inner.reload_code(search, code, {"stats": {}, "warnings": []})
    assert (reloaded["className"], reloaded["ascendClassName"]) == (class_name, ascendancy)
    assert inner._virtual_state(build) == before


@pytest.mark.parametrize("class_name,ascendancy,host", CASES)
def test_the_fresh_score_reload_keeps_the_virtual_ascendancy(class_name, ascendancy, host, monkeypatch):
    one = made(class_name, ascendancy)
    xml, virtual = one.call("exportXml")["xml"], inner._virtual_state(one)
    two = fresh_build()
    monkeypatch.setattr(inner, "Search", lambda *a, **k: SimpleNamespace(build=two, gems=SimpleNamespace(), correct_passives=lambda: None,  # (TRAIN176: search-r10's SEARCH63 step)
                                                                         ctx=SimpleNamespace(request=None)))
    monkeypatch.setattr(inner, "boss_config", lambda _request: {})
    with pytest.raises(Reached):  # (stopped at its resetConfig, the step after the loadXml)
        inner.fresh_score(None, {}, {}, xml, virtual=virtual)
    assert two.call("facts")["className"] == class_name and inner._virtual_state(two) == virtual


def test_the_state_carries_the_virtual_fields():
    assert '"virtual": _virtual_state(self.build)' in inspect.getsource(inner.Search.state)
    assert "virtual=virtual" in inspect.getsource(inner.finalize_task)  # (finalize's fresh score gets them)


def test_a_build_with_no_virtual_class_carries_nothing():
    build = fresh_build()
    build.call("setClass", className="Warrior", ascendancy="Titan")
    assert inner._virtual_state(build) == {"class_ascendancy": "Titan"}
    maa.put_virtual_state(build, None)  # (a no-op)
    assert build.call("facts")["className"] == "Warrior"


@pytest.mark.parametrize("class_name,ascendancy,host", CASES)
def test_a_restore_without_carry_keeps_the_virtual_ascendancy(class_name, ascendancy, host, monkeypatch):
    """(the manager 10 Dec 13:26) Build.snapshot / restore with POE2_SEARCH_CARRY=0 (a gate arm): carried() isn't saved,
    so the snapshot keeps the virtual fields itself, and the restore puts them back after its loadXml."""
    from builder.search import state

    monkeypatch.setattr(state, "CARRY", False)
    build = made(class_name, ascendancy)
    before = inner._virtual_state(build)
    build.equipped, build.score, build.stats, build.extra_stats = {}, 1.0, {}, {}
    build.recovery_sources, build.character_runes, build.snapshot_state = {}, {}, None
    snap = build.snapshot()
    assert "carried" not in snap and snap["virtual"] == before

    def stop():
        raise Reached("after_load")
    build.after_load = [stop]
    with pytest.raises(Reached):  # (stopped at its hooks, after the loadXml and the put-back)
        build.restore({**snap, "config": None})
    facts = build.call("facts")
    assert (facts["className"], facts["ascendClassName"]) == (class_name, ascendancy)
    assert inner._virtual_state(build) == before
