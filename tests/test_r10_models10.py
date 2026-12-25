"""R10 MODEL10: models for 1.0 tree lines PoB can't read (builder/search/r10_models10.py). Pure tests."""
import math
import re
from types import SimpleNamespace

import pytest


class _Lines:
    """A stand-in build whose sourceLines are `lines` and whose PoB stats are `stats`."""

    def __init__(self, lines, stats=None):
        self.lines, self.stats = lines, stats or {}

    def call(self, name, **kw):
        if name == "sourceLines":
            return {"lines": [{"text": t} for t in self.lines]}
        if name == "stats":
            return {k: self.stats.get(k) for k in kw.get("fields") or []}
        if name == "groups":
            return {"groups": []}
        raise KeyError(name)


def test_crit_only_armour_break_at_the_main_skills_crit_share():
    from builder.search import conditions, r10_models10

    line = "Critical Hits Break 25% increased Armour"
    inc, how = r10_models10.crit_break_increase([line, line], {"CritChance": 40.0})
    assert inc == pytest.approx(20.0) and "40%" in how and "1.0 PREVIEW" in how
    assert r10_models10.crit_break_increase([line], {})[0] == 0.0  # (no crits: 0)
    assert r10_models10.crit_break_increase(["Break 25% increased Armour"], {"CritChance": 40.0}) == (0.0, "")
    scale, how = conditions.break_amount_scale([line, "Break 20% increased Armour"], {"CritChance": 40.0})
    assert scale == pytest.approx(1.3)  # (20% + 25% x 0.4)
    assert conditions.break_amount_scale([line], {})[0] == pytest.approx(1.0)  # (the other groups: none)


def test_buried_blade_limit_lifts_blade_plunges_channel_and_the_blades_alive():
    from builder.preview import plunge
    from builder.search import r10_models10

    lines = ["+3 to Buried Blade Limit", "+1 to Buried Blade Limit", "+1 to Buried Blade Limit"]
    assert r10_models10.blade_limit_bonus(lines) == 5
    assert r10_models10.blade_limit_bonus(["Buried Blade Limit"]) == 0
    # (limit 15: 5 plunges make 15 Blades, 12 primed: 33 units (x2.5 primed, 1.0) over 5 attack times beats the
    # 10-limit's best 6.0)
    assert plunge.channel_units(5, 15) == 33
    assert plunge.best_channel(2.0, 15)[1] > plunge.best_channel(2.0)[1]
    main, stats = SimpleNamespace(name="Blade Plunge"), {"AverageHit": 1000.0, "Speed": 2.0, "HitChance": 100.0}
    base = plunge.plunge_model(None, main, stats)[2]
    with_lines = plunge.plunge_model(_Lines(lines), main, stats)
    assert with_lines[2] > base and "Buried Blade Limit" in with_lines[1][0]["basis"]
    assert plunge.plunge_model(_Lines([]), main, stats)[2] == pytest.approx(base)  # (no line: unchanged)


def test_heavy_drinker_1_0_reads_the_whole_recovery_a_use():
    from builder.search import r10_models10, recovery

    new = "Life Flasks applied to you grant Guard for 4 seconds equal to 8% of the Life Recovery they apply"
    old = "Life Flasks applied to you grant Guard for 4 seconds equal to 8% of the Life Recovery per Second they apply"
    m = r10_models10.DRINKER_GUARD_10.match(new)
    assert m and not recovery.DRINKER_GUARD.match(new)
    assert r10_models10.drinker_amount(m, 1000.0, 4.0)[0] == pytest.approx(80.0)
    m_old = recovery.DRINKER_GUARD.match(old)
    assert r10_models10.drinker_amount(m_old, 1000.0, 4.0)[0] == pytest.approx(20.0)  # (0.5: 8% of 250 a second)


def test_totem_slowing_potency_while_a_totem_is_out():
    from builder.search import assumptions, r10_models10, recovery

    line = "50% reduced Slowing Potency of Debuffs on You while you have a Totem"
    assert r10_models10.totem_slow_texts([line, "x"], 1.0) == ["50% reduced Slowing Potency of Debuffs on You", "x"]
    assert r10_models10.totem_slow_texts([line, "x"], 0.0) == ["x"]
    assert recovery.SLOW_POTENCY.match(r10_models10.totem_slow_texts([line], 1.0)[0])
    texts, how = assumptions.charm_slow_texts(_Lines([], {"TotemLife": 900.0}), [line])
    assert texts == ["50% reduced Slowing Potency of Debuffs on You"] and "totem" in how
    texts, how = assumptions.charm_slow_texts(_Lines([], {"TotemLife": 0}), [line])
    assert texts == [] and "none beside it" in how  # (MISSING7 15: a totem beside the main skill is read now)


def test_the_ledger_routes_each_line_to_its_model_and_drops_pobs_parse():
    from builder.ledger import entries, model_entry

    lines = {
        "Critical Hits Break 25% increased Armour": "tree10-models-crit-armour-break",
        "+3 to Buried Blade Limit": "tree10-models-buried-blade-limit",
        "+1 to Buried Blade Limit": "tree10-models-buried-blade-limit",
        "Life Flasks applied to you grant Guard for 4 seconds equal to 8% of the Life Recovery they apply":
            "tree10-models-heavy-drinker-1-0",
        "50% reduced Slowing Potency of Debuffs on You while you have a Totem": "tree10-models-totem-slow-potency",
    }
    for line, eid in lines.items():
        assert model_entry(line).id == eid, line
    ours = [e for e in entries() if e.id.startswith("tree10-models-")]
    assert all(e.raw.get("replace") == [] for e in ours)
    # (each regex in the module matches exactly its entry's lines)
    for e in (e for e in ours if e.id in lines.values()):
        assert re.search(e.raw["match"], next(t for t, i in lines.items() if i == e.id))


def test_the_tree_hands_pob_nothing_for_these_lines():
    from builder.ledger import translate

    for line in ("Critical Hits Break 25% increased Armour", "+3 to Buried Blade Limit",
                 "Life Flasks applied to you grant Guard for 4 seconds equal to 8% of the Life Recovery they apply",
                 "50% reduced Slowing Potency of Debuffs on You while you have a Totem"):
        entry, lines = translate(line)
        assert entry.id.startswith("tree10-models-") and lines == [], line


def test_harmony_withins_1_0_totem_cost_efficiency_stands_down_on_tree_1_0(monkeypatch):
    """(AUDIT77 A67-133) GGG's export puts the line on Unnamed Heartwood, not Harmony Within: on PoB's tree 1_0 the
    model adds none (the node's own line is read there); on the 0.5 tree under the 1.0 rules it still adds it."""
    from builder import rules10
    from builder.pob import tree10
    from builder.search import models

    class Inp:
        def has(self, name):
            return True

        def condition(self, name, default):
            return []

    def eff(mods):
        return [m for m in mods if m.get("line") == "1% increased Cost Efficiency"]

    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(tree10, "active", lambda: False)
    assert eff(models.harmony_model(Inp(), {"ManaUnreserved": 10, "Life": 100}, "Fireball")[0])
    monkeypatch.setattr(tree10, "active", lambda: True)
    mods, notes = models.harmony_model(Inp(), {"ManaUnreserved": 10, "Life": 100}, "Fireball")
    assert not eff(mods) and not any("Cost Efficiency" in n["label"] for n in notes)


def test_impale_surpassing_extraction_scales_the_extracting_share_after_the_1_0_cap():
    from builder.search import models, r10_models10

    mods = r10_models10.impale_extra_mods(["15% Surpassing chance to extract an additional Impale",
                                           "25% Surpassing chance to extract an additional Impale"])
    assert mods and mods[0]["name"] == "LedgerImpaleExtraExtract" and mods[0]["value"] == 40
    assert models.impale_mods(["15% Surpassing chance to extract an additional Impale"])[-1]["value"] == 15
    row = {"AverageHit": 100.0, "TotalDPS": 200.0, "CritChance": 0.0, "LedgerImpaleExtract": 1.0,
           "LedgerImpaleExtractEach": 1.4}
    assert models.impale_parts(row)["extract"] == pytest.approx(1.4)
    assert models.impale_parts({**row, "LedgerImpaleExtractEach": None})["extract"] == pytest.approx(1.0)


def test_impales_on_the_boss_and_the_per_impale_lines(monkeypatch):
    from builder import rules10
    from builder.search import r10_models10

    monkeypatch.setattr(rules10, "on", lambda: True)
    lines = ["You can apply +2 Maximum Impales on targets", "You can apply +5 Maximum Impales on targets"]
    assert r10_models10.impale_limit(lines) == 27
    assert r10_models10.impales_on_target(0.0, 1.0, 20) == 0.0
    assert r10_models10.impales_on_target(2.0, 1.0, 20) == 20  # (more inflicted than Extracted: the stack fills)
    assert r10_models10.impales_on_target(0.5, 2.0, 20) == pytest.approx(0.25)
    texts = lines + ["4% increased Impale Magnitude per Impale you have extracted in the past 8 seconds, up to 40%",
                     "1% increased Magnitude of Poison you inflict per Impale on target",
                     "2% increased Magnitude of Curses you inflict on targets per Impale on them up to 20%"]
    mods, how = r10_models10.impale_stack_mods(texts, 2.0, 1.0)
    got = {m["name"]: m["value"] for m in mods}
    assert got == {"ImpaleEffect": 32, "AilmentMagnitude": 27, "CurseEffect": 20}  # (1 a second x 8 x 4%; 27 x 1%; cap)
    assert "Impales on the boss 27.00" in how
    assert r10_models10.impale_stack_mods(lines, 2.0, 1.0) == ([], "")  # (the limit alone moves nothing)


def test_the_impale_lines_route_to_the_impale_model():
    from builder.ledger import model_entry, translate

    for line, eid in {
            "15% Surpassing chance to extract an additional Impale": "tree10-models-impale-surpassing-extract",
            "You can apply +2 Maximum Impales on targets": "tree10-models-impale-maximum",
            "4% increased Impale Magnitude per Impale you have extracted in the past 8 seconds, up to 40%":
                "tree10-models-impale-per-extracted",
            "1% increased Magnitude of Poison you inflict per Impale on target": "tree10-models-poison-per-impale",
            "2% increased Magnitude of Curses you inflict on targets per Impale on them up to 20%":
                "tree10-models-curse-per-impale"}.items():
        assert model_entry(line).id == eid and translate(line)[1] == [], line


def test_mana_flask_removals_join_the_ignite_and_shock_removals():
    from builder.search import boss_hits, r10_models10

    lines = ["Remove Ignite on you when you use a Mana Flask", "Remove Shock on you when you use a Mana Flask"]
    rates = lambda: {"Mana": (0.25, "test"), "Life": (1.0, "test")}  # noqa: E731
    got = r10_models10.flask_removals({"Ignite": (0.5, "your next Warcry (x)")}, lines, rates)
    # (MODEL11: Ignite is MECHD34's reader, ecca9a18f: left as it came, never counted twice)
    assert got["Ignite"] == (0.5, "your next Warcry (x)")
    assert got["Shock"][0] == pytest.approx(0.25) and got["Shock"][1].startswith("your next Mana Flask")
    assert r10_models10.flask_removals({}, ["x"], rates) == {}
    assert r10_models10.flask_removals({}, lines, lambda: {})["Shock"][0] == 0.0  # (no Mana Flask: 0)
    # (removed_length: an 4 s Shock cut by a removal every 4 s lasts 2 s on average)
    assert boss_hits.removed_length(4.0, 0.25) == pytest.approx(2.0)


def test_buried_blades_in_your_presence_at_the_builds_own_blades(monkeypatch):
    from builder.preview import buried
    from builder.search import r10_models10

    lines = ["12% increased Damage while a Buried Blade is in your Presence",
             "12% increased Damage while a Buried Blade is in your Presence",
             "35% increased Lightning Damage while at least 5 Buried Blades are in your Presence",
             "2% increased Rage effect per Buried Blade in your Presence",
             "2% increased Magnitude of Shock you inflict per Buried Blade in your Presence"]
    seen = {}

    def supply(build, main, stats, only=None, reach=2.0):
        seen["reach"] = reach
        return buried.Supply(rate=0.5, alive=3.0, limit=13.0, makers=[("Earthrend", 0.5, "test")])

    monkeypatch.setattr(buried, "blade_supply", supply)
    mods, notes, added = r10_models10.blade_presence_model(None, None, {"PresenceRadius": 40}, lines)
    assert seen["reach"] == pytest.approx(4.0) and added == 0.0
    by = {m["line"]: m["scale"] for m in mods}
    one = r10_models10.at_least_share(3.0, 1, 13.0)
    five = r10_models10.at_least_share(3.0, 5, 13.0)
    assert one == pytest.approx(1 - math.exp(-3)) and 0 < five < one
    assert by["1% increased Damage"] == pytest.approx(24 * one, rel=1e-3)  # (the two 12% lines summed)
    assert by["1% increased Lightning Damage"] == pytest.approx(35 * five, rel=1e-3)
    assert by["1% increased Rage effect"] == pytest.approx(6.0) and by["1% increased Magnitude of Shock you inflict"] == 6.0
    assert len(notes) == 4 and all("1.0 PREVIEW" in n["basis"] for n in notes)
    # (no Blade: 0, notes kept; at least 5 above the limit: 0; no line: nothing)
    monkeypatch.setattr(buried, "blade_supply", lambda *a, **k: buried.Supply())
    mods, notes, _ = r10_models10.blade_presence_model(None, None, {}, lines)
    assert mods == [] and len(notes) == 4
    assert r10_models10.at_least_share(9.0, 5, 4.0) == 0.0
    assert r10_models10.blade_presence_model(None, None, {}, ["x"]) == ([], [], 0.0)


def test_the_buried_presence_lines_route_to_their_entry():
    from builder.ledger import model_entry, translate

    for line in ("12% increased Damage while a Buried Blade is in your Presence",
                 "35% increased Damage while at least 5 Buried Blades are in your Presence",
                 "35% increased Lightning Damage while at least 5 Buried Blades are in your Presence",
                 "2% increased Rage effect per Buried Blade in your Presence",
                 "2% increased Magnitude of Shock you inflict per Buried Blade in your Presence"):
        assert model_entry(line).id == "tree10-models-buried-blades-presence", line
        assert translate(line)[1] == [], line


def test_flask_recovery_shares_and_mana_regen_on_flask_recovery():
    from builder.ledger import model_entry, translate
    from builder.search import r10_models10

    lines = ["10% of Life Recovery from Flasks also applies to Mana", "30% of Mana Recovery from Flasks also applies to Life",
             "30% of Mana Recovery from Flasks also applies to Life", "10% of Life Recovery from Flasks also applies to Life"]
    assert r10_models10.cross_flask_shares(lines) == {("Life", "Mana"): pytest.approx(0.10),
                                                      ("Mana", "Life"): pytest.approx(0.60)}
    assert r10_models10.cross_flask_shares([t.lower() for t in lines[:1]]) == {("Life", "Mana"): pytest.approx(0.10)}
    halves = ["Increases and Reductions to Mana Regeneration Rate also", "apply to amount of Mana Recovered by Flasks"]
    build = _Lines(halves, {"ManaRegenInc": 85.0})
    inc, how = r10_models10.mana_regen_flask_inc(build, halves)
    assert inc == pytest.approx(85.0) and "1.0 PREVIEW" in how
    assert r10_models10.mana_regen_flask_inc(build, ["x"]) == (0.0, "")
    for line, eid in ((lines[0], "tree10-models-cross-flask-share"), (lines[1], "tree10-models-cross-flask-share"),
                      (halves[1], "tree10-models-mana-regen-to-flask-recovery")):
        assert model_entry(line).id == eid and translate(line)[1] == [], line


def test_mana_regen_line_raises_the_mana_flasks_recovery(monkeypatch):
    from builder.search import flasks

    gain = flasks.Charges(mana_recovery_inc=20.0)
    info = {"manaTotal": 100.0}
    assert flasks.use_amount(info, gain, "Mana") == pytest.approx(120.0)
    from dataclasses import replace

    assert flasks.use_amount(info, replace(gain, mana_recovery_inc=20.0 + 85.0), "Mana") == pytest.approx(205.0)


def test_rage_on_melee_hit_while_a_buried_blade_counts_only_with_blades():
    from builder.search import conditions, r10_models10

    line = "Gain 1 Rage on Melee Hit while a Buried Blade is in your Presence"
    stats = {"Speed": 2.0, "HitChance": 100.0, "_main_types": {"Melee", "Attack"}}
    plain = conditions._rage_gain("Gain 1 Rage on Melee Hit", dict(stats), True)
    # (no Blade read: 0, never the plain line's full gain: the OVERCOUNT before)
    none = conditions._rage_gain(line, dict(stats), True)
    assert plain[0] > 0 and none[0] == 0.0 and none[1] == 0.0
    half = conditions._rage_gain(line, {**stats, r10_models10.BLADE_PRESENCE_KEY: (0.5, "test")}, True)
    assert half[0] == pytest.approx(plain[0] * 0.5) and half[1] == pytest.approx(plain[1] * 0.5) and "50%" in half[2]
    assert r10_models10.rage_while_blade("Gain 1 Rage on Melee Hit", stats, lambda t: (1, 1, "")) is None


def test_the_rage_while_blade_line_routes_to_its_entry():
    from builder.ledger import model_entry, translate

    line = "Gain 1 Rage on Melee Hit while a Buried Blade is in your Presence"
    assert model_entry(line).id == "tree10-models-rage-while-buried-blade" and translate(line)[1] == []


def test_mana_flask_infusions_at_the_builds_mana_flask_uses(monkeypatch):
    from builder.ledger import model_entry, translate
    from builder.search import assumptions, passive_models, r10_models10

    line = "30% chance to gain a random Elemental Infusion when you use a Mana Flask"
    monkeypatch.setattr(passive_models, "flask_uses", lambda build: {"Mana": (0.5, "test")})
    rate, how = r10_models10.mana_flask_infusions(object(), [line])
    assert rate == pytest.approx(0.15) and "1.0 PREVIEW" in how
    assert r10_models10.mana_flask_infusions(object(), ["x"]) == (0.0, "")
    monkeypatch.setattr(passive_models, "flask_uses", lambda build: {})
    assert r10_models10.mana_flask_infusions(object(), [line])[0] == 0.0  # (no Mana Flask: 0)
    supply, used = assumptions.infusion_supply({}, [line], set(), flask=(0.15, "test"))
    assert all(supply[e] == pytest.approx(0.05) for e in ("Fire", "Cold", "Lightning"))
    assert supply["_self"] == pytest.approx(0.15) and any("Mana Flask" in u for u in used)
    assert assumptions.infusion_supply({}, [line], set())[0]["Fire"] == 0.0
    assert model_entry(line).id == "tree10-models-mana-flask-infusion" and translate(line)[1] == []


def test_impales_on_pinned_targets_at_the_bosss_pinned_share():
    from builder.ledger import model_entry, translate
    from builder.search import r10_models10

    line = "Impales inflicted on targets Pinned by you have 50% increased Magnitude"
    mods, how = r10_models10.impale_pinned_mods([line], SimpleNamespace(enemy_shares={"Pinned": 0.4}))
    assert len(mods) == 1 and mods[0]["name"] == "ImpaleEffect" and mods[0]["value"] == pytest.approx(20.0)
    assert "40%" in how and "1.0 PREVIEW" in how
    none, none_how = r10_models10.impale_pinned_mods([line], SimpleNamespace())
    assert none == [] and "no Pin" in none_how
    assert r10_models10.impale_pinned_mods(["x"], SimpleNamespace()) == ([], "")
    assert model_entry(line).id == "tree10-models-impale-pinned" and translate(line)[1] == []


def test_rage_when_you_summon_a_totem_at_the_builds_placements():
    from builder.ledger import model_entry, translate
    from builder.search import conditions, r10_models10

    line = "Gain 3 Rage when you summon a Totem"
    stats = {"Speed": 2.0, "HitChance": 100.0, "_main_types": {"Melee", "Attack"}}
    assert conditions._rage_gain(line, dict(stats), True)[:2] == (0.0, 0.0)  # (no placements read: 0)
    rate = r10_models10.totem_summons(SimpleNamespace(totem_placements={"Shockwave Totem": 0.25, "x": 0.05}))
    assert rate[0] == pytest.approx(0.30)
    got = conditions._rage_gain(line, {**stats, r10_models10.TOTEM_SUMMONS_KEY: rate}, True)
    assert got[0] == pytest.approx(0.9) and got[1] == pytest.approx(0.3) and "1.0 PREVIEW" in got[2]
    assert r10_models10.totem_summons(SimpleNamespace())[0] == 0.0
    assert model_entry(line).id == "tree10-models-rage-on-totem-summon" and translate(line)[1] == []


def test_bleeding_magnitude_per_hit_recently():
    from builder.ledger import model_entry, translate
    from builder.search import r10_models10

    line = "5% increased Magnitude of Bleeding for each time you have Hit an Enemy Recently, up to 50%"
    mods, notes, added = r10_models10.bleed_per_hit_model(None, None, {"Speed": 1.0, "HitChance": 50.0}, [line])
    assert mods[0]["name"] == "AilmentMagnitude" and mods[0]["value"] == pytest.approx(10.0) and added == 0.0  # 2 hits
    mods, _, _ = r10_models10.bleed_per_hit_model(None, None, {"Speed": 5.0, "HitChance": 100.0}, [line])
    assert mods[0]["value"] == pytest.approx(50.0)  # (20 hits: capped)
    assert r10_models10.bleed_per_hit_model(None, None, {"Speed": 0.0}, [line])[0] == []
    assert r10_models10.bleed_per_hit_model(None, None, {}, ["x"]) == ([], [], 0.0)
    assert model_entry(line).id == "tree10-models-bleed-per-hit-recently" and translate(line)[1] == []


def test_exposure_kept_while_the_boss_has_an_elemental_ailment(monkeypatch):
    from builder.search import conditions, r10_models10 as m

    line = "Exposure you inflict does not expire on Enemies affected by an Elemental Ailment"
    up, how = m.exposure_kept([line], 0.5, 0.8, "Ignited 80%")
    r, run = math.log(2) / 4, 0.8 / (0.2 * (math.log(5) / 4))
    assert up == pytest.approx(1 - 0.5 * (0.2 + 0.8 / (1 + r * run))) and "50% -> 75%" in how
    assert m.exposure_kept([line], 0.3, 1.0)[0] == 1.0          # an ailment all fight keeps the first Exposure on
    assert m.exposure_kept([], 0.5, 0.8) == (0.5, "")          # no line: unchanged
    assert m.exposure_kept([line], 0.0, 0.8) == (0.0, "")      # no Exposure source: nothing to keep
    assert m.exposure_kept([line], 0.5, 0.0) == (0.5, "")      # no ailment: unchanged
    # the Exposure box reads it (conditions._exposure_uptime), at the boss's own Elemental Ailment share
    monkeypatch.setattr(conditions, "qualifies", lambda text, types: True)
    monkeypatch.setattr(conditions, "_exposure_source",
                        lambda text, element, stats, raised=False: (0.5, "src") if "on Hit" in text else None)
    monkeypatch.setattr(conditions, "_exposure_support_sources", lambda stats: [])
    monkeypatch.setattr(conditions, "elemental_ailing", lambda stats: (0.8, "Ignited 80%"))
    box = conditions._exposure_uptime("Fire")
    plain = box(["Inflict Exposure on Hit"], {})
    kept = box(["Inflict Exposure on Hit", line], {})
    assert "50%" in plain[1] and "75%" in kept[1] and "kept while the boss" in kept[1]


def test_the_exposure_kept_line_routes_to_its_entry():
    from builder.ledger import model_entry, translate

    line = "Exposure you inflict does not expire on Enemies affected by an Elemental Ailment"
    assert model_entry(line).id == "tree10-models-exposure-kept-while-ailment" and translate(line)[1] == []


def test_impale_magnitude_per_necrotic_poison(monkeypatch):
    from builder import rules10
    from builder.search import r10_models10 as m

    monkeypatch.setattr(rules10, "on", lambda: True)
    line = "15% increased Impale Magnitude per Necrotic Poison on target, up to a maximum of 45%"
    splinter = "Poison you inflict is Necrotic"
    build = _Lines([], {"PoisonStackPotential": 0.000002, "PoisonStacksMax": 1e6})   # 2 Poisons on the boss
    mods, how = m.impale_necrotic_mods([line, splinter], build)
    assert mods[0]["name"] == "ImpaleEffect" and mods[0]["value"] == pytest.approx(30) and "2.00" in how
    build.stats["PoisonStackPotential"] = 0.00001                                       # 10: capped
    assert m.impale_necrotic_mods([line, splinter], build)[0][0]["value"] == pytest.approx(45)
    mods, how = m.impale_necrotic_mods([line], build)                                 # no Necrotic source read: 0, said
    assert mods == [] and "no Necrotic Poison read" in how
    assert m.impale_necrotic_mods([splinter], build) == ([], "")


def test_the_necrotic_impale_line_routes_to_its_entry():
    from builder.ledger import model_entry, translate

    line = "15% increased Impale Magnitude per Necrotic Poison on target, up to a maximum of 45%"
    assert model_entry(line).id == "tree10-models-impale-per-necrotic" and translate(line)[1] == []


def test_bleeding_magnitude_if_consumed_bleeding_recently():
    from builder.search import r10_models10 as m

    line = "25% increased Magnitude of Bleeding you inflict if you have consumed Bleeding Recently"
    build = _Lines([line])
    stats = {"Speed": 2.0, "HitChance": 100.0}
    mods, notes, _ = m.bleed_consumed_model(build, SimpleNamespace(name="x"), stats, [line])
    assert mods == [] and "no Bleed consumer" in notes[0]["basis"]           # no consumer: 0, said
    build.consume_stats = {"_side_consumes": {"Bleed": (0.25, "Blood Hunt 0.25/s", "MEDIUM")}}
    mods, notes, _ = m.bleed_consumed_model(build, SimpleNamespace(name="x"), stats, [line])
    share = 1 - math.exp(-0.25 * 4)
    assert mods[0]["name"] == "AilmentMagnitude" and mods[0]["value"] == pytest.approx(25 * share, abs=0.01)
    build.consume_stats = {"_consumes": {"Bleed": "type"}}                     # the main skill consumes: its hits
    mods, _, _ = m.bleed_consumed_model(build, SimpleNamespace(name="x"), stats, [line])
    assert mods[0]["value"] == pytest.approx(25 * (1 - math.exp(-2.0 * 4)), abs=0.01)
    assert m.bleed_consumed_model(build, SimpleNamespace(name="x"), stats, []) == ([], [], 0.0)


def test_the_bleed_consumed_line_routes_to_its_entry():
    from builder.ledger import model_entry, translate

    line = "25% increased Magnitude of Bleeding you inflict if you have consumed Bleeding Recently"
    assert model_entry(line).id == "tree10-models-bleed-consumed-recently" and translate(line)[1] == []


def test_life_flask_removes_the_poison_you_inflict_on_yourself():
    from builder.search import r10_models10 as m

    line = "Remove Poison on you when you use a Life Flask"
    scale, how = m.life_flask_poison_scale([line], lambda: {"Life": (0.25, "a Life Flask")}, 2.0)
    assert scale == pytest.approx((1 - math.exp(-0.5)) / 0.5) and "x0.79" in how
    assert m.life_flask_poison_scale([], lambda: {"Life": (0.25, "")}, 2.0) == (1.0, "")      # no line: unchanged
    scale, how = m.life_flask_poison_scale([line], lambda: {"Life": (0.0, "no Life Flask equipped")}, 2.0)
    assert scale == 1.0 and "no Life Flask use" in how


def test_the_life_flask_poison_line_routes_to_its_entry():
    from builder.ledger import model_entry, translate

    line = "Remove Poison on you when you use a Life Flask"
    assert model_entry(line).id == "tree10-models-life-flask-poison" and translate(line)[1] == []


def test_freeze_surpassing_extra_consume_per_monster_power(monkeypatch):
    from builder import rules10
    from builder.search import models, r10_models10 as m

    monkeypatch.setattr(rules10, "on", lambda: True)
    line = "5% Surpassing chance per monster Power for Freeze you inflict to be Consumable +1 time before being removed"
    extra, how = m.freeze_extra_consumes([line], {})
    assert extra == pytest.approx(1.0) and "20" in how                      # 5% x 20 Power = 100%: one more, certain
    assert m.freeze_extra_consumes([], {}) == (0.0, "")
    assert models.consumes_to_remove("Freeze", {"_texts": [line]}) == pytest.approx(4.0)
    assert models.consumes_to_remove("Freeze", {"_texts": []}) == 3
    assert models.consumes_to_remove("Pin", {"_texts": [line]}) == 3       # Freeze only
    assert models.consumes_to_remove("Freeze") == 3                          # no stats: the plain 1.0 count
    # a fractional count mixes the neighbouring whole counts
    a, b = models.consumed_last(2.0, 4.0, 3), models.consumed_last(2.0, 4.0, 4)
    assert models.consumed_last(2.0, 4.0, 3.5) == pytest.approx((a + b) / 2) and b > a


def test_the_freeze_extra_consume_line_routes_to_its_entry():
    from builder.ledger import model_entry, translate

    line = "5% Surpassing chance per monster Power for Freeze you inflict to be Consumable +1 time before being removed"
    assert model_entry(line).id == "tree10-models-freeze-extra-consume" and translate(line)[1] == []


def test_mana_flask_charges_while_under_ten():
    from dataclasses import replace

    from builder.search import flasks, r10_models10 as m

    line = "Mana Flasks gain 0.5 charges per Second while they have less than 10 charges"
    assert m.mana_low_charges([line]) == (0.5, 10.0) and m.mana_low_charges([]) == (0.0, 0.0)
    # 20 charges a use, 0.2 a second otherwise: 10 / 0.7 s below 10, 10 / 0.2 s above
    assert m.low_charge_rate(0.2, 20, 0.5, 10) == pytest.approx(20 / (10 / 0.7 + 10 / 0.2))
    assert m.low_charge_rate(0.2, 8, 0.5, 10) == pytest.approx(0.7)            # a use under 10: always under
    assert m.low_charge_rate(0.0, 20, 0.5, 10) == 0.0                           # stuck at 10, never a use
    assert m.low_charge_rate(0.2, 20, 0.0, 10) == 0.2
    gain = replace(flasks.Charges(), mana_flask=0.2)
    info = {"kind": "Flask", "chargesUsed": 20, "chargesMax": 60}
    plain = flasks.charges_per_second(info, gain, "Mana")
    more = flasks.charges_per_second(info, replace(gain, mana_low_charges=0.5, mana_low_below=10), "Mana")
    life = flasks.charges_per_second(info, replace(gain, mana_low_charges=0.5, mana_low_below=10, life_flask=0.2), "Life")
    assert more > plain > 0 and life == flasks.charges_per_second(info, replace(gain, life_flask=0.2), "Life")


def test_the_mana_low_charges_line_routes_to_its_entry():
    from builder.ledger import model_entry, translate

    line = "Mana Flasks gain 0.5 charges per Second while they have less than 10 charges"
    assert model_entry(line).id == "tree10-models-mana-flask-low-charges" and translate(line)[1] == []
