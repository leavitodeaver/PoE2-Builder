"""(PARSE10) Assumptions.unset_unwanted_full: a group apply() switched into Full DPS goes back out once no model wants it;
never the main group, never a flag the loaded build set, never another group that took the index."""
from builder.search import assumptions


class FakeBuild:
    def __init__(self, groups, main=1):
        self._groups, self.main, self.calls = groups, main, []

    def groups(self):
        return self._groups

    def main_group(self):
        return next((g for g in self._groups if g["index"] == self.main), None)

    def set_group(self, index, fullDPS):
        self.calls.append((index, fullDPS))
        next(g for g in self._groups if g["index"] == index)["fullDPS"] = fullDPS


def group(index, name, full=True):
    return {"index": index, "fullDPS": full, "gems": [{"name": name}]}


def make(groups, full_set, main=1):
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = FakeBuild(groups, main)
    a.full_set = dict(full_set)
    return a


def test_a_group_no_model_wants_goes_back_out():
    a = make([group(1, "Boneshatter"), group(3, "Geyser")], {3: ("Geyser",)})
    assert a.unset_unwanted_full({}) is True
    assert a.build.calls == [(3, False)] and a.full_set == {}


def test_wanted_main_loaded_and_moved_groups_stay():
    # wanted: kept and remembered
    a = make([group(1, "Boneshatter"), group(3, "Geyser")], {3: ("Geyser",)})
    assert a.unset_unwanted_full({3: None}) is False and a.full_set == {3: ("Geyser",)}
    # the main group (flagged by apply() when extra groups existed) stays in Full DPS
    a = make([group(1, "Boneshatter"), group(3, "Geyser")], {1: ("Boneshatter",)})
    assert a.unset_unwanted_full({}) is False and a.build.calls == []
    # another group took the index: left alone, the record dropped
    a = make([group(1, "Boneshatter"), group(3, "Raise Shield")], {3: ("Geyser",)})
    assert a.unset_unwanted_full({}) is False and a.build.calls == [] and a.full_set == {}
    # a group the loaded build flagged (never in full_set) stays
    a = make([group(1, "Boneshatter"), group(3, "Geyser")], {})
    assert a.unset_unwanted_full({}) is False and a.build.calls == []
