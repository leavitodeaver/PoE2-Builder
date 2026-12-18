"""(ITEMS25, the manager 17 Dec 08:20, row 2) The ascendancy round counts what Prospero's Blade ENABLES: the coins.

Its own lines score ~nothing ("Unlocks: Soul Contracts / Unique Bosses drop Prospero's Coins / You can equip up to 2
Prospero's Coins"); the coins it allows took Spark's Full DPS 23.7 -> 36.1 (ITEMS24, POE2T31654). A what-if can't see
coins (the Gear tail chooses them), so:
- the best allocation holding the node is tried for real with the coin round run (Tree.coin_trial), kept only if better;
- while coins are worn, an allocation without the node is charged their gain (PoB's custom lines stay on in its what-if
  and real try until the coin round takes them off: before, dropping the node looked free, an OVERCOUNT).
Pure: tests/test_ggg3_ascendancy_spend.py's stand-in build, with coins worn as PoB custom lines (on whatever is held)."""
from types import SimpleNamespace

from builder.search.tree import Tree

COIN = ("Unlocks: Soul Contracts\nUnique Bosses drop Prospero's Coins when slain\n"
        "You can equip up to 2 Prospero's Coins")  # (the 1.0 tree's node 1053, one stat string)
ASC = {1: [5, 9], 5: [1], 9: [1]}
KINDS = {5: "Notable", 9: "Notable"}


class _Build:
    def __init__(self, alloc, value, whatif, coins=()):
        self.alloc, self.value_of, self.whatif = set(alloc), value, whatif
        self.coins = [dict(c) for c in coins]
        self.locked_slots: set[str] = set()
        self.score = self.value()

    def worn(self):  # (custom lines: on whatever the tree holds, until the coin round changes them)
        return sum(c["gain"] for c in self.coins)

    def value(self):
        return sum(self.value_of.get(i, 0.0) for i in self.alloc) + self.worn()

    def resolve(self):
        self.score = self.value()

    def call(self, method, **_):
        if method == "conqueredNodes":
            return {"nodes": []}
        return {"ascendClassName": "Assassin", "className": "Shadow",
                "passives": [{"id": i} for i in sorted(self.alloc | {1})]}

    def node_deltas(self, cases):
        return [(sum(self.whatif.get(i, 0.0) for i in (self.alloc - set(c["remove"])) | set(c["add"])) + self.worn(), {})
                for c in cases]

    def allocate(self, remove=(), add=()):
        self.alloc -= set(remove)
        self.alloc |= {i for i in add if i != 1}
        self.score = self.value()

    def snapshot(self):
        return (set(self.alloc), self.score, [dict(c) for c in self.coins])

    def restore(self, snap):
        self.alloc, self.score, self.coins = set(snap[0]), snap[1], [dict(c) for c in snap[2]]

    def worse(self, before):
        return self.score < before - 1e-9


def _tree(build, allocations, coin_gain=None):
    tree = Tree.__new__(Tree)
    nodes = {i: {"linked": ASC.get(i, []), "stats": [COIN] if i == 9 else [], "ascendancy": "Assassin",
                 "type": KINDS.get(i, "Normal")} for i in ASC}
    nodes[1]["type"] = "AscendClassStart"
    nodes[100] = {"linked": [], "stats": []}
    tree.build, tree.round, tree.candidates = build, 0, {}
    tree.ctx = SimpleNamespace(nodes=nodes, ascendancy_graph=lambda name: (1, ASC), forbidden_nodes=lambda *a: set(),
                               data=SimpleNamespace(tree={"classes": [{"name": "Shadow", "startNode": 100}]}))
    tree.required_names, tree.relevant_skill, tree.fill_granted, tree.enforce = set(), None, None, None
    tree.class_name, tree.ascendancy = None, None
    tree.resolve = build.resolve
    tree.narrowed_allocations = lambda *args: [list(a) for a in allocations]
    tree.calls = []
    if coin_gain is not None:
        def coin_round(deadline):  # (coins.coin_round's contract: coins worn while the node is held, else off)
            tree.calls.append(deadline)
            build.coins = [{"mod": {"id": "c"}, "lines": ["x"], "gain": coin_gain}] if 9 in build.alloc else []
            build.score = build.value()
            return True
        tree.coin_round = coin_round
    return tree


def test_the_coin_node_is_tried_with_its_coins_and_kept_when_they_pay():
    build = _Build({5}, {5: 4.0, 9: 0.5}, {5: 4.0, 9: 0.5})
    tree = _tree(build, [[5], [9]], coin_gain=6.0)
    assert tree.ascendancy_round(None)
    assert build.alloc == {9} and build.score == 6.5 and len(build.coins) == 1 and len(tree.calls) == 1


def test_a_coin_trial_that_loses_gives_everything_back():
    build = _Build({5}, {5: 4.0, 9: 0.5}, {5: 4.0, 9: 0.5})
    tree = _tree(build, [[5], [9]], coin_gain=1.0)
    assert not tree.ascendancy_round(None)
    assert build.alloc == {5} and build.score == 4.0 and build.coins == [] and len(tree.calls) == 1


def test_without_the_coin_hook_the_round_is_as_before():
    build = _Build({5}, {5: 4.0, 9: 0.5}, {5: 4.0, 9: 0.5})
    tree = _tree(build, [[5], [9]])  # (the class default: no coin round, e.g. a budget cap)
    assert Tree.coin_round is None
    assert not tree.ascendancy_round(None)
    assert build.alloc == {5}


def test_worn_coins_are_charged_to_an_allocation_without_the_node():
    """The build holds the node with coins worth 6 on; notable 5 alone scores 4 (its what-if 4 + the coins still on = 10,
    above the held 6.5): it must not win, the coins come off with the node."""
    coins = [{"mod": {"id": "c"}, "lines": ["x"], "gain": 6.0}]
    build = _Build({9}, {5: 4.0, 9: 0.5}, {5: 4.0, 9: 0.5}, coins)
    tree = _tree(build, [[5], [9]], coin_gain=6.0)
    assert not tree.ascendancy_round(None)
    assert build.alloc == {9} and build.coins == coins
    # (the coins worth less than the swap: it still goes)
    build = _Build({9}, {5: 4.0, 9: 0.5}, {5: 4.0, 9: 0.5}, [{"mod": {"id": "c"}, "lines": ["x"], "gain": 1.0}])
    tree = _tree(build, [[5], [9]], coin_gain=1.0)
    assert tree.ascendancy_round(None)
    assert build.alloc == {5}


def test_the_coin_line_is_read_from_the_1_0_tree_text():
    from builder.search.tree import COIN_SLOTS_LINE

    assert COIN_SLOTS_LINE.search(COIN) and not COIN_SLOTS_LINE.search("Grants Skill: Bloodstalker")


# Row 1 (POE2T31655-31657: "Prospero's Blade required but never allocated"). It WAS allocated (POE2T31659: the delivered
# build's facts hold it); the coin gate read the bridge's allocatedNodes, which leaves ascendancy nodes out on purpose
# (the tree search's removable list), so it never saw the node and no search wore coins.

class _Facts:
    def __init__(self, passives, alloc_nodes):
        self.passives, self.alloc_nodes = passives, alloc_nodes

    def call(self, method, **_):
        if method == "facts":
            return {"passives": self.passives}
        if method == "allocatedNodes":
            return {"nodes": self.alloc_nodes}
        raise AssertionError(method)


def test_the_coin_gate_sees_an_ascendancy_notable_pob_holds():
    from builder.search import coins

    build = _Facts([{"id": 1053, "name": "Prospero's Blade", "ascendancy": "Assassin"},
                    {"id": 5162, "name": "Assassin", "ascendancy": "Assassin", "type": "AscendClassStart"},
                    {"id": 7, "name": "Spell Damage"}],
                   [{"id": 7, "name": "Spell Damage"}])  # (allocatedNodes: main-tree nodes only, as the bridge's)
    names = coins.allocated_names(build)
    assert "Prospero's Blade" in names and "Spell Damage" in names


def test_a_required_ascendancy_notable_is_taken_even_when_it_scores_lower():
    build = _Build({5}, {5: 4.0, 9: 0.5}, {5: 4.0, 9: 0.5})
    tree = _tree(build, [[9]])  # (allocations() keeps only those holding the required node)
    tree.required_names = {"Prospero's Blade"}
    tree.ctx.nodes[9]["name"] = "Prospero's Blade"
    assert tree.ascendancy_round(None)
    assert build.alloc == {9}


def test_a_held_coin_node_gets_its_coins_after_the_round():
    """POE2T31660: the round kept a required Prospero's Blade, but only a whole Gear pass's tail ran the coin round and
    a 240 s search ended without coins: the ascendancy round now runs it when the node is held and no coins are on."""
    build = _Build({9}, {5: 4.0, 9: 0.5}, {5: 4.0, 9: 0.5})
    tree = _tree(build, [[9]], coin_gain=6.0)
    assert tree.coins_for_held_node(None)
    assert len(build.coins) == 1 and len(tree.calls) == 1
    assert not tree.coins_for_held_node(None) and len(tree.calls) == 1  # (coins on: not again)
    build = _Build({5}, {5: 4.0, 9: 0.5}, {5: 4.0, 9: 0.5})
    tree = _tree(build, [[5]], coin_gain=6.0)
    assert not tree.coins_for_held_node(None) and tree.calls == []  # (node not held)


# (the manager 17 Dec 08:38, row 2) A coin line that moves the Mana cost cap ("30% of Damage is taken from Mana before
# Life", chosen by POE2T31661) was scored on the cut held from the last resolve (tree.MANA_BEFORE_LIFE's note): the coin
# round now judges such coins resolved against the best coins without one.

MBL = {"id": "MBL", "kind": "Suffix", "name": "", "group": "g1", "lines": ["30% of Damage is taken from Mana before Life"]}
RES = {"id": "RES", "kind": "Suffix", "name": "", "group": "g2", "lines": ["+12% to all Elemental Resistances"]}
DMG = {"id": "DMG", "kind": "Prefix", "name": "", "group": "g3", "lines": ["10% increased Damage"]}


class _CoinBuild:
    """Held: the MbL line reads +10 on the held cut, -5 once resolved (the cut it starts); RES +3; DMG +2."""
    def __init__(self):
        self.coins, self.resolved, self.score = [], False, 0.0
        self.cost_cap_paid = 1.0

    def value(self):
        lines = [line for c in self.coins for line in c["lines"]]
        mbl = MBL["lines"][0] in lines
        return (3.0 if RES["lines"][0] in lines else 0) + (2.0 if DMG["lines"][0] in lines else 0) + (
            (-5.0 if self.resolved else 10.0) if mbl else 0)

    def set_coins(self, chosen):
        self.coins, self.resolved = [dict(c) for c in chosen], False
        self.score = self.value()
        return self.score

    def resolve(self):
        self.resolved = True
        self.score = self.value()

    def call(self, method, **_):
        if method == "facts":
            return {"passives": [{"name": "Prospero's Blade", "ascendancy": "Assassin"}]}
        if method == "getConfig":
            return {"input": {}}
        raise AssertionError(method)


def _coin_gear(build, resolve=True):
    gear = SimpleNamespace(build=build, ctx=SimpleNamespace(budget=float("inf")), pools=SimpleNamespace(roll=0.5),
                           _coin_shortlist=None)
    gear.resolve = build.resolve if resolve else None
    return gear


def test_a_mana_before_life_coin_is_judged_resolved(monkeypatch):
    from builder.search import coins

    monkeypatch.setattr(coins, "pool", lambda: [MBL, RES, DMG])
    monkeypatch.setattr(coins, "enabled", lambda names: "Prospero's Blade" in names)
    build = _CoinBuild()
    assert coins.coin_round(_coin_gear(build), float("inf"))
    assert sorted(c["mod"]["id"] for c in build.coins) == ["DMG", "RES"]  # (MbL read +10 unresolved: chosen, then lost)
    # without a resolve hook (a stand-in Gear): as before, the held-cut reading
    build = _CoinBuild()
    assert coins.coin_round(_coin_gear(build, resolve=False), float("inf"))
    assert "MBL" in {c["mod"]["id"] for c in build.coins}


def test_cost_cap_lines_follow_the_trees_words():
    from builder.search import coins

    assert coins.moves_cost_cap("30% of Damage is taken from Mana before Life")
    assert coins.moves_cost_cap("20% reduced Mana Regeneration Rate")  # (worse: always)
    assert not coins.moves_cost_cap("20% increased Mana Regeneration Rate", SimpleNamespace(cost_cap_paid=1.0))
    assert coins.moves_cost_cap("20% increased Mana Regeneration Rate", SimpleNamespace(cost_cap_paid=0.5))  # (binding)
    assert not coins.moves_cost_cap("+12% to all Elemental Resistances")
