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
    groups = [{"index": 1, "skills": [{"name": "Arc"}]}, {"index": 2, "skills": [{"name": "Spark"}]}]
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
