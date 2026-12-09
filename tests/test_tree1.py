"""(R10 TREE1) Pure tests for the TREE lane's 1.0 changes (the passive tree overhaul and jewels): no PoB."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import jewels as module


def fake_jewels(ssf: bool = True) -> SimpleNamespace:
    return SimpleNamespace(ctx=SimpleNamespace(ssf=ssf, payload={}), pools=SimpleNamespace(item_level=82))


def test_1_0_fractured_contempt_line_closes_the_time_lost_four_mod_craft_shapes(monkeypatch):
    """(1.0.0 line 1521, OVERCOUNT) Ancient Potent Liquid Contempt's "+1 ... Allowed" line is Fractured in 1.0: it can't be
    removed, so the 1 + 3 + radius and 3 + 1 + resist shapes are no longer offered or priced; the emotion-alone shapes stay.
    0.5 rules keep every shape."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert module.RADIUS_SHAPES[0] == {"Prefix": 1, "Suffix": 3} and module.RESIST_SHAPES[0] == {"Prefix": 3, "Suffix": 1}
    assert module.contempt_route_shapes(module.RADIUS_SHAPES) == ({"Prefix": 1, "Suffix": 2},)
    assert module.contempt_route_shapes(module.RESIST_SHAPES) == ({"Prefix": 2, "Suffix": 1},)
    base = {"name": "Time-Lost Sapphire"}
    assert module.Jewels.radius_rare(fake_jewels(), base, module.RADIUS_SHAPES[0], (0.0, [], [])) is None
    assert module.Jewels.radius_rare(fake_jewels(), base, module.RESIST_SHAPES[0], (0.0, [], []), "resist") is None
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert module.contempt_route_shapes(module.RADIUS_SHAPES) == module.RADIUS_SHAPES
    assert module.contempt_route_shapes(module.RESIST_SHAPES) == module.RESIST_SHAPES


def test_1_0_melancholy_craft_gives_large_radius_and_its_small_passive_reduction(monkeypatch):
    """(1.0.0 lines 1430 / 1520, OVERCOUNT) Ancient Potent Liquid Melancholy in 1.0: "Upgrades Radius to Large" (was Very
    Large) and "25% reduced effect of Small Passive Skills in Radius"; the 0.5 rules keep the 0.5 craft."""
    from builder.search import rares

    monkeypatch.delenv("POE2_RULES", raising=False)
    mod = {"id": rares.RADIUS_CRAFT, "group": "JewelRadius", "type": "Prefix", "1": "Upgrades Radius to Very Large"}
    fake = SimpleNamespace(pools=SimpleNamespace(mods=[mod]))
    affix = module.Jewels.radius_affix(fake)
    assert affix.lines == ("Upgrades Radius to Large", "25% reduced Effect of Small Passive Skills in Radius")
    assert rares.radius_craft_label() == "Large"
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert module.Jewels.radius_affix(fake).lines == ("Upgrades Radius to Very Large",)
    assert rares.radius_craft_label() == "Very Large"


def test_1_0_small_passive_penalty_is_a_quarter_of_the_non_attribute_small_passives_and_never_counted_twice():
    """(1.0.0 line 1520; RESEARCH101 R101-28) The penalty is what PoB's mirror "25% increased Effect of Small Passive Skills
    in Radius" adds (PoB scales only non-attribute Small Passives with it, as the game's definition reads), only when PoB
    scores the reduction line as nothing; none without it."""
    line = module.MELANCHOLY_10_LINES[1]
    raw = "Rarity: Rare\nOptimizer Jewel\nTime-Lost Sapphire\nUpgrades Radius to Large\n" + line
    assert module.SMALL_MIRROR_LINE == "25% increased Effect of Small Passive Skills in Radius"

    def fake(scores):
        def item_deltas(cases):
            out = []
            for case in cases:
                text = case["raw"]
                key = "mirror" if module.SMALL_MIRROR_LINE in text else ("held" if line in text else "dropped")
                out.append((scores[key], {}))
            return out
        return SimpleNamespace(build=SimpleNamespace(item_deltas=item_deltas))

    ignored = fake({"held": 100.0, "dropped": 100.0, "mirror": 110.0})
    assert abs(module.Jewels.small_passive_penalty(ignored, "Jewel 1", raw) - 10.0) < 1e-9
    read = fake({"held": 90.0, "dropped": 100.0, "mirror": 110.0})  # (a PoB that reads the line: already scored)
    assert module.Jewels.small_passive_penalty(read, "Jewel 1", raw) == 0.0
    assert module.Jewels.small_passive_penalty(ignored, "Jewel 1", raw.replace("\n" + line, "")) == 0.0

def test_1_0_the_adorned_rolls_stop_at_127(monkeypatch):
    """(1.0.0 line 503, WRONG-OFFER) The Adorned's magic-jewel line rolls 13-127% in 1.0 (was 0-150%): no 130% offer; the
    top offer is 127%. 0.5 rules keep 100 / 130."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert set(module.adorned_rolls()) == {100, 127} and max(module.adorned_rolls()) <= 127
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert set(module.adorned_rolls()) == {100, 130}


def test_1_0_the_bench_is_the_forgemasters_bench(monkeypatch):
    """(1.0.0 line 1654) The Reforging Bench is renamed the Forgemaster's Bench in 1.0; the shown route says so."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert module.bench_name() == "Forgemaster's Bench"
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert module.bench_name() == "Reforging Bench"


def test_1_0_jewel_radii_are_30_percent_smaller_in_pob():
    """(1.0.0 line 1514, OVERCOUNT; real PoB) "The effect Radius of all Jewels that modify Passives in a radius has been lowered
    by 30%": under the 1.0 rules the bridge scales PoB's 0.5 radii by 0.7, PoB's own radius sets and the bridge's model agree,
    and the 2b75b reference's socket 7960 reaches about half its 0.5 passives (probes POE2T15306 / 15307: Very Large 88 -> 47,
    Small 43 -> 18)."""
    import faulthandler
    import os

    from builder import ROOT
    from builder.pob import codes
    from builder.pob.engine import PobEngine

    held = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = "1.0"
    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        engine = PobEngine()
    finally:
        if held is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = held
    try:
        scale = engine.call("radiusScale")
        assert scale["scale"] == 0.7
        # (R101-29) rings: the headline cuts both edges x 0.7; the ROW keeps the 0.5 ring (PoB 0.5 rings 650-950, 800-1100, ...; x 1.2)
        assert scale["rings"] and all(abs(r["inner"] - 0.7 * r["rowInner"]) < 1e-6 and abs(r["outer"] - 0.7 * r["rowOuter"])
                                      < 1e-6 and r["rowInner"] < r["rowOuter"] for r in scale["rings"])
        assert abs(scale["rings"][1]["rowInner"] - 800 * 1.2) < 1e-6 and abs(scale["rings"][1]["inner"] - 560 * 1.2) < 1e-6
        xml = codes.decode((ROOT / "benchmarks" / "reference" / "2b75b.txt").read_text(encoding="utf-8").strip())
        engine.call("loadXml", xml=xml)
        sockets = [n["id"] for n in engine.call("allocatedNodes")["nodes"] if n["type"] == "Socket"]
        assert 7960 in sockets
        counts = {}
        for index in range(1, 5):
            same = engine.call("enlargedRadius", socket=7960, index=index, percent=0)
            assert same["ids"] == same["base"]
            counts[index] = len(same["base"])
        print("PROBE radius 1.0", counts)
        assert counts[1] < counts[2] <= counts[3] < counts[4] and 0.35 * 88 <= counts[4] <= 0.65 * 88
        # (AUDIT67 A67-30) a rules switch after start: the bridge follows BRIDGE_RULES10 (the engine sets it from
        # builder.rules10 before each call once ITEMS1's helper is in): 0.5's radius back, then 1.0's again
        def very_large() -> int:
            return len(engine.call("enlargedRadius", socket=7960, index=4, percent=0)["base"])

        engine.lua.run("BRIDGE_RULES10 = false", "tree1_rules05")
        assert engine.call("radiusScale")["scale"] == 1 and very_large() > 1.5 * counts[4] and not engine.call("radiusScale")["rings"][0].get("rowInner")
        engine.lua.run("BRIDGE_RULES10 = true", "tree1_rules10")
        assert engine.call("radiusScale")["scale"] == 0.7 and very_large() == counts[4]
    finally:
        if enabled:
            faulthandler.enable()


def test_1_0_the_effect_craft_is_a_labelled_row_not_the_headline(monkeypatch):
    """(1.0.0 line 1521; RESEARCH101 R101-1; the manager's ruling of 8 Dec: the lower reading leads) Under 1.0 the 0.5
    4-mods + effect craft is not offered as a headline jewel; the crafted jewel shows as a labelled row; one constant flips
    it on 11 Dec; the 0.5 rules keep it."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert module.PLAIN_CONTEMPT_FRACTURED_10 and not module.effect_craft_open()
    monkeypatch.setattr(module, "PLAIN_CONTEMPT_FRACTURED_10", False)
    assert module.effect_craft_open()
    monkeypatch.setattr(module, "PLAIN_CONTEMPT_FRACTURED_10", True)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert module.effect_craft_open()
    from builder.search.context import ItemOption

    option = ItemOption("Rare Jewel", "Sapphire", "Jewel", None, "Rarity: Rare", False, 1.0, "estimate", 0, rare=True)
    row = module.effect_craft_row(option, "Sapphire: 20% increased Spell Damage", 1234.5)
    assert row.craft_route[-1].startswith("ROW (1.0.0 line 1521") and "Ancient Liquid Contempt" in row.craft_route[-1]
    assert "Sapphire: 20% increased Spell Damage" in row.craft_route[-1] and "+1234" in row.craft_route[-1]
    assert row.raw == option.raw and row.price == option.price


def test_the_adorned_roll_writes_only_its_magic_jewel_line():
    """(AUDIT67 A67-10) The roll regex takes the Corrupted MAGIC jewel line only (PoB's two-line text and 1.0's capitals),
    never 1.0's Corrupted Rare jewel line (1.0.0 line 504)."""
    text = ("(0-150)% increased Effect of Jewel Socket Passive Skills\ncontaining Corrupted Magic Jewels\n"
            "(3-29)% Increased Effect of Jewel Socket Passive Skills Containing Corrupted Rare Jewels")
    out = module.ADORNED_RANGE.sub("127% increased Effect of Jewel Socket Passive Skills", text)
    assert out.splitlines()[0] == "127% increased Effect of Jewel Socket Passive Skills"
    assert out.splitlines()[2].startswith("(3-29)%")
    capital = "(13-127)% Increased Effect of Jewel Socket Passive Skills Containing Corrupted Magic Jewels"
    assert module.ADORNED_RANGE.search(capital)


def test_1_0_removed_ascendancy_passives_are_never_allocated(monkeypatch):
    """(1.0.0 lines 750 / 763 / 792) Gore Spike, Bringer of Flame, Grinning Immolation, Seething Body and Inner Turmoil are
    removed in 1.0: ascendancy_round drops allocations holding them under the 1.0 rules; the 0.5 rules keep them."""
    from builder.search import tree

    names = ["Gore Spike", "Bringer of Flame", "Grinning Immolation", "Seething Body", "Inner Turmoil", "Sanguimancy"]
    nodes = {i: {"name": name} for i, name in enumerate(names, 1)}
    adjacency = {i: [] for i in nodes}
    assert tree.REMOVED_ASCENDANCY_10 == frozenset(names[:5])
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert tree.removed_10(adjacency, nodes) == {1, 2, 3, 4, 5}
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert tree.removed_10(adjacency, nodes) == set()

def _affix(name: str, kind: str, odds: float, crafted: bool = False):
    from builder.search.rares import Affix

    return Affix(name, name, kind, 1, (f"10% increased {name}",), crafted=crafted, odds=odds, side_odds=odds * 2)


def _materials() -> dict:
    from builder.data import rare_prices

    return {m: 1.0 for m in rare_prices.CRAFT_MATERIALS} | {"Omen of Sinistral Erasure": 1.0, "Omen of Dextral Erasure": 1.0}


def test_1_0_fractured_shape_is_priced_by_the_contempt_route_without_removal_or_effect_steps():
    """(R101-1's shape (a); the manager's ruling of 8 Dec) 3 prefixes + 1 suffix + the kept "+1 Prefix Modifier allowed"
    line, priced by the 0.5 craft's first steps only: Contempt opens the third prefix, Chaos Orbs roll the rest; no Erasure
    Omen, no Potent Liquid Ferocity (the line stays: Fractured in 1.0)."""
    chosen = [_affix("A", "Prefix", 0.1), _affix("B", "Prefix", 0.05), _affix("C", "Prefix", 0.2), _affix("D", "Suffix", 0.1),
              _affix("Plus", "Suffix", 0.0, crafted=True)]
    made = module.contempt_route(chosen, _materials(), lambda keep: 5.0)
    assert made is not None
    items = {st["item"] for st in made["steps"]}
    assert "Potent Liquid Contempt" in items and "Potent Liquid Ferocity" not in items
    assert not any("Erasure" in item for item in items)
    assert not any(st["step"].startswith(module.CONTEMPT_SKIPS) for st in made["steps"])
    assert abs(made["total"] - (5.0 + sum(st["cost"] for st in made["steps"]))) < 1e-9
    assert made["low"] <= made["total"] <= made["high"]
    assert module.contempt_route([a for a in chosen if not a.crafted], _materials(), lambda keep: 5.0) is None


def test_1_0_emotion_shape_price_is_two_tries_of_the_jewel_and_ferocity(monkeypatch):
    """(R101-1's shape (b)) 2 prefixes + 1 suffix + the effect line by Potent Liquid Ferocity alone: EMOTION_TRIES x (the
    jewel + one Ferocity), the market price beside it; the "fractured" route names Fractured under reading (a) only."""
    from builder.data import rare_prices
    from builder.search import jewels as jewels_module

    monkeypatch.setattr(rare_prices, "active", lambda: SimpleNamespace(materials={**_materials(), "Potent Liquid Ferocity": 3.0}))
    monkeypatch.setattr(jewels_module, "rare_price", lambda slot, affixes: 4.0)
    monkeypatch.setattr(jewels_module, "rare_text", lambda *args: "Rarity: Rare")
    fake = fake_jewels(ssf=False)
    effect = _affix("Effect", "Suffix", 0.0, crafted=True)
    chosen = [_affix("A", "Prefix", 0.1), _affix("B", "Prefix", 0.05), _affix("D", "Suffix", 0.1), effect]
    price, option = module.Jewels.contempt_rare(fake, {"name": "Sapphire"}, {"Prefix": 2, "Suffix": 1},
                                                (1.0, chosen, chosen[:3]), ("emotion", "Prefix", 50.0))
    assert price == module.EMOTION_TRIES * (4.0 + 3.0)
    assert "Potent Liquid Ferocity" in option.craft_route[0] and "market model's price" in option.craft_route[0]
    assert "provisional" in option.craft_route[0]
