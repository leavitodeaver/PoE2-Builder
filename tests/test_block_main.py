"""(U419) Raise Shield, Parry, Redirection, Kinetic Overload as the main skill: each blow waits for a boss hit you Block."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import block_main, boss_hits, bosses, models, usage

HOW = "one damaging hit every 2.47 s, 63% of them Blockable"


def test_a_blow_takes_the_wait_and_its_own_time():
    mods, notes = block_main.model("Raise Shield", 0.55, 3.9, HOW, 15, 22, False)
    (mod,) = mods
    assert (mod["name"], mod["type"], mod["value"]) == ("TotalAttackTime", "BASE", pytest.approx(3.9))
    assert ("Raise Shield" in str(mod)) and (block_main.ENTRY in str(mod))
    (note,) = notes
    assert note["value"] == "0.22 a second, not 1.82"  # (1 / 4.45)
    assert note["entry"] == block_main.ENTRY and note["confidence"].startswith("MEDIUM-LOW")
    assert "x0.124 of PoB's rate" in note["basis"] and "x0.110; at will x1" in note["basis"]  # (the rows)
    assert "about one blow every 4.5 s" in note["play"]


def test_action_speed_shortens_the_blow_not_the_boss():
    """PoB divides an added attack time by the Action Speed: the wait is the boss's, so it goes in multiplied by it."""
    (mod,), _ = block_main.model("Parry", 0.75, 4.0, HOW, 15, 22, False, action=1.2)
    assert mod["value"] == pytest.approx(4.8)


@pytest.mark.parametrize("name, gap, far, cannot, words", [
    ("Raise Shield", 3.9, 50, False, "past its bash's 2.2 m"),
    ("Kinetic Overload", 3.9, 50, False, "past its bash's"),
    ("Parry", 3.9, 15, True, "Cannot Block"),
    ("Parry", 0.0, 15, False, "no hit of the boss can be Blocked"),
])
def test_no_block_no_blow(name, gap, far, cannot, words):
    mods, notes = block_main.model(name, 0.55, gap, "no hit of the boss can be Blocked", far, 22, cannot)
    assert (mods[0]["name"], mods[0]["type"], mods[0]["value"]) == ("DPS", "MORE", -100.0)
    assert words in notes[0]["basis"]


def test_a_parry_is_not_held_to_the_bashs_reach():
    """Parry's text names no "enemy is close"; its own reach is its strike's, read elsewhere."""
    mods, _ = block_main.model("Parry", 0.75, 3.9, HOW, 50, 22, False)
    assert mods[0]["name"] == "TotalAttackTime"


def test_the_wait_is_the_bosss_own(monkeypatch):
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda stats, stand=True: 9.0 if stand else 2.0)
    monkeypatch.setattr(boss_hits, "shares", lambda stats: (0.05, 0.15))
    gap, how = block_main.wait({})
    assert gap == pytest.approx(2.0 / 0.8) and "80%" in how  # (the pace at which hits come, not those worth standing in)
    monkeypatch.setattr(boss_hits, "shares", lambda stats: (0.4, 0.6))
    assert block_main.wait({})[0] == 0.0


class _Build:
    ctx = SimpleNamespace(request=SimpleNamespace(boss=None, level=None))

    def __init__(self, texts=(), distance=15, speed=1.8):
        self.texts, self.distance, self.speed, self.asked = texts, distance, speed, []

    def call(self, method, **kw):
        self.asked.append((method, kw))
        return {"setRates": {"sets": [{"label": "Shield Bash", "Speed": self.speed}]},
                "stats": {"enemySkillTime": 1.4, "ActionSpeedMod": 1.0},
                "sourceLines": {"lines": [{"text": t} for t in self.texts]},
                "getConfig": {"input": {"enemyDistance": self.distance}}}[method]


def _lines(monkeypatch, build, name="Raise Shield", forbidden=(), group=None):
    from builder.search import packs

    monkeypatch.setattr(packs, "when_hit_view", lambda b, seen: seen)
    main = SimpleNamespace(name=name, stat_set="Shield Bash")
    return block_main.lines(SimpleNamespace(build=build), main, {"index": 3} if group is None else group, set(forbidden))


def test_the_hook_reads_the_blow_without_its_own_line(monkeypatch):
    build = _Build()
    mods, notes = _lines(monkeypatch, build)
    assert mods[0]["name"] == "TotalAttackTime" and mods[0]["value"] > 1.0 and len(notes) == 1
    assert next(kw for m, kw in build.asked if m == "setRates")["without"] == [block_main.ENTRY]  # (else it adds up)


def test_the_hook_reads_the_gear_and_the_distance(monkeypatch):
    assert _lines(monkeypatch, _Build(texts=["Cannot Block"]))[0][0]["value"] == -100.0
    assert _lines(monkeypatch, _Build(distance=50))[0][0]["value"] == -100.0


def test_kinetic_overloads_cone_reaches_three_metres(monkeypatch):
    """(U601) Its blast is a cone with an area of its own (27643583: secondary radius 30), not a Strike like the Shield Bash."""
    assert models.guard_reach("Raise Shield", ["+1 metres to Melee Strike Range"]) == 32.0
    assert models.guard_reach("Kinetic Overload", ["+1 metres to Melee Strike Range"]) == 30.0
    assert models.guard_reach("Kinetic Overload", [], 36.0) == 36.0
    assert _lines(monkeypatch, _Build(distance=28))[0][0]["value"] == -100.0
    assert _lines(monkeypatch, _Build(distance=28), name="Kinetic Overload")[0][0]["name"] == "TotalAttackTime"


def test_beside_another_main_skill_each_waits_for_a_block_too():
    """(U601) Kinetic Overload (0.5's Kinetic Bash) and Redirection were on no list: pressed beside another skill they hit at will."""
    from builder.search.assumptions import Assumptions

    assert usage.BLOCK_RELEASED == set(models.BASH_STUN_SKILLS)
    for name, far, uses in (("Kinetic Overload", 28, 0.2), ("Kinetic Overload", 50, 0.0), ("Redirection", 50, 0.2), ("Raise Shield", 28, 0.0)):
        cap = Assumptions.bash_cap(SimpleNamespace(build=_Build(distance=far)), name)
        assert cap.uses == pytest.approx(uses), (name, far)
    assert models.bash_light_stuns({"Kinetic Overload"}, [], False, 28.0)[0] == pytest.approx(0.2)
    assert models.bash_light_stuns({"Redirection"}, [], True, 50.0)[0] == pytest.approx(0.2)
    assert models.bash_light_stuns({"Redirection"}, [], False, 15.0)[0] == 0.0  # (as Parry: only an Attack build parries)


def test_other_skills_bans_and_the_switch(monkeypatch):
    assert _lines(monkeypatch, _Build(), name="Shield Wave") == ([], [])
    assert _lines(monkeypatch, _Build(), forbidden=[block_main.ENTRY]) == ([], [])
    assert _lines(monkeypatch, _Build(speed=0.0)) == ([], [])
    monkeypatch.setattr(block_main, "BLOCK_MAIN", False)
    assert _lines(monkeypatch, _Build()) == ([], [])


def test_every_skill_of_the_shared_list_is_held(monkeypatch):
    for name in usage.BLOCK_RELEASED:
        assert _lines(monkeypatch, _Build(), name=name)[0], name
    assert block_main.BASHES < usage.BLOCK_RELEASED
    assert models.PARRY_EVERY == 5.0  # (the row's cadence)


def test_the_ledger_can_ban_it():
    from pathlib import Path

    text = (Path(block_main.__file__).parents[2] / "ledger" / "entries" / "models-old1.yaml").read_text(encoding="utf-8")
    assert f"id: {block_main.ENTRY}" in text
