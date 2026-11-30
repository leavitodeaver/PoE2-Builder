"""JEWEL10: the jewel-round log (POE2_JEWEL_ROUND_LOG, a diagnostic, OFF): one JSON line per jewel round with each part's
[seconds, evaluations, gain, calls, calls kept]. It measures where the timed search's full jewel rounds land; no search decision
reads it, and with it off the round runs exactly as before."""

from __future__ import annotations

import json

from builder.search import jewels as module


class FakeBuild:
    def __init__(self) -> None:
        self.score, self.evals, self.phase = 10.0, 0, "jewels"


def fake_jewels(calls: list) -> module.Jewels:
    jewels = module.Jewels.__new__(module.Jewels)
    jewels.build = FakeBuild()
    jewels.full_rounds = 0
    jewels.checkpoint = None
    jewels.sync = lambda: [101, 102]
    jewels.item_sockets = lambda: [("Gloves", ("Ruby",))]

    def fill(socket, deadline, rebuild):
        calls.append(("fill", socket, rebuild))
        jewels.build.evals += 5
        if socket == 101:
            jewels.build.score += 0.5
            return True
        return False

    jewels.fill = fill
    jewels.fill_item_socket = lambda slot, bases, deadline: calls.append(("item", slot)) or False
    for name in ("item_socket_trial", "cadigan_trial", "try_new_socket", "unlock_round", "radius_trial", "zarokh_trial",
                 "granting_trial"):
        def trial(deadline, name=name):
            calls.append((name,))
            jewels.build.evals += 2
            if name == "zarokh_trial":
                jewels.build.score += 0.25
                return True
            return False
        setattr(jewels, name, trial)
    return jewels


def test_off_the_round_writes_nothing_and_runs_as_before(monkeypatch, tmp_path):
    monkeypatch.setattr(module, "ROUND_LOG", "")
    calls: list = []
    jewels = fake_jewels(calls)
    assert jewels.jewel_round(1e12, True) is True
    assert calls[:3] == [("fill", 101, True), ("fill", 102, False), ("item", "Gloves")]
    assert ("zarokh_trial",) in calls and jewels.full_rounds == 1
    assert jewels.build.score == 10.75
    assert not list(tmp_path.iterdir())


def test_on_each_round_is_one_line_with_its_parts(monkeypatch, tmp_path):
    log = tmp_path / "rounds.jsonl"
    monkeypatch.setattr(module, "ROUND_LOG", str(log))
    calls: list = []
    jewels = fake_jewels(calls)
    assert jewels.jewel_round(1e12, True) is True
    off_calls = list(calls)
    calls.clear()
    assert jewels.jewel_round(1e12, False) is True  # (a light round: the fills only)
    assert calls == [("fill", 101, False), ("fill", 102, False), ("item", "Gloves")]
    lines = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert [line["full"] for line in lines] == [True, False]
    full = lines[0]
    assert full["phase"] == "jewels" and full["round"] == 1 and full["evals"] == 10 + 7 * 2
    assert full["before"] == 10.0 and full["after"] == 10.75
    assert full["parts"]["fill tree socket"][1:] == [10, 0.5, 2, 1]
    assert full["parts"]["zarokh_trial"][1:] == [2, 0.25, 1, 1]
    assert full["parts"]["cadigan_trial"][3:] == [1, 0]
    assert set(lines[1]["parts"]) == {"fill tree socket", "fill item socket"}
    assert off_calls[0] == ("fill", 101, True)  # (the log changes no call: the first socket still rebuilds on a full round)
