"""SEARCHB46 row 3: a granted skill the build also holds as a written group counts once, in the search too (THE USER's build
delivered 139,088 and read 136,375 from its own code: Herald of Chayula counted twice)."""
from types import SimpleNamespace

from builder.search import inner

HERALD, SUPPORT = ("Herald of Chayula", "HeraldOfChayulaPlayer", False), ("Bounty", "B", True)


def group(index, gems, item=False, full=False, enabled=True):
    return {"index": index, "fromItem": item, "fullDPS": full, "enabled": enabled, "main": False,
            "gems": [{"name": n, "skillId": i, "support": sup, "enabled": True} for n, i, sup in gems]}


class Build:
    def __init__(self, groups, gems=()):
        self.rows, self.ctx = groups, SimpleNamespace(gems={g: {"grantedEffectId": g} for g in gems}, all_gems={"x": {}})
        self.objective = SimpleNamespace(full=True)

    def call(self, method, **_):
        assert method == "groups"
        return {"groups": self.rows, "mainSocketGroup": 99}

    def groups(self):
        return self.rows

    def set_group(self, index, **kw):
        kw.pop("main", None)
        next(g for g in self.rows if g["index"] == index).update(kw)


def search(build):
    made = SimpleNamespace(build=build, seed_notes=[], granted_failed={})
    made.fold_twins = lambda: inner.Search.fold_twins(made)
    return made


def pair():
    # the state of THE USER's build: group 2 written by the import with its supports, group 14 made by PoB for the node
    return [group(2, [HERALD, SUPPORT], full=True), group(14, [HERALD], item=True)]


def test_the_copy_pob_made_again_is_switched_off_and_said_once():
    build = Build(pair())
    made = search(build)
    assert inner.Search.fold_twins(made) is True
    assert build.rows[1]["enabled"] is False and build.rows[1]["fullDPS"] is False
    assert build.rows[0]["enabled"] and build.rows[0]["fullDPS"]
    assert inner.Search.fold_twins(made) is False  # nothing left to fold
    # the ascendancy step left the node and took it again: PoB's new group is on
    build.rows[1].update(enabled=True)
    assert inner.Search.fold_twins(made) is True
    assert len(made.seed_notes) == 1 and "group 14 switched off" in made.seed_notes[0]


def test_a_granted_copy_never_joins_full_dps_beside_the_builds_own(monkeypatch):
    build = Build(pair())
    monkeypatch.setattr(inner, "granted_state", lambda s: ())
    monkeypatch.setattr(inner, "pressed_group", lambda *a: (_ for _ in ()).throw(AssertionError("the copy was offered")))
    assert inner.Search.include_granted(search(build)) is False
    assert build.rows[1]["fullDPS"] is False and build.rows[1]["enabled"] is False


def test_a_second_skill_of_the_players_own_stays():
    build = Build(pair(), gems=["HeraldOfChayulaPlayer"])  # (a skill the player can socket is a second one)
    assert inner.Search.fold_twins(search(build)) is False
    assert build.rows[1]["enabled"]
