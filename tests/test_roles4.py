"""ROLES4 (ROLES3's handover, an OVERCOUNT): the other skills' LIFE costs are charged and their chosen press rates held to
what the Life pays, whatever the main pays (assumptions.LIFE_PRESS_FIT); before, only a Life-paying main's pool charged
them, and nothing held them."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions as a
from builder.search import models as _m, objective as _obj, press_charge, recovery as _rec

LIFE_A_USE = 60.0  # (Glacial Cascade's Life a use in these stand-ins; chosen at 0.5/s: 30 Life/s)


def _stand_ins(monkeypatch, life_cost_main=0.0, on=True):
    monkeypatch.setattr(a, "LIFE_PRESS_FIT", on)
    monkeypatch.setattr(a.Assumptions, "press_mana", lambda self, main, found=None, skip=None: (0.0, ""))

    def press_life(self, skip_groups=None, rows=None, uses=None, infos=None):
        each = _m.press_choices(self.build)["Glacial Cascade"]
        if rows is not None:
            rows.append(("Glacial Cascade", LIFE_A_USE * each))
        if uses is not None:
            uses.append(each)
        return LIFE_A_USE * each, f"Glacial Cascade {LIFE_A_USE:g} Life x {each:.3g}/s"
    monkeypatch.setattr(a.Assumptions, "press_life", press_life)
    monkeypatch.setattr(_rec, "mom_mana_drain", lambda stats: (0.0, ""))
    monkeypatch.setattr(_rec, "mom_hit_reading", lambda stats, preset=None: (stats, 0.0, 0.0, "", None))
    monkeypatch.setattr(_rec, "life_drain_parts", lambda stats: (0.0, 0.0))
    monkeypatch.setattr(_obj, "boss_taken",
                        lambda stats, every=None: ({t: 0.0 for t in _obj.RECOVERY_DAMAGE_TYPES}, 1.0, 1.0))
    seen = {}

    def row(pools, *args, **kw):
        seen.update(pools)
        return 1.0, None
    monkeypatch.setattr(_m, "mana_cap_row", row)
    objective = SimpleNamespace(press_scales={}, busy=lambda: 0.0, press_choices={"Glacial Cascade": 0.5})
    build = SimpleNamespace(stats={"ManaPerSecondCost": 10.0, "ManaRegenRecovery": 19.4, "LifeRegenRecovery": 12.0,
                                   "LifePerSecondCost": life_cost_main, "LifeCost": 5.0 if life_cost_main else 0.0},
                            call=lambda method, **kw: {"lines": []}, objective=objective, press_rate_fit={},
                            press_mana_fit={})
    me = SimpleNamespace(build=build, mods=[])
    return me, seen


def _cap(me):
    return a.Assumptions.mana_cap(me, _m.Skill("Ice Strike", group=1, attack=True), {})


def test_a_mana_main_side_press_costing_life_is_held_to_the_life_income(monkeypatch):
    me, seen = _stand_ins(monkeypatch)
    _mods, notes = _cap(me)
    assert me.build.press_rate_fit["Glacial Cascade"] == pytest.approx(12.0 / 30.0)
    assert _m.press_choices(me.build)["Glacial Cascade"] == pytest.approx(0.2)  # (12 Life/s / 60 a use)
    assert any("Life costs held" in n["label"] for n in notes)  # (no cap row: its own note)
    assert seen["Life"][0] == pytest.approx(0.0)  # (ROLES17: pass 1 takes what the held presses pay, was 12 - 30)
    _cap(me)  # (the next pass: the spend read at the lowered rate, the fit already in)
    assert me.build.press_rate_fit["Glacial Cascade"] == pytest.approx(0.4)  # (no compounding)
    assert seen["Life"][0] == pytest.approx(0.0)


def test_the_switch_off_leaves_a_mana_main_side_life_free(monkeypatch):
    me, _seen = _stand_ins(monkeypatch, on=False)
    _mods, notes = _cap(me)
    assert me.build.press_rate_fit == {} and notes == []


def test_a_life_main_shares_what_is_left_after_the_presses(monkeypatch):
    me, seen = _stand_ins(monkeypatch, life_cost_main=5.0)
    _cap(me)
    _cap(me)
    assert me.build.press_rate_fit["Glacial Cascade"] == pytest.approx(0.4)
    assert seen["Life"][0] == pytest.approx(0.0)  # (the main's Life pays nothing more: it gets 0)


def test_the_fit_clears_once_the_life_pays(monkeypatch):
    me, _seen = _stand_ins(monkeypatch)
    _cap(me)
    me.build.stats["LifeRegenRecovery"] = 40.0
    _cap(me)
    assert me.build.press_rate_fit == {} and _m.press_choices(me.build)["Glacial Cascade"] == 0.5
    assert getattr(me.build, a.PRESS_FIT_POOLS_ATTR) == {}


# ---- the pools' fits kept apart; the readers get the lower one
def _rate_self(fit=None):
    objective = SimpleNamespace(press_choices={"Glacial Cascade": 0.5})
    return SimpleNamespace(build=SimpleNamespace(objective=objective, press_rate_fit=dict(fit or {}),
                                                 press_mana_fit={}))


def test_mana_and_life_fits_combine_to_the_lower(monkeypatch):
    monkeypatch.setattr(a, "LIFE_PRESS_FIT", True)
    me = _rate_self()
    me.press_fit_now = {}  # (mana_cap's pass-start rate: both pools read their spend at it)
    a.Assumptions.press_rate_fit(me, [("Glacial Cascade", 40.0)], 32.0, 40.0)  # (Mana: x0.8)
    a.Assumptions.press_rate_fit(me, [("Glacial Cascade", 30.0)], 15.0, 30.0, pool="Life")  # (Life: x0.5)
    assert me.build.press_rate_fit["Glacial Cascade"] == pytest.approx(0.5)
    me.press_fit_now = {"Glacial Cascade": 0.5}  # (the next pass: both spends read at x0.5)
    a.Assumptions.press_rate_fit(me, [("Glacial Cascade", 20.0)], 50.0, 20.0)  # (Mana now pays it all)
    assert me.build.press_rate_fit["Glacial Cascade"] == pytest.approx(0.5)  # (Life still holds it)
    a.Assumptions.press_rate_fit(me, [("Glacial Cascade", 15.0)], 15.0, 15.0, pool="Life")  # (Life: full 30 vs 15)
    assert me.build.press_rate_fit["Glacial Cascade"] == pytest.approx(0.5)  # (the same: no compounding)


def test_the_life_pool_reads_the_rate_the_readers_used(monkeypatch):
    monkeypatch.setattr(a, "LIFE_PRESS_FIT", True)
    me = _rate_self({"Glacial Cascade": 0.5})
    me.press_fit_now = {"Glacial Cascade": 0.5}
    a.Assumptions.press_rate_fit(me, [("Glacial Cascade", 20.0)], 50.0, 20.0)  # (Mana clears its fit this pass)
    a.Assumptions.press_rate_fit(me, [("Glacial Cascade", 15.0)], 12.0, 15.0, pool="Life")
    assert me.build.press_rate_fit["Glacial Cascade"] == pytest.approx(12.0 / 30.0)  # (full 15 / 0.5, not 15 / 1)


# ---- TRAIN185A: charm_feed_step's stop path names Cancelled / PobError (a NameError before)
def test_charm_feed_step_restores_on_a_stop(monkeypatch):
    from builder.pob.pool import Cancelled
    from builder.search import charm_feed, inner

    monkeypatch.setattr(charm_feed, "charm_feed_on", lambda: True)
    monkeypatch.setattr(charm_feed, "feed_groups", lambda build: [1])

    def stop(search, until):
        raise Cancelled("stopped")
    monkeypatch.setattr(charm_feed, "charm_feed_round", stop)
    restored = []
    build = SimpleNamespace(snapshot=lambda: "snap", restore=restored.append, score=1.5)
    trace = []
    inner.charm_feed_step(SimpleNamespace(build=build), SimpleNamespace(clamp=lambda t: t), trace)
    assert restored == ["snap"] and "stopped: Cancelled" in trace[0][0]


# ---- the manager 18:12 (GEMR11, an UNDERCOUNT): a consume-all skill pressed each time its charges reach the maximum
# (Wind Serpent's Fury here: Slicing Winds joins conditions.CONSUMES_ALL["Frenzy"] with gem-10 a72ab0c10)
WSF = "Wind Serpent's Fury"
def test_consume_all_split_says_what_is_left_for_each():
    from builder.search import conditions as c

    lefts = {}
    out = c.consume_all_split({WSF: 0.0, "Other": 0.1}, "Frenzy", 0.4, 3.0, 0.0, lefts)
    assert lefts == {WSF: pytest.approx(0.3)}  # (0.4 made less the other consumer's 0.1)
    assert out[WSF][0] == 0.0  # (no press rate yet: it spends none, as before)
    assert c.consume_all_split({WSF: 0.0}, "Frenzy", 0.4, 3.0) == {
        WSF: c.consume_all_split({WSF: 0.0}, "Frenzy", 0.4, 3.0, 0.0, {})[WSF]}


def test_the_fed_rate_is_the_charges_left_over_the_maximum(monkeypatch):
    from builder.search import inner

    build = SimpleNamespace(consume_all_left={"Frenzy": {WSF: 0.3}}, stats={"FrenzyChargesMax": 3})
    rate, how = inner.charge_fed_rate(build, WSF)
    assert rate == pytest.approx(0.1) and "reach the maximum" in how
    assert inner.charge_fed_rate(build, "Sword Slash") == (0.0, "")  # (not a consume-all skill)
    assert inner.charge_fed_rate(SimpleNamespace(stats={}), WSF) == (0.0, "")  # (no charge reaches it: 0)
    monkeypatch.setattr(inner, "CONSUME_ALL_PRESS", False)
    assert inner.charge_fed_rate(build, WSF) == (0.0, "")


def test_the_fed_rate_joins_the_trials():
    from builder.search import inner

    assert inner.press_trial_rates({"speed": 0.89}, 0.0, 0.1) == (0.0, 0.1, 0.25, 0.5, 1.0, 2.0)
    assert inner.press_trial_rates({"speed": 0.89}, 0.0, 0.0) == inner.PRESS_RATES
    assert inner.press_trial_rates({"speed": 0.89}, 0.0, 3.0)[-1] == 2.0 and 0.89 in inner.press_trial_rates(
        {"speed": 0.89}, 0.0, 3.0)  # (at most its use speed)
    assert inner.press_trial_rates({"duration": 5.0, "speed": 1.0}, 0.0, 0.1) == (0.2, 0.25, 0.5, 1.0, 2.0)  # (floor)


# ---- POE2T28929 (THE USER's run1): a flat Spirit support is a wall on a group that reserves no Spirit too
def _spirit_gems(spare, monkeypatch, on=True):
    from builder.search import gems as gm

    monkeypatch.setattr(gm, "LIGHT_SPIRIT_ANY", on)
    calls = {"supportReservation": {"supports": {"Mysticism I": {"spiritFlat": 15}, "Remnant Resonance": {}}},
             "stats": {"Str": 100, "Dex": 100, "Int": 100, "SpiritUnreserved": spare}}
    me = SimpleNamespace(build=SimpleNamespace(call=lambda method, **kw: calls[method]))
    group = {"skills": [{"name": "Into the Breach", "spiritReserved": 0}]}
    return gm.Gems._reservation_adders(me, group, ["Mysticism I", "Remnant Resonance"])


def test_a_flat_spirit_support_past_the_spare_spirit_is_a_wall(monkeypatch):
    assert _spirit_gems(2, monkeypatch) == {"Mysticism I"}
    assert _spirit_gems(40, monkeypatch) == set()  # (the Spirit is there: no wall)
    assert _spirit_gems(2, monkeypatch, on=False) == set()  # (before: only a reserving group)


# ---- POE2T28934: the Mana fit's two-pass cycle when a row's uses lag a pass (the ledger's granted uses)
def _lagged_fits(monkeypatch, raw_on):
    monkeypatch.setattr(a, "PRESS_FIT_RAW", raw_on)
    monkeypatch.setattr(a, "LIFE_PRESS_FIT", True)
    lag = {"each": 0.45}  # (the uses the ledger granted last pass: the readers' rate one pass ago)

    def press_mana(self, main, found=None, skip=None):
        each = lag["each"]
        lag["each"] = _m.press_choices(self.build)["Glacial Cascade"]  # (granted next pass)
        self.build.press_mana_rows = [("Glacial Cascade", 63.0 * each)]
        self.build.press_mana_uses = [each]
        return 63.0 * each, "GC"
    monkeypatch.setattr(a.Assumptions, "press_mana", press_mana)
    monkeypatch.setattr(a.Assumptions, "press_life", lambda self, skip=None, rows=None, uses=None, infos=None: (0.0, ""))
    monkeypatch.setattr(_rec, "mom_mana_drain", lambda stats: (0.0, ""))
    monkeypatch.setattr(_m, "mana_cap_row", lambda pools, *x, **k: (1.0, None))
    objective = SimpleNamespace(press_scales={}, busy=lambda: 0.0, press_choices={"Glacial Cascade": 0.45})
    build = SimpleNamespace(stats={"ManaPerSecondCost": 10.0, "ManaRegenRecovery": 19.4},
                            call=lambda method, **kw: {"lines": []}, objective=objective,
                            press_rate_fit={"Glacial Cascade": 0.4}, press_mana_fit={})  # (a fit carried in)
    me = SimpleNamespace(build=build, mods=[])
    fits = []
    for _ in range(6):
        a.Assumptions.mana_cap(me, _m.Skill("Ice Strike", group=1, attack=True), {})
        fits.append(round(build.press_rate_fit.get("Glacial Cascade", 1.0), 4))
    return fits


def test_the_fit_settles_when_the_uses_lag_a_pass(monkeypatch):
    fits = _lagged_fits(monkeypatch, True)
    assert fits == [pytest.approx(19.4 / 28.35, abs=1e-4)] * 6  # (exact from the first pass, every pass)
    monkeypatch.setattr(press_charge, "PAY_ORDER", False)  # (ROLES17's order always reads the raw rate)
    assert _lagged_fits(monkeypatch, True) == fits
    before = _lagged_fits(monkeypatch, False)
    assert len(set(before[2:])) > 1  # (before: it never settles)
