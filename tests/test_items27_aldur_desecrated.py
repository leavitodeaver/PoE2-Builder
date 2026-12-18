"""ITEMS27 (the manager 18 Dec 00:26, an UNDERCOUNT): the Aldur rare may carry ONE Desecrated affix too, transformed by
the rune like the rest (the rune: "Transforms all <E> modifiers on the item"; the game's Converted* Chaos twins of
Desecrated rows). Gear.aldur_desecrated with PoB's score and the prices stubbed."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import desecrated, gear as gear_mod
from builder.search.rares import Affix

ADDS = Affix("LocalAddedFire5", "LocalFireDamage", "Prefix", 1, ("Adds 20 to 37 Fire Damage",))
ADDS_OUT = Affix("LocalAddedFire5+Ire", "LocalFireDamage", "Prefix", 1, ("Adds 1 to 60 Lightning Damage",))
PEN = Affix("AbyssModGenWeaponAmanamuPrefixFirePenetration", "LocalFirePenetration", "Prefix", 1,
            ("Hits with this Weapon Penetrate 20% Fire Resistance",), desecrated="amanamu")
PEN_OUT = Affix("AbyssPen+Ire", "LocalFirePenetration", "Prefix", 1,
                ("Hits with this Weapon Penetrate 20% Lightning Resistance",), desecrated="amanamu")
CRIT = Affix("AbyssCrit", "CritChance", "Suffix", 1, ("+2% to Critical Hit Chance",), desecrated="ulaman")


class _Pool:
    def __init__(self, rows):
        self.rows = rows

    def pool(self, name):
        return list(self.rows)

    def choices(self, affix, chosen):
        return [affix]


class _Converter:
    def convert(self, affix, target):
        return {PEN.id: PEN_OUT, ADDS.id: ADDS_OUT}.get(affix.id, affix)


def _gear(monkeypatch, rows):
    g = object.__new__(gear_mod.Gear)
    g.ctx = SimpleNamespace(ssf=False, desecration_prices={})
    g.lam = 1.0
    g._aldur_converters = {0.5: _Converter()}
    g.desecrated_pools = lambda route="bone": _Pool(rows)
    g.desecration_counts = lambda base, pools, affix, kept, route: (1, 2, 3)
    # (PoB's score stubbed: 10 per Lightning line, 1 per other line)
    g.deltas = lambda slot, texts: [(sum(10 if "Lightning" in x else 1 for x in t.split("\n") if x.startswith(
        ("Adds", "Hits", "+"))), None) for t in texts]
    monkeypatch.setattr(gear_mod, "rare_text", lambda slot, base, level, affixes, runes=(): "\n".join(
        x for a in affixes for x in a.lines))
    monkeypatch.setattr(gear_mod, "rare_price", lambda slot, affixes: 0.1 * len(affixes))
    monkeypatch.setattr(desecrated, "family", lambda item_type: "weapon")
    monkeypatch.setattr(desecrated, "enabled", lambda: True)
    monkeypatch.setattr(desecrated, "craft_price", lambda item_type, market, affix, a, b, c, prices, route="bone": (
        market + 1.0, [f"desecrate for {affix.id}"]))
    return g


def _call(g, limits):
    pools = SimpleNamespace(roll=0.5)
    return g.aldur_desecrated("Weapon 1", {"name": "Wand X", "type": "Wand"}, 80, pools, limits, [ADDS], [ADDS_OUT],
                              "Ire of Aldur", "Lightning", 10 - 0.1 - 0.05, 0.05, 100.0, float("inf"))


def test_a_desecrated_line_joins_converted_by_the_rune(monkeypatch):
    g = _gear(monkeypatch, [PEN, CRIT])
    out = _call(g, {"Prefix": 3, "Suffix": 3})
    assert out is not None
    bought, converted, price, value, steps, affix = out
    assert affix is PEN and bought == [ADDS, PEN] and converted == [ADDS_OUT, PEN_OUT]  # (scored as Lightning pen)
    assert price == 0.1 + 1.0 + 0.05  # (the rare with the slot open + the Desecration route + the rune)
    assert steps == ["desecrate for " + PEN.id]


def test_a_full_side_swaps_a_modifier_out_and_a_weak_line_stays_out(monkeypatch):
    g = _gear(monkeypatch, [PEN])
    out = _call(g, {"Prefix": 1, "Suffix": 3})  # (the prefix side is full: PEN replaces the adds, 10 -> 10: no gain)
    assert out is None
    g = _gear(monkeypatch, [CRIT])
    assert _call(g, {"Prefix": 3, "Suffix": 3}) is None  # (+1 score for 1.1 div: not worth it)


def test_off_without_the_desecration_switch(monkeypatch):
    g = _gear(monkeypatch, [PEN])
    monkeypatch.setattr(desecrated, "enabled", lambda: False)
    monkeypatch.setattr(desecrated, "breach_enabled", lambda: False)
    assert _call(g, {"Prefix": 3, "Suffix": 3}) is None
