"""ROLES18, A67-567 (AUDIT110): what a press gives is counted at the uses the build's time and Mana pay for, not at the uses
asked for (models.granted_use_rate; models.main_paid_cut for the main skill's own)."""
from types import SimpleNamespace

import pytest

from builder.preview import covenant
from builder.search import conditions, models
from builder.search.flasks import Charges, perfect_timing_rates, trigger_rate

TEXT = "Used when you release a skill with Perfect Timing"


def build_of(rows, chosen=None, fits=None, held=None, **more):
    """A stand-in build: its useRates rows by group, the search's chosen rates, the ledger's fits and the pools' holds."""
    objective = SimpleNamespace(press_scales={models.PRESS_FIT + n: f for n, f in (fits or {}).items()})
    setattr(objective, models.PRESS_CHOICES, chosen or {})
    b = SimpleNamespace(objective=objective, call=lambda method, **kw: {"rates": [rows[i] for i in kw["indices"]]}, **more)
    setattr(b, models.PRESS_MANA_HELD, held or {})
    return b


def test_a_perfect_timing_charm_reads_the_side_presses_the_mana_pays_for():
    """An OVERCOUNT: a side skill released every 4 s whose Mana covers 40% of that used the charm at the full rate."""
    rows = {2: {"index": 2, "name": "Snipe", "speed": 1.5, "cooldown": 4.0, "repeats": 1.0},
            3: {"index": 3, "name": "Rolling Slam", "speed": 0.9}}
    gain = Charges(charm=5, perfect_skills=2)
    free = perfect_timing_rates(build_of(rows, {"Rolling Slam": 0.5}), gain, [2, 3])
    assert trigger_rate(TEXT, free)[0] == pytest.approx(0.25 + 0.5)
    paid = perfect_timing_rates(build_of(rows, {"Rolling Slam": 0.5}, fits={"Snipe": 0.4}, held={"Rolling Slam": 0.1}),
                                gain, [2, 3])
    rate, how = trigger_rate(TEXT, paid)
    assert rate == pytest.approx(0.25 * 0.4 + 0.5 * 0.1) and "held to 40%" in how
    assert perfect_timing_rates(build_of(rows), gain, []) is gain


def test_a_perfect_timing_charm_reads_the_mains_paid_releases():
    """The same OVERCOUNT on the main skill: the bridge's perfectMainRate is PoB's Speed, before the cost cap's cut."""
    gain = Charges(charm=5, perfect_skills=1, perfect_main_rate=2.0)
    assert trigger_rate(TEXT, perfect_timing_rates(build_of({}), gain, []))[0] == 2.0  # (no cap published: PoB's own)
    assert trigger_rate(TEXT, perfect_timing_rates(build_of({}, main_cost_cut=0.3), gain, []))[0] == pytest.approx(0.6)
    rows = {2: {"index": 2, "name": "Snipe", "speed": 1.5, "cooldown": 4.0, "repeats": 1.0}}
    nothing = perfect_timing_rates(build_of(rows, main_cost_cut=0.0), gain, [2])  # (none paid: the side skill's are read)
    assert trigger_rate(TEXT, nothing)[0] == pytest.approx(0.25)


def test_a_perfect_timing_charm_adds_the_mains_releases_and_the_side_skills():
    """AUDIT111's A67-574 (an UNDERCOUNT): a main skill paid for 5% of 2 releases a second hid a side Snipe's one in 4 s."""
    gain = Charges(charm=5, perfect_skills=2, perfect_main_rate=2.0)
    rows = {2: {"index": 2, "name": "Snipe", "speed": 1.5, "cooldown": 4.0, "repeats": 1.0}}
    rate, how = trigger_rate(TEXT, perfect_timing_rates(build_of(rows, main_cost_cut=0.05), gain, [2]))
    assert rate == pytest.approx(0.1 + 0.25)
    assert "the main skill's Perfect Timing releases, 0.10/s" in how and "other Perfect Timing skills pressed 0.25/s" in how


def test_beidats_tribute_is_spent_by_the_spells_the_mana_pays_for(monkeypatch):
    """An UNDERCOUNT: a side Spell the Mana pays a quarter of took Beidat's stacks from the main one as if cast in full."""
    monkeypatch.setattr(conditions, "all_gems", lambda ctx: {"Spark": {"skillTypes": ["Spell"]},
                                                             "Comet": {"skillTypes": ["Spell"]}})
    rows = {2: {"index": 2, "name": "Comet", "speed": 1.0}}
    groups = [{"index": i, "gems": [{"name": n}]} for i, n in enumerate(("Spark", "Comet"), 1)]
    main = SimpleNamespace(name="Spark", group=1)
    for fits, casts in (({}, 0.8), ({"Comet": 0.25}, 0.2)):
        b = build_of(rows, {"Comet": 0.8}, fits=fits, ctx=None, groups=lambda: groups)
        assert covenant.side_spell_casts(b, main)[0] == pytest.approx(casts)
