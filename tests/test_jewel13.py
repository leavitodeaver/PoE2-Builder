"""JEWEL13: the item-socket unique trial's search fix (POE2_SEARCH_JEWEL_SOCKET_UNIQUES, OFF until gated): a jewel-socketed
unique is ranked by its what-if plus its socket count x socket_value(), each socket gets its own rare, and the swap is judged
after one partial gear round. Pure tests on fakes (no PoB); with the switch off the trial runs exactly as before."""

from __future__ import annotations

import pytest

from builder.search import jewels as module
from builder.search.context import ItemOption


def option(name: str, raw: str, slot: str = "Body Armour", unique: bool = True) -> ItemOption:
    return ItemOption(name, "base", slot, None, raw, unique, 0.0, "test", 0)


TABULA = option("Tabula Rasa", "Tabula Rasa\nSockets: J J J J J J")
RING = option("Jewel Ring", "Jewel Ring\nSockets: J", slot="Ring 1")
PLATE = option("Plate", "Plate\n+100 to maximum Life", unique=False)


class FakeBuild:
    def __init__(self, deltas: dict[str, float]) -> None:
        self.score, self.evals = 10.0, 0
        self.equipped: dict[str, ItemOption] = {"Body Armour": PLATE}
        self.deltas = deltas  # raw -> score with it in its slot
        self.restored = 0

    def item_deltas(self, cases):
        return [(self.deltas.get(case["raw"], self.score), {}) for case in cases]

    def snapshot(self):
        return {"score": self.score, "equipped": dict(self.equipped)}

    def restore(self, snap):
        self.score, self.equipped = snap["score"], dict(snap["equipped"])
        self.restored += 1

    def equip(self, slot, item):
        if item is None:
            self.equipped.pop(slot, None)
        else:
            self.equipped[slot] = item

    def spent(self):
        return 0.0

    def worse(self, before):
        return self.score < before - 1e-9


class FakeGear:
    def __init__(self, candidates: dict[str, list[ItemOption]]) -> None:
        self.lam, self.cands, self.rounds, self.checkpoint = 0.0, candidates, [], "hook"

    def candidates(self, slot):
        return self.cands.get(slot, [])

    def left_for(self, slot):
        return 1e9

    def settle(self):
        pass

    def adjusted(self, score, option):
        return score

    def gear_round(self, deadline, full=True, only=None):
        self.rounds.append((full, self.checkpoint))
        return False


def fake(deltas, candidates, worth=0.0):
    jewels = module.Jewels.__new__(module.Jewels)
    jewels.build, jewels.gear = FakeBuild(deltas), FakeGear(candidates)
    jewels.full_rounds = 1
    jewels.item_rares = {}
    jewels.socket_value = lambda: worth
    jewels.tried: list = []
    return jewels


def test_off_the_trial_ranks_by_the_what_if_alone(monkeypatch):
    """OFF: the ring (what-if 10.5) goes first and Tabula Rasa (what-if 9.0: its sockets empty) last; nothing new runs."""
    monkeypatch.setattr(module, "SOCKET_UNIQUES", False)
    jewels = fake({TABULA.raw: 9.0, RING.raw: 10.5}, {"Body Armour": [TABULA], "Ring 1": [RING]}, worth=2.0)
    order = []
    jewels.build.equip = lambda slot, item: order.append(item.name if item else None)
    jewels.item_sockets = lambda: []
    assert jewels.item_socket_trial(1e12) is False
    assert [n for n in order if n] == ["Jewel Ring", "Tabula Rasa"]
    assert jewels.gear.rounds == []


def test_on_the_sockets_count_in_the_ranking(monkeypatch):
    """ON: Tabula Rasa ranks at 9.0 + 6 x 2.0 = 21.0, ahead of the ring's 10.5 + 1 x 2.0."""
    monkeypatch.setattr(module, "SOCKET_UNIQUES", True)
    jewels = fake({TABULA.raw: 9.0, RING.raw: 10.5}, {"Body Armour": [TABULA], "Ring 1": [RING]}, worth=2.0)
    order = []
    jewels.build.equip = lambda slot, item: order.append(item.name if item else None)
    jewels.fill_own_sockets = lambda parent, deadline: 0
    assert jewels.item_socket_trial(1e12) is False
    assert [n for n in order if n] == ["Tabula Rasa", "Jewel Ring"]


def test_on_a_unique_already_worn_is_not_tried_again(monkeypatch):
    monkeypatch.setattr(module, "SOCKET_UNIQUES", True)
    jewels = fake({TABULA.raw: 9.0}, {"Body Armour": [TABULA]}, worth=2.0)
    jewels.build.equipped["Body Armour"] = TABULA
    assert jewels.item_socket_trial(1e12) is False
    assert jewels.build.restored == 0


def test_on_the_swap_is_judged_after_a_partial_gear_round(monkeypatch):
    """A swap that reads lower at once (the old armour's lines lost) but higher once the gear round re-buys them is kept ON;
    the gear round runs partial (full=False) with the hard-stop checkpoint off, and the hook comes back after."""
    monkeypatch.setattr(module, "SOCKET_UNIQUES", True)
    jewels = fake({TABULA.raw: 9.0}, {"Body Armour": [TABULA]}, worth=2.0)
    build, gear = jewels.build, jewels.gear
    jewels.fill_own_sockets = lambda parent, deadline: setattr(build, "score", 9.5) or 6

    def gear_round(deadline, full=True, only=None):
        gear.rounds.append((full, gear.checkpoint))
        if build.equipped["Body Armour"] is TABULA:  # (the other slots re-buy what the plate carried)
            build.score = 12.0
            return True
        return False

    gear.gear_round = gear_round
    assert jewels.item_socket_trial(1e12) is True
    assert gear.rounds == [(False, None), (False, None)] and gear.checkpoint == "hook"
    assert build.equipped["Body Armour"] is TABULA and build.restored == 0


def test_on_the_gear_rounds_own_gain_keeps_no_trial(monkeypatch):
    """The bar is the build after the same partial gear round: a gain that round makes with the old armour on (another slot's
    swap, kept) is not credited to the trial; the trial that only matches it is taken back (POE2T0332 / 0333's first version
    kept a ring and a body swap for the gear round's gains)."""
    monkeypatch.setattr(module, "SOCKET_UNIQUES", True)
    jewels = fake({TABULA.raw: 9.0}, {"Body Armour": [TABULA]}, worth=2.0)
    build, gear = jewels.build, jewels.gear
    jewels.fill_own_sockets = lambda parent, deadline: setattr(build, "score", 9.5) or 6

    def gear_round(deadline, full=True, only=None):
        build.score = 11.0
        return True

    gear.gear_round = gear_round
    trace: list = []
    jewels.socket_trace = trace
    assert jewels.item_socket_trial(1e12) is True  # (the baseline round's gain is kept: it is a real gain)
    assert build.equipped["Body Armour"] is PLATE and build.restored == 1 and build.score == 11.0
    assert trace[0]["baseline_gear_round"] is True and trace[1]["trial"] == "Tabula Rasa" and trace[1]["bar"] == 11.0


def test_on_a_swap_still_lower_after_the_gear_round_is_taken_back(monkeypatch):
    monkeypatch.setattr(module, "SOCKET_UNIQUES", True)
    jewels = fake({TABULA.raw: 9.0}, {"Body Armour": [TABULA]}, worth=2.0)
    jewels.fill_own_sockets = lambda parent, deadline: setattr(jewels.build, "score", 9.5) or 6
    assert jewels.item_socket_trial(1e12) is False
    assert jewels.build.equipped["Body Armour"] is PLATE and jewels.build.restored == 1


def test_each_socket_gets_its_own_jewel_until_two_in_a_row_match(monkeypatch):
    """Sockets 1-3 are built (A, B, B); B matched twice, so 4-6 take B without a rebuild; a copy that doesn't pay (socket 5)
    is rebuilt there (C), and copying starts over."""
    jewels = fake({}, {})
    sockets = [(f"Body Armour Jewel Socket {i}", ("Ruby", "Emerald", "Sapphire")) for i in range(1, 7)]
    jewels.item_sockets = lambda: sockets + [("Ring 1 Jewel Socket 1", ("Sapphire",))]
    built = iter(["A", "B", "B", "C", "C"])
    calls: list = []

    def build_rare(slot, deadline, bases=None):
        calls.append(("build", slot[-1]))
        name = next(built)
        return option(name, f"Rare {name}", slot=slot, unique=False)

    def put(slot, rare):
        calls.append(("put", slot[-1], rare.name))
        return not (slot.endswith("5") and rare.name == "B")

    jewels.build_rare, jewels.put_item_jewel = build_rare, put
    assert jewels.fill_own_sockets("Body Armour", 1e12) == 6
    assert calls == [("build", "1"), ("put", "1", "A"), ("build", "2"), ("put", "2", "B"), ("build", "3"), ("put", "3", "B"),
                     ("put", "4", "B"), ("put", "5", "B"), ("build", "5"), ("put", "5", "C"), ("build", "6"),
                     ("put", "6", "C")]


def test_the_switch_is_off_by_default():
    import os

    if os.environ.get("POE2_SEARCH_JEWEL_SOCKET_UNIQUES") is None:
        assert module.SOCKET_UNIQUES is False
    else:
        pytest.skip("the switch is set in this environment")
