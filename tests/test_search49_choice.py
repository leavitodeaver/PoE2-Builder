"""SEARCH49 (MECHC75's banned-arm low settle, POE2T0562-0566): the play choice's two faults that held a Titan's banned
arm on Earthquake's Impact set (51,262) where its Aftershock set rests at 214,151 under the same ban.
(1) Search.final_choices vetoed a 4x better stat set for a soft floor sliver (Physical max hit 0.1226 -> 0.1240): soft
floors are now the choice key's alone; a worse game limit is still put back; POE2_SEARCH_FINAL_SOFT_VETO=1 restores it.
(2) Gems._choose_active_skill scored each option after ONE settle, on what the option before it left behind: each option
is now settled to rest, up to choice_settles rounds (inner.DISTANCE_SETTLES where the choice is final)."""
from types import SimpleNamespace

from builder.search import inner
from builder.search.gems import Gems
from builder.search.inner import Search


def _final_stand_in(after):
    state = {"stats": {"k": (True, -9.07, 7.11), "d": [("Physical max hit", 0.1226, False), ("Dex requirement", 0.07, True)]}}
    restored = []

    class Build:
        objective = SimpleNamespace(choice_key=lambda s: s["k"], deficits=lambda s: s["d"])
        stats = property(lambda self: state["stats"])

        def snapshot(self):
            return dict(state["stats"])

        def restore(self, snap):
            restored.append(snap)
            state["stats"] = snap

    def choose():
        state["stats"] = after
    search = SimpleNamespace(build=Build(), conditions=SimpleNamespace(distance=None), assumptions=None,
                             gems=SimpleNamespace(choose_active_skill=choose, plain_state=lambda o: Gems.plain_state(o)),
                             choose_distance=lambda: False, weigh_life=lambda: None, weigh_uptimes=lambda: None)
    return search, restored


AFTERSHOCK = {"k": (True, -9.07, 8.54), "d": [("Physical max hit", 0.1240, False), ("Dex requirement", 0.07, True)]}


def test_a_soft_floor_sliver_no_longer_vetoes_a_much_better_set(monkeypatch):
    monkeypatch.setattr(inner, "FINAL_SOFT_VETO", False)
    search, restored = _final_stand_in(AFTERSHOCK)
    assert Search.final_choices(search) is True and not restored


def test_the_old_soft_veto_is_behind_its_switch(monkeypatch):
    monkeypatch.setattr(inner, "FINAL_SOFT_VETO", True)
    search, restored = _final_stand_in(AFTERSHOCK)
    assert Search.final_choices(search) is False and restored


def test_a_worse_game_limit_is_still_put_back(monkeypatch):
    monkeypatch.setattr(inner, "FINAL_SOFT_VETO", False)
    worse = {"k": (True, -9.07, 8.54), "d": [("Physical max hit", 0.12, False), ("Dex requirement", 0.5, True)]}
    search, restored = _final_stand_in(worse)
    assert Search.final_choices(search) is False and restored


def _choice_stand_in(choice_settles):
    """Two stat sets; an option's key reads a round behind: right after a switch its first settle still carries the
    other set's state (set 2 reads 1.84 instead of 8.54), its second settle reaches its own rest."""
    group = {"index": 2, "mainActiveSkill": 1,
             "skills": [{"name": "Earthquake", "parts": [], "statSets": ["Impact", "Aftershock"], "statSet": 1}]}
    rest = {1: 7.16, 2: 8.54}
    stale = {1: 7.11, 2: 1.84}
    world = {"set": 1, "settles": 0, "calls": []}

    def set_group(**kw):
        if kw.get("statSet") != world["set"]:
            world["settles"] = 0
        world["set"] = kw.get("statSet")
        group["skills"][0]["statSet"] = world["set"]

    def settle():
        world["settles"] += 1
        world["calls"].append(world["set"])
        return world["settles"] < 2  # (changed on the first settle after a switch, at rest after the second)

    def key(_stats):
        return (True, -9.07, rest[world["set"]] if world["settles"] >= 2 else stale[world["set"]])
    build = SimpleNamespace(main_group=lambda: group, set_group=set_group, stats={"TotalDPS": 1.0},
                            objective=SimpleNamespace(full=False, choice_key=key))
    gems = SimpleNamespace(build=build, assumptions=None, conditions=None, settle=settle, choice_settles=choice_settles,
                           active_options=Gems.active_options, on_no_damage_set=Gems.on_no_damage_set,
                           _infused_in_scored_state=lambda *a: None)
    return gems, world


def test_each_option_is_settled_to_rest_where_the_choice_is_final():
    gems, world = _choice_stand_in(inner.DISTANCE_SETTLES)
    Gems._choose_active_skill(gems)
    assert world["set"] == 2  # (set 2's own rest 8.54 beats set 1's 7.16)


def test_mid_search_one_settle_as_before():
    gems, world = _choice_stand_in(1)
    world["settles"] = 5  # (set 1 at rest when the choice starts)
    Gems._choose_active_skill(gems)
    assert world["set"] == 1  # (one settle: set 2 read stale, 1.84: today's mid-search behaviour, unchanged)
    assert world["calls"].count(2) == 1
