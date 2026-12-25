"""(SEARCH72; BUILDTEST3's bt14 via the manager 10 Dec 03:16) The side fill never touches a group PoB made itself (no gem
grants its skill: "On Kill Monster Explosion"), and a PoB error in one group's fill ends that group's fill only."""
from __future__ import annotations

from types import SimpleNamespace

from builder.pob.engine import PobError
from builder.search import gems as gems_module
from builder.search.gems import Gems

KNOWN = {"Withering Presence": {"name": "Withering Presence"}, "Despair": {"name": "Despair"}}


def group(index, name, main=False, label="", support=False):
    return {"index": index, "enabled": True, "main": main, "label": label,
            "gems": [{"name": name, "support": support}], "skills": []}


def fake(groups, all_gems=KNOWN):
    g = SimpleNamespace(build=SimpleNamespace(groups=lambda: groups), ctx=SimpleNamespace(all_gems=all_gems),
                        filled_granted_groups=lambda: [])
    g.settable_group = lambda grp: Gems.settable_group(g, grp)
    return g


def test_a_group_pob_made_itself_is_no_side_group():
    groups = [group(1, "Spark", main=True), group(2, "Withering Presence"),
              group(3, "On Kill Monster Explosion"), group(4, "Despair")]
    assert [x["index"] for x in Gems.side_groups(fake(groups))] == [2, 4]


def test_a_known_skill_id_is_enough():
    groups = [group(2, "Renamed Skill")]
    groups[0]["gems"][0]["skillId"] = "WitherPresence"
    g = fake(groups, all_gems={})
    g.ctx.gems_by_skill_id = {"WitherPresence": {"name": "Withering Presence"}}
    assert [x["index"] for x in Gems.side_groups(g)] == [2]


def test_a_stand_in_with_no_gem_data_keeps_every_group():
    assert len(Gems.side_groups(fake([group(2, "Anything")], all_gems={}))) == 1


def test_the_real_data_knows_no_gem_on_kill_monster_explosion():
    from builder.search.context import Context  # (the game data: every gem PoB knows, by name and alias)

    ctx = Context.__new__(Context)
    from builder.data import GameData
    ctx.data = GameData()
    assert "On Kill Monster Explosion" not in ctx.all_gems and "Withering Presence" in ctx.all_gems


def test_a_pob_error_ends_that_groups_fill_only(monkeypatch):
    state = {"groups": [group(2, "Despair"), group(3, "Withering Presence")], "restored": 0}
    build = SimpleNamespace(groups=lambda: state["groups"], score=1.0, snapshot=lambda: "snap",
                            restore=lambda snap: state.__setitem__("restored", state["restored"] + 1))
    filled = []

    def sockets(index, meta, kind, entry, deadline):
        if index == 2:
            raise PobError("setGroup: bridge.lua:5703: unknown gem On Kill Monster Explosion\nstack traceback:\n"
                           "bridge.lua:100: in dispatcher")
        filled.append(index)
        return True

    g = SimpleNamespace(build=build, fill_log={}, fill_targets=lambda side=None: [(False, 2, "side"), (False, 3, "side")],
                        supports_group=lambda groups, meta, index: next(x for x in groups if x["index"] == index),
                        _fill_dead=lambda *a: False, _fill_without_each=lambda *a: False, _fill_sockets=sockets)
    assert Gems.fill_open(g, deadline=1e18, kinds=("side",)) is True
    assert filled == [3] and state["restored"] == 1
    entry = g.fill_log[(2, ("Despair",))]
    assert entry["error"] == "setGroup: bridge.lua:5703: unknown gem On Kill Monster Explosion"


def test_the_error_line_is_the_bridges_message():
    assert gems_module.pob_error_line(PobError("x\nboom: error in y\nlast")) == "boom: error in y"
    assert gems_module.pob_error_line(PobError("plain")) == "plain"
