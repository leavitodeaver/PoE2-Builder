"""(UI2) Supports pinned to one skill (request.skill_supports): builder/search/pins.py on a fake build (no PoB), the
request's validation and compile_request's end check."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from builder.request.schema import BuildRequest
from builder.search import pins

SUPPORTS = {"Pierce", "Fork", "Chain", "Controlled Destruction", "Elemental Focus", "Spell Echo", "Faster Casting"}


class FakeBuild:
    """Groups as `groups()` reads them; set_group runs through pins.guard like state.Build.set_group."""

    def __init__(self, request: BuildRequest, groups: list[list[str]]) -> None:
        gems = {n: {"name": n, "support": n in SUPPORTS} for g in groups for n in g} | {
            n: {"name": n, "support": True} for n in SUPPORTS}
        self.ctx = SimpleNamespace(request=request, any_gems=gems)
        self._groups = [list(g) for g in groups]
        self.writes = 0

    def groups(self) -> list[dict]:
        return [{"index": i + 1, "gems": [{"name": n, "support": n in SUPPORTS, "level": 20, "quality": 20} for n in g]}
                for i, g in enumerate(self._groups)]

    def set_group(self, **kwargs) -> dict:
        kwargs = pins.guard(self, kwargs)
        names = [g["name"] for g in kwargs["gems"]]
        if kwargs.get("index") is None:
            self._groups.append(names)
        else:
            self._groups[kwargs["index"] - 1] = names
        self.writes += 1
        return {}


class FakeGems:
    def __init__(self, build: FakeBuild, offered: dict[str, set[str]]) -> None:
        self.build, self.ctx, self.offered = build, build.ctx, offered

    def candidates(self, index: int, groups: list[dict]) -> list[str]:
        skill = groups[index - 1]["gems"][0]["name"]
        return sorted(self.offered.get(skill, set()))

    @staticmethod
    def gem_list(names: list[str], current=None) -> list[dict]:
        return [{"name": n} for n in names]


def request(**pinned) -> BuildRequest:
    return BuildRequest(main_skill="Spark", require={"skills": ["Arc"]},
                        skill_supports=[{"skill": s, "supports": v} for s, v in pinned.items()])


def test_no_pins_changes_nothing():
    build = FakeBuild(BuildRequest(main_skill="Spark"), [["Spark", "Pierce"]])
    kwargs = {"index": 1, "gems": [{"name": "Spark"}]}
    assert pins.guard(build, kwargs) is kwargs
    assert pins.place(FakeGems(build, {})) == []


def test_place_puts_each_pin_in_its_own_skill():
    build = FakeBuild(request(Arc=["Chain"], Spark=["Pierce"]), [["Spark", "Fork"], ["Arc"]])
    problems = pins.place(FakeGems(build, {"Spark": {"Pierce", "Fork"}, "Arc": {"Chain", "Pierce"}}))
    assert problems == []
    assert build._groups == [["Spark", "Fork", "Pierce"], ["Arc", "Chain"]]


def test_place_makes_room_and_reports_a_misfit():
    full = ["Spark", "Fork", "Controlled Destruction", "Elemental Focus", "Spell Echo", "Faster Casting"]
    build = FakeBuild(request(Spark=["Pierce", "Chain"]), [full, ["Arc"]])
    problems = pins.place(FakeGems(build, {"Spark": {"Pierce"}}))
    assert build._groups[0] == full[:-1] + ["Pierce"]  # the last unpinned support made room
    assert len(problems) == 1 and "Chain" in problems[0] and "Spark" in problems[0]


def test_guard_never_drops_or_moves_a_pin():
    build = FakeBuild(request(Arc=["Chain"]), [["Spark", "Chain"], ["Arc"]])
    pins.place(FakeGems(build, {"Arc": {"Chain"}, "Spark": {"Chain"}}))
    assert build._groups[1] == ["Arc", "Chain"]
    # a round rewrites Arc's group without the pin: it comes back
    build.set_group(index=2, gems=[{"name": "Arc"}, {"name": "Pierce"}])
    assert build._groups[1] == ["Arc", "Pierce", "Chain"]
    # a full group: the pin stays, the round's last unpinned support goes
    five = ["Pierce", "Fork", "Controlled Destruction", "Elemental Focus", "Spell Echo"]
    build.set_group(index=2, gems=[{"name": n} for n in ["Arc", *five]])
    assert build._groups[1] == ["Arc", *five[:4], "Chain"]
    # Spark's own Chain is not pinned: the guard leaves Spark's group alone
    build.set_group(index=1, gems=[{"name": "Spark"}])
    assert build._groups[0] == ["Spark"]
    # a donor never offers a pinned support away
    assert pins.pinned_in(build.ctx, build.groups()[1]) == {"Chain"}
    assert pins.pinned_in(build.ctx, build.groups()[0]) == set()


def test_guard_refills_a_recreated_group():
    build = FakeBuild(request(Arc=["Chain"]), [["Spark"], ["Arc"]])
    pins.place(FakeGems(build, {"Arc": {"Chain"}}))
    build._groups.pop()  # the group is gone; a later step sets Arc up again as a new group
    build.set_group(gems=[{"name": "Arc"}])
    assert build._groups[-1] == ["Arc", "Chain"]


def test_request_validation():
    with pytest.raises(ValidationError, match="pinned to Arc, which isn't a required skill"):  # (MAINRULE5, FIX FOR TRAIN188 (f): MAINRULE2's one list, THE USER 19 Dec: no main skill to name)
        BuildRequest(skill_supports=[{"skill": "Arc", "supports": ["Chain"]}])
    with pytest.raises(ValidationError, match="holds 5"):
        BuildRequest(main_skill="Arc", skill_supports=[{"skill": "Arc", "supports": list("abcdef")}])
    with pytest.raises(ValidationError, match="pinned to Arc and forbidden"):
        BuildRequest(main_skill="Arc", forbid={"supports": ["Chain"]},
                     skill_supports=[{"skill": "Arc", "supports": ["Chain"]}])
    assert BuildRequest().skill_supports == []  # old requests: no field, today's behaviour


def test_end_check_reads_the_skills_own_group():
    from builder.data import GameData
    from builder.request.constraints import compile_request

    data = GameData()
    skill = data.active_skills[0]
    support = data.supports[0]
    compiled = compile_request(BuildRequest(main_skill=skill, skill_supports=[{"skill": skill, "supports": [support]}]), data)
    gem = lambda name, sup: {"name": name, "support": sup, "enabled": True}
    elsewhere = {"skillGroups": [{"enabled": True, "gems": [gem(skill, False)]},
                                 {"enabled": True, "gems": [gem("Other", False), gem(support, True)]}]}
    inside = {"skillGroups": [{"enabled": True, "gems": [gem(skill, False), gem(support, True)]}]}
    def pick(facts: dict):
        for check in compiled.checks:
            try:
                result = check(facts)
            except KeyError:  # another check reading facts this fake leaves out
                continue
            if result.label == f"Supports pinned to {skill}":
                return result
        raise AssertionError("no pinned-supports check")

    assert not pick(elsewhere).ok
    assert pick(inside).ok
