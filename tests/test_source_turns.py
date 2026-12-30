"""(U330 C) The condition sources step (sources.Sources) goes on where a turn stopped it, instead of beginning with its list each time
(fine_turns.trials_read; OFF by default). No engine: a table says what each condition would bring, and each reading takes time."""

from __future__ import annotations

import types

import pytest

from builder.search import fine_turns
from builder.search import sources as sources_mod
from builder.search.sources import Sources, Trial
from tests.test_jewel_turns import Time

WORTH = {"Chilled": 0.3, "Shocked": 0.2, "Blinded": 0.1, "Maimed": 0.05, "Pinned": 0.001}
KINDS = ("passive", "affix")


class Build:
    """Scores 1, and what the switched-on conditions bring; each reading takes a second."""

    def __init__(self, time: Time) -> None:
        self.time, self.score, self.asked = time, 1.0, []

    def set_config(self, values: dict) -> None:
        for name, value in values.items():
            if value:
                self.time.at += 1.0
                self.asked.append(name)
            self.score = 1.0 + (WORTH[name] if value else 0.0)

    snapshot = staticmethod(lambda: 1.0)

    def restore(self, snap: float) -> None:
        self.score = snap


@pytest.fixture
def step(monkeypatch):
    time = Time()
    monkeypatch.setattr(sources_mod, "clock", time)
    monkeypatch.setattr(sources_mod, "CONDITIONS", [types.SimpleNamespace(var=v, label=v, value_field=None, stat=None) for v in WORTH])
    monkeypatch.setattr(sources_mod, "CHARGE_OVERRIDES", {})
    tried: list[tuple] = []
    made = Sources(types.SimpleNamespace(ctx=None), types.SimpleNamespace(active={}), types.SimpleNamespace(), types.SimpleNamespace(round=0),
                   None, None, lambda: False)
    made.build = Build(time)
    monkeypatch.setattr(made, "possible", lambda condition: True)

    def trial(var: str, kind: str) -> Trial:
        def apply(deadline: float) -> bool:
            time.at += 2.0
            tried.append((var, kind))
            return False
        return Trial(kind, "one", f"{var} by {kind}", apply)

    monkeypatch.setattr(made, "trials", lambda condition: [t for kind in KINDS if (condition.var, (t := trial(condition.var, kind)).kind, t.key)
                                                           not in made.tried])
    return types.SimpleNamespace(it=made, time=time, tried=tried, build=made.build)


ALL = [(var, kind) for var in ("Chilled", "Shocked", "Blinded") for kind in KINDS]


def test_the_step_goes_on_after_a_stop(monkeypatch, step):
    monkeypatch.setenv(fine_turns.SWITCH, "1")
    turns = 0
    while len(step.tried) < len(ALL):
        assert step.it.round(step.time.at + 4.0) is False
        turns += 1
        assert turns < 8
    assert step.tried == ALL and step.build.asked == list(WORTH)  # (each condition asked once, each trial made once)
    before = step.time.at
    step.it.round(step.time.at + 60.0)
    assert step.time.at == before


def test_the_lines_next_task_goes_on_too_and_a_kick_forgets(monkeypatch, step):
    monkeypatch.setenv(fine_turns.SWITCH, "1")
    step.it.round(step.time.at + 60.0)
    step.it.tried.clear()  # (another engine's Sources, with the line's memory: fine_turns.saved keeps the gems' `tried`)
    step.it.round(step.time.at + 60.0)
    assert step.tried == ALL
    step.it.forget()
    step.it.round(step.time.at + 60.0)
    assert step.tried == 2 * ALL and len(step.build.asked) == 2 * len(WORTH)


def test_without_the_switch_the_list_is_read_each_time(monkeypatch, step):
    monkeypatch.delenv(fine_turns.SWITCH, raising=False)
    for _ in range(2):
        step.it.round(step.time.at + 4.0)
    assert step.build.asked == 2 * list(WORTH) and step.tried == []  # (5 s for the list, 4 s of time: never a trial)
    step.it.round(step.time.at + 60.0)
    assert step.tried == ALL
