"""SEARCH62 (MECHB101 via the manager, 4 Dec 17:18): curses whose usable gem level can't curse the level-82 boss
(skill_curses_cannot_apply_to_targets_above_level) are skipped by the search's curse screens with POE2_SEARCH_CURSE_REACH=1
(gems.CURSE_REACH, ON by default since SEARCH63), the exact reach read at PoB's level with the build's +levels, and the play guide says
what the gem level needs. Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import gems as gems_module
from builder.search.gems import (BLASPHEMY, BLASPHEMY_LABEL, Gems, cap_reaches, curse_cap, curse_reach_level)

# Despair's cap per gem level (vendored PoB Data/Skills/act_int.lua DespairPlayer; the game's 26650308 values)
CAPS = {1: 20, 10: 52, 13: 66, 14: 72, 15: 74, 16: 76, 17: 78, 18: 0, 19: 0, 20: 0}


def rows(caps=CAPS, inte=lambda level: 10 + 8 * level, char=lambda level: 4 * level):
    return [{"level": level, "levelRequirement": char(level), "str": 0, "dex": 0, "int": inte(level), "curseCap": cap}
            for level, cap in sorted(caps.items())]


def test_cap_helpers_read_the_gem_data_rows():
    r = rows()
    assert curse_cap(r, 17) == 78 and curse_cap(r, 18) == 0 and curse_cap(r, 99) == 0
    assert cap_reaches(0, 82) and cap_reaches(78, 0) and cap_reaches(82, 82) and not cap_reaches(78, 82)
    assert curse_reach_level(r, 82)["level"] == 18
    assert curse_reach_level(r, 75)["level"] == 16  # (76 >= 75)
    assert curse_reach_level(rows({1: 20, 2: 23}), 82) is None
    assert curse_reach_level([{"level": 1}], 82)["level"] == 1  # (no cap stat: lands from level 1)


class FakeBuild:
    def __init__(self, cap_after=None, stats=None):
        self.calls = []
        self.cap_after = cap_after
        self.stats = stats or {"Str": 50.0, "Dex": 50.0, "Int": 120.0}
        self.score = 100.0

    def set_group(self, **kw):
        self.calls.append(("add", kw.get("label"), [(g["name"], g.get("level")) for g in kw["gems"]]))
        self.stats, self.score = {"changed": True}, -1.0  # (a commit moves the build's numbers)
        return {"index": 7}

    def remove_group(self, index):
        self.calls.append(("remove", index))
        self.stats, self.score = {"also": True}, -2.0
        return -2.0

    def call(self, name, **kw):
        self.calls.append((name, kw.get("levelStats")))
        assert name == "activeSkills"
        return {"skills": [{"name": kw["levelStats"][0],
                            "levelStats": {"skill_curses_cannot_apply_to_targets_above_level": self.cap_after}}]}


def make(build, level=15, req=None, boss=82, char_level=90):
    g = Gems.__new__(Gems)
    g.build = build
    g.ctx = SimpleNamespace(level=char_level, gems={})
    g._requirements = {"Despair": rows() if req is None else req}
    g._boss_level = boss
    g.curse_short = {}
    g.usable_level = lambda name: level
    return g


def test_a_curse_whose_usable_level_reaches_needs_no_read():
    build = FakeBuild()
    assert make(build, level=18).curse_reaches("Despair") is True
    assert build.calls == []
    assert make(build, level=12, req=[{"level": 12, "levelRequirement": 1}]).curse_reaches("Despair") is True  # (no cap)
    assert make(build, level=15, boss=0).curse_reaches("Despair") is True  # (no boss level read)
    assert build.calls == []


def test_the_exact_read_sees_the_builds_plus_levels_and_puts_the_build_back():
    build = FakeBuild(cap_after=0)  # (+3 levels from gear: PoB's level 18, no cap)
    g = make(build, level=15)
    assert g.curse_reaches("Despair") is True
    assert [c[0] for c in build.calls] == ["add", "activeSkills", "remove"]
    assert build.calls[0][2] == [("Despair", 15)]
    assert build.stats == {"Str": 50.0, "Dex": 50.0, "Int": 120.0} and build.score == 100.0
    assert g.curse_short == {}


def test_a_curse_that_cant_reach_is_skipped_and_says_what_its_level_needs():
    build = FakeBuild(cap_after=74)
    g = make(build, level=15)
    assert g.curse_reaches("Despair") is False
    note = g.curse_short["Despair"]
    assert "gem level 15" in note and "above level 74" in note and "boss is level 82" in note
    assert "gem level 18" in note and "154 Int (the build has 120)" in note  # (10 + 8 x 18)
    assert "character level" not in note  # (72 <= 90)
    assert build.score == 100.0


def blasphemy_gems(level_of):
    g = make(FakeBuild(cap_after=74), level=15)
    g.usable_level = lambda name: level_of[name]
    g._requirements = {"Despair": rows(), "Enfeeble": rows(), BLASPHEMY: [{"level": 20, "levelRequirement": 1}]}
    g._offered = lambda name, left, usage: True
    g.assumptions = None
    g.curse_candidates = lambda present, left: ["Despair", "Enfeeble"]
    seen = []

    def deltas(cases, skip_ehp=False):
        seen.extend(cases)
        return [(300.0 if c["newGroup"][1] == "Despair" else 200.0, {"SpiritUnreserved": 50}) for c in cases]

    g.build.gem_deltas = deltas
    g.blasphemy_gems = lambda name: [{"name": BLASPHEMY, "level": level_of[BLASPHEMY]},
                                     {"name": name, "level": level_of[name]}]
    return g, seen


def test_blasphemys_screen_takes_the_best_curse_that_reaches(monkeypatch):
    level_of = {BLASPHEMY: 20, "Despair": 15, "Enfeeble": 19}
    monkeypatch.setattr(gems_module, "CURSE_REACH", True)
    g, seen = blasphemy_gems(level_of)
    assert g.blasphemy_option(set(), 10.0, 0) == (200.0, "Enfeeble")
    assert [c["levels"] for c in seen] == [[20, 15], [20, 19]]  # (each gem at its own usable level)
    assert "Despair" in g.curse_short and g.build.calls[0][1] == BLASPHEMY_LABEL
    monkeypatch.setattr(gems_module, "CURSE_REACH", False)
    g, seen = blasphemy_gems(level_of)
    assert g.blasphemy_option(set(), 10.0, 0) == (300.0, "Despair")  # (OFF: as before)
    assert [c["level"] for c in seen] == [15, 15] and "levels" not in seen[0]  # (OFF: the lowest level for all)
    assert g.build.calls == []


def test_the_play_note_names_curses_left_out_but_not_held_ones():
    from builder.search.inner import Search

    search = Search.__new__(Search)
    search.play_notes = {"curse_reach": {"stale": True}}
    search.gems = SimpleNamespace(curse_short={"Despair": "Despair at gem level 15 ...", "Enfeeble": "Enfeeble ..."})
    search.build = SimpleNamespace(groups=lambda: [{"gems": [{"name": "Enfeeble"}]}])
    search.note_curse_reach()
    note = search.play_notes["curse_reach"]
    assert note["value"] == "1 curse(s)" and note["basis"] == "Despair at gem level 15 ..."
    search.gems.curse_short = {}
    search.note_curse_reach()
    assert "curse_reach" not in search.play_notes


def test_on_by_default():
    # (SEARCH63: ON by default, the manager's 16:24 5 Dec ruling; POE2_SEARCH_CURSE_REACH=0 turns it off)
    assert gems_module.CURSE_REACH is True or __import__("os").environ.get("POE2_SEARCH_CURSE_REACH") == "0"
