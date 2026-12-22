"""(ROLES18 for TRAIN191, GEMR44's find, an OVERCOUNT) A Combo-capped main skill's builder pays for its Strikes: one rotation, so
its cost slows the main and itself together (assumptions.COMBO_BUILDER_COST's note). No PoB; the figures are POE2T36344's."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models, press_charge
from builder.search.assumptions import COMBO_WHOLE, Assumptions
from tests.test_gemr44_combo_feed_cut import BELL, FLURRY, _build, _hook

ROW = {"index": 3, "name": FLURRY, "speed": 1.3427, "manaPerSecond": 37 * 1.3427, "manaCost": 37.0}
STRIKES = 1.3427 * (1 - 0.3175)


def test_main_cap_publishes_the_builders_uncut_strikes():
    cap = models.PressCap(0.3175 * 1.3427, f"Combo: 4 {FLURRY} Strikes a use", 0.0, "MEDIUM")
    build = _build(press=0.8, cost=0.3)
    _hook(build, cap).main_cap({"index": 1, "gems": []}, BELL)
    group, builder, row, strikes = getattr(build, COMBO_WHOLE)
    assert (group, builder, row["index"]) == (1, FLURRY, 3) and strikes == pytest.approx(STRIKES)
    # a main with no Combo cap clears it
    _hook(build, models.PressCap(9.0, "nothing", 0.0, "MEDIUM")).main_cap({"index": 1, "gems": []}, BELL)
    assert getattr(build, COMBO_WHOLE) is None


def cap(monkeypatch, on=True, group=1, main_group=1, pressed=0.0, tshare=1.0):
    """mana_cap for a Tempest Bell costing 22.4 Mana a second at its Combo's rate, on 19.4: (its cut, the groups press_mana skips)."""
    monkeypatch.setattr(assumptions, "COMBO_BUILDER_COST", on)
    monkeypatch.setattr(press_charge, "PAY_ORDER", True)
    monkeypatch.setattr(assumptions, "named_mains", lambda request: [])
    monkeypatch.setattr(assumptions, "main_time_share", lambda *a, **k: tshare)
    skipped = []

    def press_mana(self, main, found=None, skip=None):
        skipped.append(set(skip or ()))
        return pressed, "p"

    monkeypatch.setattr(Assumptions, "press_mana", press_mana)
    build = SimpleNamespace(stats={"ManaPerSecondCost": 22.4, "ManaRegenRecovery": 19.4, "CombinedDPS": 100.0},
                            call=lambda m, **kw: {"lines": []}, player_time_shares={}, ctx=SimpleNamespace(gems={}, request=None),
                            objective=SimpleNamespace(press_scales={}, busy=lambda: 0.0))
    setattr(build, COMBO_WHOLE, (group, FLURRY, ROW, STRIKES))
    mods, notes = Assumptions.mana_cap(SimpleNamespace(build=build, mods=[]), models.Skill(BELL, group=main_group, attack=True), {})
    return 1 + (mods[0]["value"] / 100 if mods else 0.0), notes, skipped[-1]


def test_the_builders_mana_slows_the_rotation(monkeypatch):
    # 22.4 for the Bells and 37 x 0.916 Strikes = 33.9 for the Flurry on 19.4 (before: 19.4 / 22.4)
    assert cap(monkeypatch, on=False)[0] == pytest.approx(19.4 / 22.4, rel=1e-3)
    cut, notes, skipped = cap(monkeypatch)
    assert cut == pytest.approx(19.4 / (22.4 + 37 * STRIKES), rel=1e-3)
    assert "its Combo builder" in notes[0]["basis"]
    # the presses the search chose for the builder on top are still press_mana's
    assert skipped == set()


def test_it_costs_only_the_time_the_main_has(monkeypatch):
    assert cap(monkeypatch, tshare=0.5)[0] == pytest.approx(19.4 / (0.5 * (22.4 + 37 * STRIKES)), rel=1e-3)


def test_another_mains_feed_costs_nothing(monkeypatch):
    assert cap(monkeypatch, group=7)[0] == pytest.approx(19.4 / 22.4, rel=1e-3)
