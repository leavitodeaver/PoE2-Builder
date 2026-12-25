"""SEARCHB49 (THE USER's Ice Shot request, POE2T37298): a rare whose time runs out is filled from the ranking already made, not thrown away.
Pure: no PoB (a stand-in scores each item by its lines)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import gear as gear_mod
from builder.search.gear import Gear
from builder.search.rares import Affix


def affix(name, kind, value, lower=None, tier=1, line=None):
    return Affix(name, name.split(".")[0], kind, tier, (line or f"+{value} worth",), tiers=8, lower=lower)


def two(name, kind, best, next_, line="+{} worth"):
    return affix(name, kind, best, affix(name + ".2", kind, next_, tier=2, line=line.format(next_)), line=line.format(best))


POOL = [two("dmg", "Prefix", 1.0, 0.8), two("fire", "Prefix", 0.6, 0.5), two("cold", "Prefix", 0.4, 0.3), two("mana", "Prefix", 0.0, 0.0, "+{}0 to maximum Mana"),
        two("speed", "Suffix", 0.5, 0.4), two("crit", "Suffix", 0.3, 0.2), two("life", "Suffix", 0.0, 0.0, "{}.5 Life Regeneration per second"),
        two("bad", "Suffix", -0.4, -0.3, "{} worth")]
LIMITS = {"Prefix": 3, "Suffix": 3}


class Pools:
    top_cap, item_level = 4, 82

    def pool(self, base):
        return POOL

    def choices(self, a, chosen):
        if a.lower is None:
            return [a]
        return [a.lower] if sum(1 for x in chosen if x.lower is not None) >= self.top_cap else [a, a.lower]


def price_of(slot, taken):
    return 0.02 * 4.0 ** sum(1 for a in taken if a.lower is not None) * 1.8 ** sum(1 for a in taken if a.lower is None)


def worth(raw):
    return sum(float(x.split()[0]) for x in raw.splitlines() if x.endswith("worth"))


@pytest.fixture
def shop():
    g = Gear.__new__(Gear)
    g.lam, g.asked = 0.0, []

    def deltas(slot, raws):
        g.asked.append(list(raws))
        return [(10.0 + worth(r), {}) for r in raws]

    g.deltas = deltas
    return g


def text(slot, base, level, taken):
    return "\n".join(["Rare Bow", *(line for a in taken for line in a.lines)])


def fill(shop, chosen=(), left=1000.0, **more):
    ranked = sorted(((10.0 + worth(text("", {}, 82, [a])), a) for a in POOL), key=lambda x: -x[0])
    chosen = list(chosen)
    return shop.ranked_fill("Weapon 1", {"name": "Bow"}, 82, Pools(), LIMITS, ranked, chosen, 10.0 + worth(text("", {}, 82, chosen)), left, text, price_of, **more)


def test_the_whole_item_from_one_what_if_call(shop):
    got, score = fill(shop)
    assert [a.id for a in got if a.group in ("dmg", "fire", "cold", "speed", "crit")] == ["dmg", "fire", "speed", "cold", "crit.2"]  # (at most 4 best tiers)
    assert score == pytest.approx(10.0 + 1.0 + 0.6 + 0.5 + 0.4 + 0.2) and len(shop.asked) == 1
    assert "life.2" in {a.id for a in got} and "bad" not in {a.group for a in got}  # (the empty suffix: a useful line that costs no score)
    assert sum(a.type == "Prefix" for a in got) == 3 and sum(a.type == "Suffix" for a in got) == 3


def test_little_money_buys_more_lines_of_the_next_tier(shop):
    got, score = fill(shop, left=0.7)
    assert price_of("", got) <= 0.7 and {a.group for a in got} >= {"dmg", "fire", "cold", "speed", "crit"} and all(a.lower is None for a in got)
    assert score == pytest.approx(10.0 + 0.8 + 0.5 + 0.3 + 0.4 + 0.2)
    assert fill(shop, left=0.01) == (None, 10.0)


def test_a_line_must_be_worth_its_price(shop):
    shop.lam = 0.5
    got, score = fill(shop)
    assert score - 0.5 * price_of("", got) > 10.0 and price_of("", got) < 1.0
    shop.lam = 1000.0
    assert fill(shop) == (None, 10.0)


def test_it_goes_on_from_the_lines_already_chosen(shop):
    got, score = fill(shop, chosen=[POOL[1], POOL[4]])
    assert got[:2] == [POOL[1], POOL[4]] and score > 11.1 and "dmg" in {a.group for a in got}
    # a full plan that scores lower than what was there is never taken
    shop.deltas = lambda slot, raws: [(1.0 if "0.6 worth" in r and len(r.splitlines()) > 3 else 10.0, {}) for r in raws]
    assert fill(shop, chosen=[POOL[1], POOL[4]])[0] is None


@pytest.fixture
def bench(monkeypatch, shop):
    """The shop with everything build_rare asks around it; `bench.now[0]` is its clock."""
    shop.now = now = [0.0]
    monkeypatch.setattr(gear_mod.clock, "now", lambda: now[0])
    monkeypatch.setattr(gear_mod, "rare_text", text)
    monkeypatch.setattr(gear_mod, "rare_price", price_of)
    monkeypatch.setattr(gear_mod, "affix_limits", lambda base: LIMITS)
    monkeypatch.setattr(gear_mod.unfinished, "note", lambda *a, **k: None)
    monkeypatch.setattr(gear_mod.unfinished, "done", lambda *a, **k: None)
    for name in ("aldur_enabled", "flux_enabled", "catalyst_enabled", "augment_effect_enabled", "serle_enabled", "astrid_enabled", "perfect_flux_enabled"):
        monkeypatch.setattr(gear_mod, name, lambda: False)
    for module in ("influence", "desecrated", "bloodforged", "alloys", "essences"):
        monkeypatch.setattr(getattr(gear_mod, module), "enabled", lambda: False)
    monkeypatch.setattr(gear_mod.desecrated, "breach_enabled", lambda: False)
    plain = gear_mod.ItemOption(name="Bow", base="Bow", type="Bow", sub_type=None, raw="Bow", unique=False, price=0.0, confidence="found", level=80)
    shop.pools, shop.pick_groups, shop.pick_mins = Pools(), {}, {}
    shop.ctx = SimpleNamespace(bases_by_name={"Bow": {"name": "Bow", "type": "Bow"}}, budget=150.0, ssf=False)
    shop.restriction = lambda slot: None
    shop.options, shop.left_for = lambda slot: [plain], lambda slot: 1000.0
    shop.drop_variant = lambda slot, base, level: base
    scored = shop.deltas

    def slow(slot, raws):
        now[0] += 0.08 * len(raws)
        return scored(slot, raws)

    shop.deltas = slow
    shop.build = SimpleNamespace(equipped={"Weapon 1": plain}, item_trial_deadline=None)
    return shop


def test_build_rare_never_ends_empty_handed_when_the_clock_runs_out(monkeypatch, bench):
    """(before: None, so the bow stayed white)"""
    shop, now = bench, bench.now
    got = shop.build_rare("Weapon 1", 0.5)
    assert got is not None and got.rare and len(got.affixes) == 6
    monkeypatch.setattr(gear_mod, "RANKED_FILL_ON", False)
    now[0] = 0.0
    assert shop.build_rare("Weapon 1", 0.5) is None
    # with time enough the fill is the old one, affix by affix
    now[0] = 0.0
    old = shop.build_rare("Weapon 1", 100.0)
    monkeypatch.setattr(gear_mod, "RANKED_FILL_ON", True)
    now[0] = 0.0
    assert shop.build_rare("Weapon 1", 100.0).raw == old.raw


@pytest.mark.parametrize("wearing", [True, False])
def test_a_rare_on_a_budget_knows_its_forced_lines_whatever_the_slot_wears(monkeypatch, bench, wearing):
    """(SEARCHB51, POE2T38605: the item worn took the name of ITEMS30's count of forced lines, so with a budget every rare
    ended the finish with a TypeError)"""
    seen = []
    monkeypatch.setattr(Pools, "last_tier", 4, raising=False)
    monkeypatch.setattr(gear_mod.tier_ladder, "fitting", lambda choices, fits: [a for a in choices if fits(a)])
    monkeypatch.setattr(gear_mod.tier_ladder, "deeper", lambda choices, fits: [])
    bench.tier_mix = lambda slot, base, level, pools, chosen, held, current, left, end: (seen.append(held), (chosen, current))[1]
    if not wearing:
        bench.build.equipped = {}
    assert bench.build_rare("Weapon 1", 100.0).rare
    assert bench.build_rare("Weapon 1", 200.0, required=lambda a: a.group == "cold").rare
    assert seen == [0, 1]


def test_a_white_slot_where_nothing_scores_still_gets_a_rare_of_useful_lines(monkeypatch, bench):
    """(POE2T37377: no affix raised the score on the belt, so the build went out with a white one)"""
    shop, scored = bench, bench.deltas
    shop.deltas = lambda slot, raws: [(10.0 - abs(s - 10.0), stats) for s, stats in scored(slot, raws)]  # (no line raises the score)
    got = shop.build_rare("Weapon 1", 100.0)
    assert got.rare and "to maximum Mana" in got.raw and "Life Regeneration" in got.raw and "worth" not in got.raw and got.price > 0
    # a slot that already holds a rare or a unique keeps it, and so does a rare asked for a rule or a base
    monkeypatch.setattr(gear_mod, "is_normal", lambda option: False)
    shop.now[0] = 0.0
    assert shop.build_rare("Weapon 1", 100.0) is None
