"""PARSE8: the 1.0 item lines lane (Sorrowshroud's infinite Shades)."""
from __future__ import annotations

import math

import pytest

from builder.preview import stealth


class _Build:
    def __init__(self, texts):
        self.texts = texts

    def call(self, name, **_):
        assert name == "sourceLines"
        return {"lines": [{"text": t, "source": "item:Body Armour"} for t in self.texts]}


def test_infinite_shade_duration_fills_the_shade_limit():
    seconds, part, how = stealth.shade_inputs(_Build(["Shade duration is infinite"]))
    assert math.isinf(seconds) and part == stealth.SHADE_DAMAGE and "Shade Limit binds" in how
    assert stealth.shade_inputs(_Build(["+10 to Strength"]))[0] == stealth.SHADE_SECONDS
    # one Shade every 10 s: 1 alive at 6 s, the whole limit when they never expire
    assert stealth.shades_alive(10, 6.0) == 1 and stealth.shades_alive(10, math.inf) == 3
    assert stealth.shades_alive(10, math.inf, limit=5) == 5 and stealth.shades_alive(0, math.inf) == 0
    # no Hits: the limit; Hits still kill them (one Hit each, a Hit before every Ambush: none)
    assert stealth.shades_at_ambush(10, 1, 0, 0, seconds=math.inf) == 3.0
    assert stealth.shades_at_ambush(10, 1, 1000, 1000, seconds=math.inf) == pytest.approx(3.0)
    assert stealth.shades_at_ambush(1, 0.5, 0.5, 1, seconds=math.inf) == 0.0
    assert stealth.shades_at_ambush(10, 1, 3, 3, seconds=math.inf) >= stealth.shades_at_ambush(10, 1, 3, 3)


# --- the two Full-Life lines on the existing window (conditions.opening_blow_frozen / _dazed) ---------------------------
from builder.search import conditions  # noqa: E402

FREEZE = "Freezes targets with Opening Blows"
DAZE = "Hits Daze enemies that are on full life"


def test_opening_blow_freeze_holds_the_window_and_one_freeze_after(monkeypatch):
    # (REL11: 1.0.0's dagger, whichever build is live; from 1.0.1 it Freezes a boss once: test_rel10_live_stats)
    from builder.search import live_stats
    monkeypatch.setattr(live_stats, "since_1_0_1", lambda: False)
    stats = {"_main_types": {"Attack", "Melee"}, "_enemy_full_life": (0.10, "x"), "_daze_fight_seconds": 40.0,
             "Speed": 2.0, "HitChance": 100}
    up, how, *_ = conditions.opening_blow_frozen([FREEZE], stats)
    assert up == pytest.approx(0.10 + 4.0 / 40.0) and "Opening Blow window" in how
    # (PATCH101) 1.0.1's wording of the same stat (an item copied from the live game) reads the same
    assert conditions.opening_blow_frozen([FREEZE + ", no more than once per enemy"], stats)[0] == up
    # a Spell main can't hit with the weapon; no fight length; no line: 0
    assert conditions.opening_blow_frozen([FREEZE], {**stats, "_main_types": {"Spell"}})[0] == 0
    assert conditions.opening_blow_frozen([FREEZE], {**stats, "_daze_fight_seconds": 0})[0] == 0
    assert conditions.opening_blow_frozen(["x"], stats) == (0.0, "")
    # the Frozen box adds it to no buildup at all
    got = conditions._immobilised("Freeze", "Frozen")([FREEZE], stats)
    assert got[0] is True and got[2] == pytest.approx(0.2)


def test_daze_on_full_life_line_reads_as_opening_move():
    stats = {"_enemy_full_life": (0.10, "x"), "_daze_fight_seconds": 40.0, "Speed": 2.0, "HitChance": 100,
             "_main_skill": "Boneshatter"}
    got = conditions._dazed([DAZE], stats)
    assert got[0] is True and got[2] == pytest.approx(0.10 + conditions.DAZE_SECONDS / 40.0)
    assert "Hits Daze enemies on full life" in got[1]
    assert conditions._dazed([DAZE], {**stats, "_daze": {"cannot": True}})[0] in (0.0, False)
    assert conditions._dazed(["x"], stats) == (0.0, "")


def test_opening_blow_freeze_reaches_every_frozen_share_reader(monkeypatch):
    # (REL11: 1.0.0's dagger, whichever build is live; from 1.0.1 it Freezes a boss once: test_rel10_live_stats)
    from builder.search import live_stats
    monkeypatch.setattr(live_stats, "since_1_0_1", lambda: False)
    # (the manager 08:27 item 1) the share rides on models.immobilised_share, so the direct readers see it once
    from builder.search import assumptions, models

    key = models.OPENING_FREEZE_KEY
    stats = {"Speed": 2.0, "HitChance": 100, key: (0.2, "Opening Blows")}
    assert models.immobilised_share(stats, "Freeze")[0] == pytest.approx(0.2)
    assert models.immobilised_share(stats, "Electrocute")[0] == 0.0  # (Freeze only)
    assert models.immobilised_share({"Speed": 2.0}, "Freeze") == (0.0, "")
    share, how = assumptions.elemental_ailment_share(stats)
    assert share == pytest.approx(0.2) and "Frozen 20%" in how

    class _B:  # dazed_stats carries the resolver's published share to Assumptions' stats
        opening_freeze = (0.2, "x")

        def call(self, name, **_):
            return {"input": {}} if name == "getConfig" else {}

        def main_group(self):
            return None
    assert models.dazed_stats(_B())[key] == (0.2, "x")
    # the Frozen box: computed once from the line when evidence's key is absent, never added twice when present
    base = {"_main_types": {"Attack"}, "_enemy_full_life": (0.10, "x"), "_daze_fight_seconds": 40.0,
            "Speed": 2.0, "HitChance": 100}
    box = conditions._immobilised("Freeze", "Frozen")
    assert box([FREEZE], base)[2] == pytest.approx(0.2)
    assert box([FREEZE], {**base, key: conditions.opening_blow_frozen([FREEZE], base)})[2] == pytest.approx(0.2)


def test_sorrowshroud_shades_unharmed_without_a_helmet():
    # (the manager 08:27 item 2) "Shades cannot be damaged by enemies while you have no Equipped Helmet"
    from builder.preview import infiltrator

    line = "Shades cannot be damaged by enemies while you have no Equipped Helmet"

    class _B(_Build):
        def __init__(self, texts, helmet):
            super().__init__(texts)
            self.equipped = {"Helmet": object()} if helmet else {"Body Armour": object()}
            self.slots = {"Helmet": "Rarity: Rare"} if helmet else {}

        def call(self, name, **kw):
            return {"slots": self.slots} if name == "equipped" else super().call(name, **kw)

    assert infiltrator.unharmed_shades(_B([line], helmet=False))
    assert not infiltrator.unharmed_shades(_B([line], helmet=True))
    assert not infiltrator.unharmed_shades(_B(["+10 to Strength"], helmet=False))
    # never killed: the Shades at an Ambush and the soaked share read them as living their duration
    kill = infiltrator.SHADES_UNHARMED
    assert stealth.shades_at_ambush(2, 0.5, 0.5, kill) == stealth.shades_at_ambush(2, 0.5, 0, 0)
    assert infiltrator.perfect_crime_share(1.0, 5.0, kill, 6.0, 3) > infiltrator.perfect_crime_share(1.0, 5.0, 1, 6.0, 3)


def test_full_life_entries_per_boss(monkeypatch):
    # (REL11: 1.0.0's dagger, whichever build is live; from 1.0.1 it Freezes a boss once: test_rel10_live_stats)
    from builder.search import live_stats
    monkeypatch.setattr(live_stats, "since_1_0_1", lambda: False)
    # (RESEARCH116 C2) the Arbiter heals to full, the King's second form starts full; Olroth's ~70% revive doesn't
    assert conditions.full_life_entries("Arbiter of Ash")[:2] == (2, pytest.approx(1.45))
    assert conditions.full_life_entries("The King in the Mists")[:2] == (2, pytest.approx(1.75))
    assert conditions.full_life_entries("Olroth, Origin of the Fall")[:2] == (1, pytest.approx(1.7))
    assert conditions.full_life_entries("Atziri, the Fell Serpent")[:2] == (1, pytest.approx(1.0))
    worst = conditions.full_life_entries(conditions.bosses.WORST)
    assert worst[:2] == (1, pytest.approx(1.45)) and "worst" in worst[2]  # (each stat at its worst for the player)
    # one bar's window over the fight: x entries / bars
    assert conditions.per_entries(0.10, "x", "Arbiter of Ash")[0] == pytest.approx(0.10 * 2 / 1.45)
    assert conditions.per_entries(0.10, "x", "Olroth, Origin of the Fall")[0] == pytest.approx(0.10 / 1.7)
    assert conditions.per_entries(0.10, "x", "Atziri, the Fell Serpent") == (0.10, "x")
    assert conditions.per_entries(0.0, "x", "Arbiter of Ash") == (0.0, "x")
    # the Freeze / Daze lasting past it counts once per entry
    key = conditions.FULL_LIFE_ENTRIES_KEY
    stats = {"_main_types": {"Attack"}, "_enemy_full_life": (0.10, "x"), "_daze_fight_seconds": 40.0,
             "Speed": 2.0, "HitChance": 100, key: (2, 1.45, "x")}
    assert conditions.opening_blow_frozen([FREEZE], stats)[0] == pytest.approx(0.10 + 2 * 4.0 / 40.0)
    assert conditions.opening_move_dazed(0.10, 40.0, 2.0, 2)[0] == pytest.approx(0.10 + 2 * 2.0 / 40.0)
    assert conditions.opening_move_dazed(0.10, 40.0, 2.0)[0] == pytest.approx(0.10 + 2.0 / 40.0)
    got = conditions._dazed([DAZE], {**stats, "_main_skill": "Boneshatter"})
    assert got[2] == pytest.approx(0.10 + 2 * conditions.DAZE_SECONDS / 40.0)


def test_opening_blow_freeze_folds_into_the_freeze_sequence():
    # (RESEARCH116 C3) it starts the x6 window, so the buildup's cycle restarts after it: less than independent
    from builder.search import models

    fold = models.fold_opening_freeze
    assert fold(0.2, 0.3, 4.0, 40.0, 1) == pytest.approx(0.2 + 0.8 * 0.3 - 4.0 * 0.7 / 2 / 40.0)
    assert fold(0.2, 0.3, 4.0, 40.0, 2) == pytest.approx(0.2 + 0.8 * 0.3 - 2 * 4.0 * 0.7 / 2 / 40.0)
    assert fold(0.2, 0.0, 4.0, 40.0, 1) == pytest.approx(0.2)  # (no buildup: the Opening Blow Freeze alone)
    assert fold(0.2, 1.0, 4.0, 40.0, 1) == pytest.approx(1.0)
    assert fold(0.2, 0.3, 0.0, 0.0, 1) == pytest.approx(1 - 0.8 * 0.7)  # (no restart data: independent)
    assert fold(0.5, 0.01, 40.0, 40.0, 2) == pytest.approx(0.5)  # (never below the Opening Blow Freeze)
    # inside immobilised_share, with a buildup
    key = models.OPENING_FREEZE_KEY
    base = {"Speed": 2.0, "HitChance": 100, "FreezeBuildupAvg": 10.0}
    s, _ = models.immobilised_share(base, "Freeze")
    assert 0 < s < 1
    got, how = models.immobilised_share({**base, key: (0.2, "OB", 4.0, 40.0, 1)}, "Freeze")
    assert got == pytest.approx(0.2 + 0.8 * s - 4.0 * (1 - s) / 2 / 40.0) and "R116 C3" in how
    assert models.immobilised_share({**base, key: (0.2, "OB")}, "Freeze")[0] == pytest.approx(1 - 0.8 * (1 - s))


def test_eternal_screams_extract_impales():
    # (RESEARCH116 C11) each scream hit (the Pinned share / 0.5 s) Extracts 1 + 2 Impales; nothing read it before
    from builder.search import models, parse7_lines

    assert parse7_lines.screams_impale_source(0.0, None) is None
    name, rate, row = parse7_lines.screams_impale_source(0.25, None)
    assert "Eternal Screams" in name and rate == pytest.approx(0.5)
    part = models.impale_parts(row)
    assert part["extract"] == pytest.approx(3.0) and part["inflict"] == 0
    # the main skill Impales 2 a second and can't Extract (1.0: it can inflict): before, nothing took them
    main = {"TotalDPS": 2000, "AverageHit": 1000, "CritChance": 0, "LedgerImpaleChance": 100, "LedgerImpaleCount": 1,
            "LedgerImpaleExtract": 0, "LedgerImpaleEffect": 1, "PhysicalHitAverage": 1000}
    assert models.impale_others(main, [])[0] == 0
    got, how = models.impale_others(main, [(name, rate, row)])
    one = models.impale_parts(main)["magnitude"]
    assert got == pytest.approx(1.5 * one) and "Eternal Screams" in how  # (0.5 hits x 3 Impales of the 2 a second)
    # its own group row's Impale chance blocks its Extraction (the 1.0 cap)
    assert models.impale_parts(parse7_lines.screams_impale_source(0.25, {"LedgerImpaleChance": 30})[2])["extract"] == 0


def test_sacrificial_flames_from_infernal_step_uses():
    # (ITEMS21 / the manager 11:31) KeywordPopups: at most 3, expiring 12 s after the last gain; one a use
    from builder.search import parse8_lines as p8

    assert p8.flames_held(0.0, 100.0)[:2] == (0.0, 0.0)
    assert p8.flames_held(1 / 20, 100.0)[:2] == (pytest.approx(12 / 20), 0.0)  # (every 20 s: one Flame 60% of it)
    avg, at_max, how = p8.flames_held(1 / 5, 100.0)  # (every 5 s: 1, 2, then 3 from 10 s on)
    assert avg == pytest.approx(3 - 3 * 5 / 100) and at_max == pytest.approx(1 - 10 / 100) and "every 5.00 s" in how
    assert p8.flames_held(2.0, 0.0)[:2] == (3.0, 1.0)  # (no fight length read: the ramp not taken off)
    # the Extra Fire line at the average; the Frenzy line at the share at the maximum
    fire = "Gain 12% of Damage as Extra Fire Damage per Sacrificial Flame"
    mods, notes = p8.flame_mods([fire], (2.5, 0.9, "x"))
    assert mods[0]["name"] == "DamageGainAsFire" and mods[0]["value"] == pytest.approx(30.0)
    assert p8.flame_mods([fire], None)[0] == [] and p8.flame_mods(["x"], (3, 1, ""))[1] == []
    frenzy = "Gain 1 Frenzy Charge every 1 second while at maximum Sacrificial Flame"
    assert conditions._charge_rate(frenzy, "Frenzy", {p8.FLAME_KEY: (2.5, 0.9, "x")})[0] == pytest.approx(0.9)
    assert conditions._charge_rate(frenzy, "Frenzy", {})[0] == 0  # (before: 1 a second whatever the Flames)
    assert conditions._charge_rate(frenzy, "Power", {}) is None


def test_grasp_of_undeath_drain():
    # (ITEMS21) every cast of a Spell finds a minion once any minion skill starts the Husk chain; none: 0
    from types import SimpleNamespace

    from builder.search import parse8_lines as p8

    line = "Spells you cast remove 100% of your maximum Life from a nearby Minion to deal 50% more Damage"
    main = SimpleNamespace(name="Spark", group=1)
    zombie = SimpleNamespace(name="Raise Zombie", summon={"limit": 3})
    mods, notes = p8.grasp_mods([line], [main, zombie], main, {"Spell", "Projectile"})
    assert mods[0]["name"] == "Damage" and mods[0]["type"] == "MORE" and mods[0]["value"] == 50
    assert p8.grasp_mods([line], [main], main, {"Spell"})[0] == []  # (no minion skill: 0, said)
    assert p8.grasp_mods([line], [main, zombie], main, {"Attack"})[0] == []
    assert p8.grasp_mods([line], [main, zombie], main, {"Spell", "Triggered"})[0] == []
    assert p8.grasp_mods(["x"], [main, zombie], main, {"Spell"}) == ([], [])
    husk = SimpleNamespace(name="Raise Husk", summon={"limit": 10})
    assert p8.grasp_mods([line], [main, husk], main, {"Spell"})[0] == []  # (the wand's Husk needs a kill first)


def test_sands_of_time_mimics():
    # (ITEMS21) a half-damage recast a cast when 3 more casts follow within the Mimic's 5 s; slower: 0 (row x1.5)
    from types import SimpleNamespace

    from builder.search import parse8_lines as p8

    line = "Trigger Suspend in Time on casting a Spell"
    main = SimpleNamespace(name="Spark", group=1)
    mods, notes = p8.sands_mods([line], main, {"Spell"}, 1.0)
    assert mods[0]["type"] == "MORE" and mods[0]["value"] == 50 and "x1.50" in notes[0]["value"]
    assert p8.sands_mods([line], main, {"Spell"}, 0.5)[0] == []  # (3 casts take 6 s > 5 s)
    assert p8.sands_mods([line], main, {"Spell"}, 0.6)[0] != []  # (exactly 5 s)
    assert p8.sands_mods([line], main, {"Attack"}, 2.0)[0] == [] and p8.sands_mods(["x"], main, {"Spell"}, 2.0) == ([], [])


def test_full_life_always_ignite():
    # (PARSE9) the window at 100% chance, then one Ignite after each Full-Life entry, over PoB's own Ignite uptime
    from builder.search import parse8_lines as p8

    line = "Hits with this Weapon always Ignite targets that are on Full Life"
    read = {"IgniteDPS": 100.0, "IgniteStackPotential": 0.4, "IgniteStacksMax": 1, "IgniteChancePerHit": 20.0,
            "IgniteDuration": 4.0}
    # up 0.4 (each 250 DPS), at 100%: min(2.0, 1) = 1; no shield: 4 s of a 100 s fight, once
    mods, notes = p8.full_life_ignite_mods([line], {"Attack"}, read, 0.0, 1, 100.0)
    assert mods[0]["fn"] == "added" and math.isclose(mods[0]["value"], round(250 * 0.04 * 0.6 * 100))
    # a 10% window and two entries: 250 x (0.10 x 0.6 + 0.08 x 0.6)
    mods, _ = p8.full_life_ignite_mods([line], {"Attack"}, read, 0.10, 2, 100.0)
    assert math.isclose(mods[0]["value"], round(250 * 0.18 * 0.6 * 100))
    assert math.isclose(mods[0]["args"]["factor"], 250 * 0.18 * 0.6 / 100, rel_tol=1e-9)
    # already up all the time: nothing added
    assert p8.full_life_ignite_mods([line], {"Attack"}, {**read, "IgniteStackPotential": 1.0}, 0.1, 1, 100.0)[0] == []
    assert p8.full_life_ignite_mods([line], {"Spell"}, read, 0.1, 1, 100.0)[0] == []  # (weapon-local)
    assert p8.full_life_ignite_mods([line], {"Attack"}, {**read, "IgniteDPS": 0}, 0.1, 1, 100.0)[0] == []
    assert p8.full_life_ignite_mods(["x"], {"Attack"}, read, 0.1, 1, 100.0) == ([], [])


def test_ashcaller_spirits_scale_ancestral_boost():
    # (PARSE9) Spirits held = min(max Fire Infusions, Boosted Hits a second x 12 s); the Boost's mods x (1 + per x held)
    from builder.search import parse8_lines as p8
    from builder.search.models import raw_mod

    lines = ["Ancestral Boost has 20% increased effect on your skills per summoned Spirit of Ngamahu",
             "+1 to maximum Fire Infusions"]
    spirits = {"Spirits of Ngamahu", "Fireball"}
    effect, held, how = p8.ngamahu_spirits(lines, spirits, 0.25)  # 3 Spirits at 0.25 a second, limit 4
    assert math.isclose(held, 3.0) and math.isclose(effect, 60.0)
    effect, held, _ = p8.ngamahu_spirits(lines + ["+2 to maximum number of Elemental Infusions"], spirits, 1.0)
    assert math.isclose(held, 6.0) and math.isclose(effect, 120.0)  # (the limit 3 + 1 + 2)
    assert p8.ngamahu_spirits(lines, {"Fireball"}, 1.0)[0] == 0.0  # (no Spirits skill: 0, said)
    assert p8.ngamahu_spirits(lines, spirits, 0.0)[0] == 0.0
    assert p8.ngamahu_spirits(["x"], spirits, 1.0) == (0.0, 0.0, "")
    mods = [raw_mod("Damage", "MORE", 15, skill="Fireball", tag="T"), raw_mod("Life", "BASE", 5)]
    scaled, notes = p8.scale_boost_mods(mods, [], 60.0, "how", "T")
    assert math.isclose(scaled[0]["value"], 24.0) and scaled[1]["value"] == 5 and "x1.60" in notes[0]["value"]


def test_heart_of_the_well_pierce_feeds_the_clear_model():
    # (PARSE9, the manager 12:22) "+(30-50)% Surpassing chance to Pierce a target" (Heart of the Well's variant 4) is read
    # through ITEMS14's ledger stand-in, PoB's "N% chance to Pierce an Enemy" (PierceChance; CalcOffence 1500: PierceCount
    # += PierceChance / 100), and the mapping clear model counts each Pierce as PIERCE_VALUE of a target
    from builder.ledger import item_lines, translate
    from builder.search import objective

    entry, lines = translate("+(30-50)% Surpassing chance to Pierce a target")
    assert entry.id == "items14-surpassing-pierce" and item_lines(lines) == ["(30-50)% chance to Pierce an Enemy"]
    base = {"ProjectileCount": 1, "PierceCount": 0.0, "Speed": 1.0}
    plain = objective.clear_estimate(base, 10_000.0)
    pierced = objective.clear_estimate({**base, "PierceCount": 0.4}, 10_000.0)
    assert pierced["targets"] > plain["targets"] and pierced["score"] > plain["score"]


def test_per_jewel_socketed_lines_count_the_items_own_jewels():
    # (PARSE9) Echo of Kalandra's "per <jewel> Socketed" lines: the jewels in the carrying item's own sockets
    from builder.search import parse8_lines as p8

    echo = ("Rarity: UNIQUE\nEcho of Kalandra\nPrimordial Blade\nSockets: J J\n"
            "Gain 10% of Physical Damage as Extra Fire Damage per Ruby Socketed\n"
            "Gain 10% of Physical Damage as Extra Cold Damage per Sapphire Socketed\n"
            "Gain 10% of Physical Damage as each Damage Types per Diamond Socketed\n")
    slots = {"Weapon 1": echo, "Weapon 1 Jewel Socket 1": "Rarity: RARE\nGlyph Eye\nRuby\n+5 to Strength",
             "Weapon 1 Jewel Socket 2": "Rarity: MAGIC\nDiamond\n", "Helmet Jewel Socket 1": "Rarity: RARE\nX\nSapphire"}
    mods, notes = p8.per_jewel_mods(slots)
    got = {(m["name"], m["value"]) for m in mods}
    assert got == {("PhysicalDamageGainAsFire", 10), ("PhysicalDamageGainAsFire", 10), ("PhysicalDamageGainAsCold", 10),
                   ("PhysicalDamageGainAsLightning", 10), ("PhysicalDamageGainAsChaos", 10),
                   ("PhysicalDamageGainAsPhysical", 10)}  # (PARSE10: RESEARCH117 A13, the Diamond includes Physical)
    assert len(mods) == 6 and all(m.get("modFlags") == ["Attack"] for m in mods)
    assert len(notes) == 3 and notes[1]["value"] == "0"  # (the Helmet's Sapphire isn't in Echo's sockets)
    assert p8.per_jewel_mods({"Weapon 1": "Rarity: RARE\nX\nY\n+5 to Strength"}) == ([], [])


def test_ancestral_arbalest_places_all_ballistae_in_one_action():
    # (PARSE9) the totems placed a second come in actions of the Totem Limit for a Ballista skill only
    from builder.search import parse8_lines as p8

    line = ["Place up to your Totem Limit when placing a Ballista Totem"]
    assert math.isclose(p8.ballista_actions(line, {"SummonsTotem", "TotemsAreBallistae"}, 0.6, 3)[0], 0.2)
    assert p8.ballista_actions(line, {"SummonsTotem"}, 0.6, 3) == (0.6, "")  # (not a Ballista)
    assert p8.ballista_actions(["x"], {"TotemsAreBallistae"}, 0.6, 3) == (0.6, "")


def test_skill_inflicts_bleeding_is_that_skills_bleed_chance_only():
    # (PARSE9) Agnar's "Fangs of Agnar inflicts Bleeding": BleedChance 100 on that skill only, 0 when it isn't used
    from builder.search import parse8_lines as p8

    mods, notes = p8.skill_bleeds_mods(["Fangs of Agnar inflicts Bleeding", "+5 to Strength"], {"Fangs of Agnar", "Slash"})
    assert len(mods) == 1 and (mods[0]["name"], mods[0]["type"], mods[0]["value"]) == ("BleedChance", "BASE", 100)
    assert "Fangs of Agnar" in str(mods[0]) and notes[0]["value"] == "100% Bleed chance"
    mods, notes = p8.skill_bleeds_mods(["{variant:1}Fangs of Agnar inflicts Bleeding"], {"Slash"})
    assert mods == [] and notes[0]["value"] == "0"
    assert p8.skill_bleeds_mods(["Cold Damage also Contributes to Bleeding Magnitude"], {"Fangs of Agnar"}) == ([], [])


def test_less_freeze_duration_on_enemies_shortens_the_freeze():
    # (PARSE9) Winter's Bite's "(40-50)% less Freeze Duration on Enemies": PoB's FreezeDurationMod sums INC only
    from builder.search import models

    base = models.immobilise_duration({"FreezeDurationMod": 1.2}, "Freeze")
    less = models.immobilise_duration({"FreezeDurationMod": 1.2, "_texts": ["{variant:1}45% less Freeze Duration on Enemies"]},
                                      "Freeze")
    assert math.isclose(base, 4.8) and math.isclose(less, 4.8 * 0.55)
    assert math.isclose(models.freeze_less_scale(["20% more Freeze Duration on Enemies", "50% less Freeze Duration on Enemies"]),
                        0.6)
    assert models.immobilise_duration({"_texts": ["45% less Freeze Duration on Enemies"]}, "Electrocute") == 5.0


def test_non_channelling_spell_damage_per_100_reads_as_the_05_wording():
    # (PARSE9) 1.0's "Non-Channelling Skills deal N% increased Spell Damage per 100 maximum Life / Mana": PoB's 0.5 line
    from builder.ledger import translate

    for line, want in [("Non-Channelling Skills deal 6% increased Spell Damage per 100 maximum Life",
                        "Non-Channelling Spells deal 6% increased Damage per 100 maximum Life"),
                       ("Non-Channelling Skills deal (6-10)% increased Spell Damage per 100 maximum Mana",
                        "Non-Channelling Spells deal (6-10)% increased Damage per 100 maximum Mana")]:
        got = translate(line)
        assert got and got[0].id.startswith("parse9-non-channelling-spell-damage-per-100-") and got[1] == [want]
