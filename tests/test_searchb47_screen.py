"""SEARCHB47 row 3: a real-clock screen takes its setups in turn from the game's data and from the shuffle, and its gear
step makes no real trials. No PoB."""
from __future__ import annotations

import random

import pytest

from builder.search import inner, screen_order

SETUPS = [(f"Skill {i}", "Bow") for i in range(40)]


def read(monkeypatch, mixed=True, rel=None, place=None, **env):
    monkeypatch.delenv(screen_order.SWITCH, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(screen_order.screen_prior, "ranks", lambda ctx, s, skill, weapon: place or [i / 39 for i in range(len(s))])
    return screen_order.order(SETUPS, lambda s: s[0], None, None, seed=1, rel=rel or {}, weapon_of=lambda s: s[1], mixed=mixed)[0]


def test_every_other_setup_comes_from_the_data(monkeypatch):
    shuffled = list(SETUPS)
    random.Random(1).shuffle(shuffled)
    led = read(monkeypatch, **{screen_order.SWITCH: "1"})
    mix = read(monkeypatch)
    assert sorted(mix) == sorted(SETUPS)  # (all of them, none twice)
    assert mix[0] == led[0] and {led[0], shuffled[0], led[1], shuffled[1]} <= set(mix[:4])
    # the first tenth holds half of each order's own first tenth, or more
    assert len(set(mix[:8]) & set(shuffled[:4])) == 4 == len(set(mix[:8]) & set(led[:4]))


def test_the_shuffle_alone_for_the_gates_the_switch_and_no_data(monkeypatch):
    shuffled = list(SETUPS)
    random.Random(1).shuffle(shuffled)
    assert read(monkeypatch, mixed=False) == shuffled
    assert read(monkeypatch, **{screen_order.SWITCH: "0"}) == shuffled
    assert read(monkeypatch, place=[0.0] * 40) == shuffled


@pytest.mark.parametrize("keep_build, trials", [(True, None), (False, "models")])
def test_the_live_screens_gear_step_reads_what_ifs_only(monkeypatch, keep_build, trials):
    seen = []

    class Search:
        def __init__(self, *a, **k):
            self.skeleton = type("S", (), {"main_skill": "Ice Shot"})()
            self.build = type("B", (), {"reassume": "models"})()
            self.gear = self

        def setup(self, quests):
            pass

        def gear_round(self, end):
            seen.append(self.build.reassume)
            raise RuntimeError("stop here")

    monkeypatch.setattr(inner, "Search", Search)
    monkeypatch.setattr(inner, "use_cpu_clock", lambda *a: None)
    entry, = inner.screen_task(None, None, {}, [{}], keep_build=keep_build)
    assert seen == [trials] and "stop here" in entry["error"]
