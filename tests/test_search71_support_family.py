"""(SEARCH71; RESEARCH102 R102-17) Never two supports of one family on a skill: Gems.family_clashes / family_guard, and
the real game data's Bounty family."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from builder.search.gems import Gems

FAM = {"Bounty I": ["Bounty"], "Life Bounty": ["Bounty"], "Mana Bounty": ["Bounty"], "Concentrated Area": ["Conc"],
       "Runeforged Blades": None}
VALUE = {"Bounty I": 0.1, "Life Bounty": 0.3, "Concentrated Area": 0.2, "Mana Bounty": 0.05}


def make(supports, required=()):
    state = {"groups": [{"index": 1, "main": True, "gems": [{"name": "Spark", "support": False}]
                         + [{"name": n, "support": True} for n in supports]}]}

    class FakeBuild:
        score = property(lambda self: sum(VALUE.get(g["name"], 0) for grp in state["groups"] for g in grp["gems"]))

        def groups(self):
            return state["groups"]

        def snapshot(self):
            return [dict(g, gems=list(g["gems"])) for g in state["groups"]]

        def restore(self, snap):
            state.update(groups=snap)

    def commit(index, names, group=None):
        state["groups"] = [dict(g, gems=[x for x in g["gems"] if x["name"] in names]) for g in state["groups"]]

    g = SimpleNamespace(build=FakeBuild(), ctx=SimpleNamespace(gems={n: {"families": f} for n, f in FAM.items()}),
                        required_supports=set(required), commit=commit)
    g.families = lambda n: Gems.families(g, n)
    g.family_clashes = lambda grp: Gems.family_clashes(g, grp)
    return g, state


def held(state):
    return [x["name"] for x in state["groups"][0]["gems"] if x["support"]]


def test_two_bounties_keep_the_better_one():
    g, state = make(["Bounty I", "Concentrated Area", "Life Bounty"])
    assert Gems.family_clashes(g, state["groups"][0]) == [("Bounty I", "Life Bounty", "Bounty")]
    notes = Gems.family_guard(g)
    assert held(state) == ["Concentrated Area", "Life Bounty"] and "Bounty family" in notes[0]


def test_three_of_a_family_and_a_required_one():
    g, state = make(["Bounty I", "Life Bounty", "Mana Bounty"], required=["Bounty I"])
    Gems.family_guard(g)
    assert held(state) == ["Bounty I"]


def test_no_clash_no_change_and_no_family_is_its_own():
    g, state = make(["Concentrated Area", "Runeforged Blades", "Bounty I"])
    assert Gems.family_guard(g) == [] and len(held(state)) == 3


def test_the_game_data_puts_the_five_bounties_in_one_family():
    path = next(Path("data").glob("pob-*/gems.json"), None)
    if path is None:
        return
    items = list(json.loads(path.read_text(encoding="utf-8")).values())[0]
    fam = {g["name"]: g.get("families") for g in items if g.get("support")}
    assert all(fam[n] == ["Bounty"] for n in ("Bounty I", "Bounty II", "Charm Bounty", "Life Bounty", "Mana Bounty"))
