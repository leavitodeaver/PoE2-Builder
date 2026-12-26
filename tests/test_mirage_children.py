"""(TRAIN195, AUDIT112's A67-670, an OVERCOUNT) What a Mirage's attack makes comes only while the Mirage is up and uses it. The
group's first skill is the meta, so child_entry_cuts never saw Escape Shot as the maker: its Ice Fragments kept PoB's nonstop
0.9 uses a second (132 DPS for 33 real, POE2T37538 / 38713). Pure: stand-ins, no PoB."""
from __future__ import annotations

from types import MethodType, SimpleNamespace

import pytest

from builder.search import assumptions, models

FRAGMENTS = models.ICE_TIPPED_FRAGMENT


class Build:
    """Main group 1 (an attack) and group 2: a Mirage meta, its spawn skill, the socketed attack and what that makes."""

    def __init__(self, meta: str, attack: str, child: str, scales: dict[str, float] | None = None) -> None:
        self.objective = SimpleNamespace(press_scales=scales or {}, entry_scales={})
        self.ward_sustain, self.ctx = {}, SimpleNamespace(request=SimpleNamespace(boss=None))
        self.list = [{"index": 1, "enabled": True, "fullDPS": True, "main": True, "skills": [{"name": "Lightning Arrow"}], "gems": []},
                     {"index": 2, "enabled": True, "fullDPS": True, "gems": [],
                      "skills": [{"name": meta}, {"name": meta}, {"name": attack}, {"name": child}]}]
        self.rows = {1: {}, 2: {}, 3: {"speed": 0.5, "TotalDPS": 20.0}, 4: {"speed": 0.9, "TotalDPS": 132.0}}

    def groups(self):
        return self.list

    def call(self, what, **kw):
        if what == "useRates":
            return {"rates": [dict(self.rows[kw["actives"][0]])]}
        if what == "setRates":
            return {"sets": [{"label": FRAGMENTS, "ProjectileCount": 12, "AreaOfEffectRadius": 20 if kw["active"] == 4 else 24}]}
        return {"activeSkills": {"skills": []}, "groups": {"mainSocketGroup": 1}, "stats": {"SkillDPS": []}}[what]


def cut(build: Build, ups: dict[int, float] | None):
    got: dict[str, float] = {}
    me = SimpleNamespace(build=build, mirage_ups=ups, fight_metres=lambda: (0.0, "beside the boss"),
                         cut_entries=lambda c, side=False: got.update(c))
    me.fragment_child_cut = MethodType(assumptions.Assumptions.fragment_child_cut, me)
    return got, assumptions.Assumptions.child_entry_cuts(me, None)


@pytest.mark.parametrize("meta", ["Mirage Deadeye", "Projected Mirage"])
def test_a_mirages_ice_fragments_come_at_its_own_shots(meta):
    got, notes = cut(Build(meta, models.ESCAPE_SHOT, FRAGMENTS), {2: 0.47})
    assert got[FRAGMENTS] == pytest.approx(132.0 * (1 - 0.5 * 0.47 / 0.9))  # (one group a use, all of them reach)
    assert "the share of time its Mirage is up, 0.47" in notes[0]["value"]


def test_your_own_press_of_the_same_attack_doesnt_rate_the_mirages():
    got, _ = cut(Build("Mirage Deadeye", models.ESCAPE_SHOT, FRAGMENTS, {models.ESCAPE_SHOT: 0.0}), {2: 0.47})
    assert got[FRAGMENTS] == pytest.approx(132.0 * (1 - 0.5 * 0.47 / 0.9))


def test_any_other_child_is_held_to_the_time_the_mirage_is_up():
    got, notes = cut(Build("Mirage Deadeye", "Rain of Arrows", "Its Child"), {2: 0.4})
    assert got == {"Its Child": pytest.approx(132.0 * 0.6)} and "a Mirage uses Rain of Arrows, up 40%" in notes[0]["value"]


def test_a_second_mirage_that_never_comes_makes_nothing():
    assert cut(Build("Projected Mirage", "Rain of Arrows", "Its Child"), {2: 0.0})[0] == {"Its Child": pytest.approx(132.0)}


def test_the_switch_and_an_unread_share_leave_the_entry(monkeypatch):
    assert cut(Build("Mirage Deadeye", models.ESCAPE_SHOT, FRAGMENTS), {})[0] == {}
    monkeypatch.setattr(assumptions, "MIRAGE_CHILDREN", False)
    assert cut(Build("Mirage Deadeye", models.ESCAPE_SHOT, FRAGMENTS), {2: 0.47})[0] == {}


def test_the_mirage_model_gives_its_share_for_its_socket_group():
    main = models.Skill("Lightning Arrow", group=1, attack=True)
    eye, rain = models.Skill("Mirage Deadeye", group=2), models.Skill("Rain of Arrows", group=2, attack=True)
    ups: dict[int, float] = {}
    mods, _, groups = models.mirage_model([main, eye, rain], main, {"Mirage Deadeye": (20, 0)}, ups=ups)
    assert groups == {2} and ups == {2: pytest.approx(0.5)}
    assert next(m for m in mods if m.get("group") == 2)["scale"] == pytest.approx(100 * (ups[2] - 1))
