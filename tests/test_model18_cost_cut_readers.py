"""R10 MODEL18 (the manager 03:15, MODEL17's survey scratch/model17/use_rate_readers.md): the OPEN readers of the main
skill's use rate now read the Mana cost cap's cut PoB holds through the one shared path (build.main_cost_cut:
assumptions.main_use_cut, models.main_paid_cut / at_paid, models.MAIN_PAID_KEY for a pure model's stats). Each reader
at x0 / x0.5 / x1, and the deliberate exceptions (incomes the cap reads) at the full pace. Pure: stand-in builds."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, models
from builder.search.assumptions import Assumptions

CUTS = [0.0, 0.5, 1.0]


class Fake(SimpleNamespace):
    """A stand-in build: `stats` for every stats call, `rates` {group index: [useRates rows]}, `sets` for setRates."""

    def call(self, method, **kw):
        if method == "stats":
            return dict(self.stats)
        if method == "useRates":
            return {"rates": [r for i in kw.get("indices") or [] for r in self.rates.get(i, [])]}
        if method == "setRates":
            return {"sets": list(getattr(self, "sets", []))}
        if method == "groups":
            return {"groups": self.group_list, "mainSocketGroup": 1}
        return {}

    def groups(self):
        return self.group_list


def _fake(cut, **kw):
    base = dict(main_cost_cut=cut, main_cost_cut_of=("Arc", 1), stats={"Speed": 2.0, "HitChance": 100.0},
                rates={}, group_list=[], objective=SimpleNamespace(busy=lambda: 0.0, press_scales={}))
    base.update(kw)
    return Fake(**base)


@pytest.mark.parametrize("cut", CUTS)
def test_the_shared_reading(cut):
    b = _fake(cut)
    assert models.main_paid_cut(b) == pytest.approx(cut)
    assert models.main_paid_cut(SimpleNamespace()) == 1.0  # (no pass yet: no cut)
    assert models.at_paid(b, {"Speed": 2.0, "HitSpeed": 4.0}) == pytest.approx({"Speed": 2.0 * cut, "HitSpeed": 4.0 * cut})
    assert assumptions.main_use_cut(b) == pytest.approx(cut)


@pytest.mark.parametrize("cut", CUTS)
def test_skill_hits_cuts_the_main_row_only(cut):
    groups = [{"index": 1, "skills": [{"name": "Arc"}]}, {"index": 2, "skills": [{"name": "Spark"}], "fullDPS": True}]
    b = _fake(cut, group_list=groups, rates={1: [{"name": "Arc", "speed": 2.0, "HitChance": 100}],
                                             2: [{"name": "Spark", "speed": 3.0, "HitChance": 100}]})
    assert assumptions._skill_hits(b, groups[0], 1, {})[0] == pytest.approx(2.0 * cut)  # (event triggers, Shred ...)
    assert assumptions._skill_hits(b, groups[1], 1, {})[0] == pytest.approx(3.0)  # (a side skill: its own rate)


@pytest.mark.parametrize("cut", CUTS)
def test_skill_rate_main_branch_reads_the_paid_key(cut):
    main = models.Skill("Arc", group=1)
    stats = {"Speed": 2.0, models.MAIN_PAID_KEY: cut}
    assert models._skill_rate(main, stats, main, {})[0] == pytest.approx(2.0 * cut)  # (Volt, Vruun, Uhtred, Frost Bomb)
    assert models._pob_rate(main, stats, main, {})[0] == pytest.approx(2.0 * cut)  # (Rising Tempest's row)
    assert models._skill_rate(main, {"Speed": 2.0}, main, {})[0] == pytest.approx(2.0)  # (unset: PoB's Speed)


@pytest.mark.parametrize("cut", CUTS)
@pytest.mark.parametrize("palm", [assumptions.crackling_palm, assumptions.gelid_palm])
def test_palm_bolts_at_the_paid_hits(cut, palm):
    name = conditions.CRACKLING_PALM if palm is assumptions.crackling_palm else assumptions.GELID_PALM
    label = "Bolt" if palm is assumptions.crackling_palm else assumptions.GELID_PALM_SET
    b = _fake(cut, group_list=[{"index": 2, "enabled": True, "skills": [{"name": name}]}],
              stats={"Speed": 2.0, "HitChance": 100.0, "LedgerUnarmedMelee": 1.0},
              sets=[{"label": label, "TotalDPS": 0, "AverageDamage": 100.0}])
    dps, _ = palm(b)
    assert dps == pytest.approx(200.0 * cut)  # (before: 200 whatever the cap held)


@pytest.mark.parametrize("cut", CUTS)
def test_consume_gain_at_the_paid_hits(cut):
    b = _fake(cut, ctx=SimpleNamespace(all_gems={"Siphoning Strike": {"description": "Consume a Shock"}}))
    got = conditions.consume_gain(b, "Siphoning Strike", 0.5, "of its hits Consume a Shock")
    assert got["Consume a Shock"][0] == pytest.approx(2.0 * 0.5 * cut)


@pytest.mark.parametrize("cut", CUTS)
def test_spell_crits_recently_at_the_paid_casts(cut):
    b = _fake(cut, stats={"Speed": 2.0, "HitChance": 100.0, "CritChance": 50.0})
    got, _ = Assumptions.spell_crits_recently(SimpleNamespace(build=b), 4.0, {"Spell"})
    assert got == pytest.approx(2.0 * 0.5 * 4.0 * cut)


@pytest.mark.parametrize("cut", CUTS)
def test_side_uses_cut_except_for_the_cap_incomes(cut):
    me = SimpleNamespace(build=_fake(cut))
    assert Assumptions.side_uses(me, "Arc", 1, "Arc")[0] == pytest.approx(2.0 * cut)  # (Bitter Dead's rune)
    # (Mana Drain / Feast of Flesh / Descent: build.extra_income, an income the cap reads: the full pace, A67-178)
    assert Assumptions.side_uses(me, "Arc", 1, "Arc", paid=False)[0] == pytest.approx(2.0)


@pytest.mark.parametrize("cut", CUTS)
def test_corpse_demand_at_the_paid_uses(cut, monkeypatch):
    seen = {}
    monkeypatch.setattr(models, "corpses_consumed", lambda consumers, supply, how: seen.setdefault("c", consumers)
                        and (0.0, ""))
    monkeypatch.setattr(models, "add_corpses_note", lambda stats: "")
    monkeypatch.setattr(models, "corpse_supply", lambda present, stats: (0.0, ""))
    monkeypatch.setattr(models, "add_corpse_rate", lambda stats: 0.0)
    main = models.Skill("Arc", group=1)
    main.corpses = True
    Assumptions.corpses_consumed(SimpleNamespace(build=_fake(cut)), [main], main, {"Speed": 2.0})
    assert seen["c"][0][1] == pytest.approx(2.0 * cut)


@pytest.mark.parametrize("cut", CUTS)
def test_siphon_freezes_at_the_paid_hits(cut, monkeypatch):
    seen = {}
    monkeypatch.setattr(assumptions, "siphon_freezes", lambda stats, chances=None: seen.setdefault("s", stats)
                        and (0.0, "", {}))
    b = _fake(cut)
    b.call = lambda method, **kw: ({"Speed": 2.0, "HitChance": 100.0} if method == "stats" else
                                  {"skills": []} if method == "activeSkills" else {})
    assumptions.siphon_rates(b)
    assert seen["s"]["Speed"] == pytest.approx(2.0 * cut)


@pytest.mark.parametrize("cut", CUTS)
def test_a_storm_mains_hits_a_use_at_its_paid_casts(cut):
    # one storm's 4 hits/s for 3 s each; PoB's 1 cast/s overlaps them (3 up at once, one counts): at x0.2 a storm is
    # up 0.6 of the fight, so the hits are 4 x 0.6 = 2.4/s, not x0.2 of PoB's 4 (0.8/s: the cut on the overlap)
    stats = {"Speed": 1.0, "HitSpeed": 4.0, "HitTime": 0.25, "Duration": 3.0}
    paid = {**stats, "Speed": 1.0 * max(cut, 0.2)}
    per = conditions.timed_hits_per_use("Firestorm", paid, None)
    total = per * paid["Speed"]
    expect = 4.0 * min(1.0, paid["Speed"] * 3.0)
    assert total == pytest.approx(expect)


# ---- pass 2 (the manager 03:41): the Heavy Stun callers, the untagged Mana incomes, the gem-stat models ----

from builder.search import recovery  # noqa: E402


@pytest.mark.parametrize("cut", CUTS)
def test_at_paid_share_cuts_once(cut):
    b = _fake(cut)
    plain = {"Speed": 2.0, "HitChance": 100.0}
    assert models.hits_per_second(models.at_main_share(models.at_paid_share(b, plain))) == pytest.approx(2.0 * cut)
    shared = {**plain, "_main_share": 0.5}  # (main_time_share has the cut in it already: unchanged)
    assert models.at_paid_share(b, shared) is shared


@pytest.mark.parametrize("cut", CUTS)
def test_the_paid_key_is_read_once(cut):
    stats = {"Speed": 2.0, models.MAIN_PAID_KEY: cut}
    assert models.main_paid_of(stats) == pytest.approx(cut)
    assert models.own_uses(None, stats)[0] == pytest.approx(2.0 * cut)  # (Sacrifice / Minion Pact's uses)
    cut_once = models.at_cost_cut(stats, cut)
    assert models.own_uses(None, cut_once)[0] == pytest.approx(2.0 * cut)  # (at_cost_cut clears the key: not twice)
    assert models.main_paid_of({"Speed": 2.0}) == 1.0


@pytest.mark.parametrize("cut", CUTS)
def test_inexorable_and_drenched_read_the_paid_key(cut):
    # Inexorable Critical Renewal's crit clock and Thunderstorm's Drenched coverage take the main's uses off the key
    import inspect
    src = inspect.getsource(models.inexorable_model) + inspect.getsource(models.drenched_model)
    assert src.count("main_paid_of(stats)") >= 2


def test_fluke_tags_the_mains_own_row():
    rows = recovery.fluke_refund([("Arc", 40.0, 2.0, "main"), ("Spark", 20.0, 3.0, "triggered")], main="Arc")
    assert [r.main for r in rows] == [1.0, 0.0]
    income = recovery.Income()
    recovery.extra_income(income, rows)
    assert income.main_hit.get("ManaExtraIncome") == pytest.approx(rows[0].per_second)  # (survival's paid share)


@pytest.mark.parametrize("main_kills", [0.0, 0.5, 1.0])
def test_kill_loss_tags_the_mains_own_kills(main_kills):
    income = recovery.Income()
    recovery.kill_loss_income(income, ["Lose 1% of maximum Mana on Kill"], 1000.0, 0.0, (0.0, 1.0, ""),
                              main_kills=main_kills)
    lost = -income.rates["ManaLostOnKill"]
    assert lost == pytest.approx(10.0)  # (the cap's loss at the full pace)
    assert income.main_hit.get("ManaLostOnKill", 0.0) == pytest.approx(-10.0 * main_kills)
