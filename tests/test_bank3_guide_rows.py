"""BANK3: play_guide.bank_rows (ruling 3's rows): 'carried in / nothing carried in' and 'with / without the presses at
the boss's first targetable moment', each from one trial with bank's switch off, put back after."""

from types import SimpleNamespace

from builder.search import bank, play_guide


class _Objective:
    def __init__(self, state):
        self.state = state

    def dps(self, _stats):
        return 1000.0 + 10.0 * self.state["rage"]


class _Search:
    """Settle reads Rage's start through bank.fight_start, as conditions.rage_start does; the DPS follows it."""

    def __init__(self, press: float = 0.0, full: float = 30.0):
        self.state = {"rage": 0.0}
        self.press, self.full, self.settles = press, full, 0
        self.build = SimpleNamespace(call=lambda *a, **k: {}, stats={}, objective=_Objective(self.state))
        self.settle()

    def settle(self):
        self.settles += 1
        start = bank.fight_start(bank.RAGE, 30.0, press=self.press, press_how="a Raging Cry", full=self.full,
                                 walk=2.0)
        self.state["rage"] = start.value


def test_carried_in_row_names_the_bank_and_puts_it_back():
    s = _Search()
    headline = s.build.objective.dps({})
    rows = play_guide.bank_rows(s, headline)
    carried = [r for r in rows if r["var"] == "bank:carried"]
    assert len(carried) == 1 and "Rage" in carried[0]["label"]
    assert carried[0]["dps_without"] < headline == carried[0]["dps_with"]
    assert bank.CARRY_IN and bank.PRESS_AT_START and bank.RECORD is None  # (put back)
    assert s.build.objective.dps({}) == headline


def test_press_row_only_with_a_press():
    s = _Search(press=10.0, full=0.0)  # (nothing banked while mapping: the press alone)
    headline = s.build.objective.dps({})
    rows = {r["var"]: r for r in play_guide.bank_rows(s, headline)}
    assert "bank:carried" not in rows  # (nothing carried: carried == nothing carried)
    assert "Rage" in rows["bank:press"]["label"] and rows["bank:press"]["dps_without"] < headline
    plain = _Search()
    assert not any(r["var"] == "bank:press" for r in play_guide.bank_rows(plain, plain.build.objective.dps({})))


def test_press_switch_off_drops_the_press():
    bank.PRESS_AT_START = False
    try:
        assert bank.fight_start(bank.RAGE, 30.0, press=10.0, full=0.0, walk=2.0).value == 0.0
    finally:
        bank.PRESS_AT_START = True
    assert bank.fight_start(bank.RAGE, 30.0, press=10.0, full=0.0, walk=2.0).value == 10.0
