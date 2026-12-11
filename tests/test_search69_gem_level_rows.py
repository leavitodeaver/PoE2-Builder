"""SEARCH69 (COV78's bt01 F3 via the manager 9 Dec 05:37): every player skill gem left under level 20 gets a 'Gem level'
row naming what holds it (bt01: Tamed Companion 7 and Cast on Dodge 12 on Dex 50, with no word why). Pure."""
from builder.search.gems import Gems


def _levels(dex_per_level):
    return [{"level": n, "levelRequirement": 0 if n < 20 else 90, "str": 0, "dex": dex_per_level * n, "int": 0}
            for n in range(1, 21)]


class FakeBuild:
    stats = {"Str": 250, "Dex": 50, "Int": 171}

    def groups(self):
        return [
            {"index": 1, "fromItem": False, "gems": [
                {"name": "Tamed Companion", "level": 7, "support": False},
                {"name": "Minion Instability", "level": 1, "support": True}]},
            {"index": 2, "fromItem": False, "gems": [{"name": "Contagion", "level": 20, "support": False}]},
            {"index": 3, "fromItem": True, "gems": [{"name": "Life Remnants", "level": 11, "support": False}]},
            {"index": 4, "fromItem": False, "gems": [{"name": "Cast on Dodge", "level": 5, "support": False}]},
        ]


def _gems():
    g = object.__new__(Gems)
    g.build = FakeBuild()
    g.ctx = type("Ctx", (), {"gems": {"Tamed Companion": {}, "Contagion": {}, "Cast on Dodge": {}}, "level": 90})()
    g.relevel_notes = []
    g._requirements = {"Tamed Companion": _levels(7), "Cast on Dodge": _levels(4), "Contagion": _levels(1)}
    return g


def test_each_gem_under_20_says_what_holds_it():
    rows = _gems().level_rows()
    assert rows == [
        "Tamed Companion at level 7: level 8 needs Dex 56 (the build has 50)",
        "Cast on Dodge at level 5 (it could be used at 12): the relevel step kept the lower level (a higher one cost "
        "more than it gave, or wasn't paid for)",
    ]
