"""(ROLES17 for TRAIN191) press_charge.pay_order, the one rule for who pays first where Mana or Life runs short: uses made
for an effect, then damage presses worth more per Mana than the main skill, then the main (a required press at its pace),
then the rest. From ROLES16's 7e649536c, re-derived: paying the main first always would starve a press worth more. No PoB."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models, press_charge
from builder.search.press_charge import Claim, pay_order

MAIN = models.Skill("Ice Strike", group=1, attack=True)


def cap(monkeypatch, cost, claims, damage=100.0, income=19.4, required=(), order=True):
    """mana_cap over side rows `claims` [(name, Mana a use, uses a second, damage a use)]: (the main's cut, the build)."""
    monkeypatch.setattr(press_charge, "PAY_ORDER", order)
    monkeypatch.setattr(assumptions.Assumptions, "press_mana",
                        lambda self, main, found=None, skip=None: (sum(c * u for _n, c, u, _d in claims), "p"))
    monkeypatch.setattr(assumptions, "named_mains", lambda request: list(required))
    key = {n: models.press_uses_key(i, n) for i, (n, *_r) in enumerate(claims, start=2)}
    build = SimpleNamespace(
        stats={"ManaPerSecondCost": cost, "ManaRegenRecovery": income, "CombinedDPS": damage}, call=lambda m, **kw: {"lines": []},
        objective=SimpleNamespace(press_scales={}, busy=lambda: 0.0), ctx=SimpleNamespace(gems={}, request=None),
        player_time_shares={press_charge.WORTH: {key[n]: d for n, _c, _u, d in claims if d}},
        press_mana_rows=[(n, c * u) for n, c, u, _d in claims], press_mana_uses=[u for _n, _c, u, _d in claims],
        press_mana_infos=[{"index": i, "name": n} for i, (n, *_r) in enumerate(claims, start=2)])
    out, _notes = assumptions.Assumptions.mana_cap(SimpleNamespace(build=build, mods=[]), MAIN, {})
    return 1 + (out[0]["value"] / 100 if out else 0.0), build


def test_a_weak_press_slows_itself_and_the_main_is_paid(monkeypatch):
    # 12 for the main and 12.6 for the press on 19.4: the press gets the 7.4 left (before: the main got 6.8 of its 12)
    got, build = cap(monkeypatch, 12.0, [("Sandblast", 63.0, 0.2, 10.0)])
    assert got == pytest.approx(1.0) and build.press_mana_held == {"Sandblast": pytest.approx(7.4 / 12.6)}
    old, build = cap(monkeypatch, 12.0, [("Sandblast", 63.0, 0.2, 10.0)], order=False)
    assert old == pytest.approx(6.8 / 12.0, rel=1e-3) and not build.press_mana_held


def test_a_press_worth_more_a_mana_than_the_main_is_paid_first(monkeypatch):
    # Null Trap beside Boneshatter (POE2T32177's figures): 62.5 DPS for 10.6 Mana against 36.9 for 28.7
    got, build = cap(monkeypatch, 28.7, [("Null Trap", 53.0, 0.2, 312.5)], damage=36.9, income=18.3)
    assert got == pytest.approx((18.3 - 10.6) / 28.7, rel=1e-3) and not build.press_mana_held


def test_a_required_press_worth_less_shares_the_mains_pace_and_is_never_dropped(monkeypatch):
    # Cluster Trap: 31 for the main and 13.4 for the trap on 18.3: both at 18.3 / 44.4
    row = [("Cluster Trap", 107.2, 0.125, 36.0)]
    got, build = cap(monkeypatch, 31.0, row, damage=53.0, income=18.3, required=("Cluster Trap",))
    assert got == pytest.approx(18.3 / 44.4, rel=1e-3)
    assert build.press_mana_held == {"Cluster Trap": pytest.approx(18.3 / 44.4, rel=1e-3)}
    # not required: the main first, the trap at the floor
    got, build = cap(monkeypatch, 31.0, row, damage=53.0, income=18.3)
    assert got == pytest.approx(18.3 / 31.0, rel=1e-3)
    assert build.press_mana_held == {"Cluster Trap": pytest.approx(assumptions.PRESS_RATE_FLOOR)}


def test_a_use_made_for_an_effect_is_paid_whole(monkeypatch):
    # (A67-488) no damage of its own: PoB gives its effect whole, so its cost is paid whole, before the main
    got, build = cap(monkeypatch, 12.0, [("Despair", 60.0, 0.2, 0.0)])
    assert got == pytest.approx((19.4 - 12.0) / 12.0, rel=1e-3) and not build.press_mana_held


def test_enough_mana_holds_nothing_whatever_the_order(monkeypatch):
    for order in (True, False):
        got, build = cap(monkeypatch, 6.0, [("Sandblast", 63.0, 0.2, 10.0)], order=order)
        assert got == pytest.approx(1.0) and not build.press_mana_held


def test_the_rule_never_spends_more_than_the_income():
    claims = [Claim(5.0), Claim(8.0, 80.0), Claim(9.0, 9.0), Claim(4.0, 2.0, True)]
    for income in (0.0, 3.0, 8.0, 15.0, 22.0, 60.0):
        paid = pay_order(income, 10.0, 50.0, claims)
        spent = sum(c.spend * f for i, (c, f) in enumerate(zip(claims, paid.fits)) if i not in paid.beside)
        assert spent <= income + 1e-9 and spent == pytest.approx(paid.first + paid.after)
        assert paid.beside == [3] and all(0 <= f <= 1 for f in paid.fits)
    assert pay_order(20.0, 0.0, 0.0, [Claim(30.0, 5.0), Claim(10.0, 90.0)]).fits == [0.5, 0.5]  # (the main pays nothing)


def test_a_held_press_gives_its_time_back_and_its_spend_is_read_whole():
    row = {"index": 2, "name": "Sandblast", "speed": 1.0, "castRate": 1.0, "cooldown": 5.0, "totalDPS": 100.0}
    main = {"index": 1, "name": "Ice Strike", "speed": 1.0, "totalDPS": 100.0}
    asks = models.TimeAsks()
    whole, notes = models.press_model([main, dict(row)], 1, {2}, asks=asks)
    held, held_notes = models.press_model([main, {**row, press_charge.POOL_FIT: 0.25}], 1, {2}, asks=asks)
    assert held["Sandblast"] == pytest.approx(whole["Sandblast"] / 4) and held["Ice Strike"] > whole["Ice Strike"]
    first, second = (next(n["shares"] for n in ns if "shares" in n) for ns in (notes, held_notes))
    assert second["uses"] == pytest.approx(first["uses"])  # (no compounding: the next pass reads the whole ask)
    assert second[press_charge.WORTH] == pytest.approx(first[press_charge.WORTH])


def test_a_thrown_traps_press_is_worth_what_the_trap_deals():
    # (POE2T37091) the row is the throw's (3.8 DPS), the group's Full DPS entry the trap's (62.3)
    row = {"index": 2, "name": "Null Trap", "speed": 0.2, "castRate": 1.0, "cooldown": 5.0, "totalDPS": 3.8, "combinedDPS": 3.8}
    main = {"index": 1, "name": "Boneshatter", "speed": 1.0, "totalDPS": 40.0}
    worth = []
    for r in (row, {**row, models.ENTRY_DPS: 62.3}):
        _scales, notes = models.press_model([main, dict(r)], 1, {2}, asks=models.TimeAsks())
        worth.append(next(n["shares"] for n in notes if "shares" in n)[press_charge.WORTH]["2|Null Trap"])
    assert worth == [pytest.approx(19.0, rel=0.01), pytest.approx(311.5, rel=0.01)]
    assert models.full_dps({**row, models.ENTRY_DPS: 62.3}) == 62.3
