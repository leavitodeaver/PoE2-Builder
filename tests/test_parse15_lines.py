"""PARSE15: the 1.0 item lines lane (successor of PARSE14)."""
import pytest
from builder.search import models

CHILL = ["Enemies Chilled by your Hits can be Shattered as though Frozen"]


# --- A67-412: a Cold-can't-Chill flag sends the Chilled-Shatter rule back to PoB's own chance --------------------------
def test_shatter_chill_respects_cold_cannot_chill():
    # (the bridge's ChillHitDamage is 0 when ColdCannotChill / CannotChill is set: Cold Ignites instead)
    flagged = {"ChillChanceOnHit": 0, "ColdHitAverage": 120, "ChillHitDamage": 0, "ChillCritDamage": 0}
    assert models.shatter_kill_chance(CHILL, flagged) == 0.0
    assert abs(models.shatter_kill_chance(CHILL, {**flagged, "ChillChanceOnHit": 30}) - 0.3) < 1e-9
    # (Chill-able damage: Cold without a flag, or another type with CanChill; a critical hit's alone counts)
    assert models.shatter_kill_chance(CHILL, {**flagged, "ChillHitDamage": 80}) == 1.0
    assert models.shatter_kill_chance(CHILL, {**flagged, "ChillCritDamage": 200}) == 1.0
    assert models.shatter_kill_chance(CHILL, {"ChillChanceOnHit": 0, "ColdHitAverage": 0, "ChillHitDamage": 50}) == 1.0
    # (an old caller without the bridge's fields: the Cold hit as before)
    assert models.shatter_kill_chance(CHILL, {"ChillChanceOnHit": 0, "ColdHitAverage": 120}) == 1.0
    assert "ChillHitDamage" in models.SHATTER_FIELDS and "ChillCritDamage" in models.SHATTER_FIELDS


# --- Domhan's "Opening Blow Threshold" widens the boss's Opening Blow window (MECHR19) ----------------------------------
def test_opening_blow_threshold_widens_the_window():
    from builder.search import conditions as c
    assert c.opening_blow_top([]) == (0.05, "")
    top, how = c.opening_blow_top(["50% increased Opening Blow Threshold"])
    assert top == pytest.approx(0.075) and "+50%" in how
    assert c.opening_blow_top(["50% increased Opening Blow Threshold", "20% reduced Opening Blow Threshold"])[0] \
        == pytest.approx(0.065)
    assert c.opening_blow_top(["200% reduced Opening Blow Threshold"])[0] == 0.0
    # (the window: no shield, the box doubling the DPS: the top 7.5% at half the time per Life)
    assert c.opening_blow_share(0.0, 1.0, top) == pytest.approx(0.075)
    assert c.opening_blow_share(0.0, 0.5, top) > c.opening_blow_share(0.0, 0.5)
    # (the line alone names Opening Blows, so the window is read for it)
    assert c.OPENING_BLOW_TEXT.search("50% increased Opening Blow Threshold")


# --- The 1.0 maces' "chance for Empowered Slams to cause an Aftershock" takes every Warcry's Empowered slams ----------
def test_mace_implicit_takes_every_empowered_slam(monkeypatch):
    from builder.search.models import Skill
    monkeypatch.delenv("POE2_RULES", raising=False)
    sunder = Skill("Sunder", group=1, attack=True)
    slam = {"Attack", "Slam", "Melee", "Area"}
    line = ["22% Surpassing chance for Empowered Slams to cause an Aftershock"]  # (Seeing Stars / Crown Mace)

    def run(**kw):
        return models.aftershock_model(line, {}, sunder, slam, [], {"Two Hand Mace"}, translate=lambda t: None, **kw)
    # (Infernal Cry Empowers 50% of the slams, no Seismic Cry: 0.5 x 0.22 = +0.11 hits a slam)
    mods, notes = run(empowered_any=(0.5, "Infernal Cry test"))
    assert mods[0]["value"] == pytest.approx(11.0) and "Infernal Cry test" in notes[0]["basis"]
    # (Seismic Cry's own extra Aftershock stays on its share; the implicit on every Empowered slam: 0.4 + 0.6 x 0.22)
    mods, _ = run(empowered=(0.4, "Seismic"), empowered_any=(0.6, "all"))
    assert mods[0]["value"] == pytest.approx(40.0 + 13.2)
    # (no caller share: Seismic Cry's, as before; nothing Empowered: nothing)
    assert run(empowered=(0.4, "Seismic"))[0][0]["value"] == pytest.approx(40.0 + 8.8)
    assert run(empowered_any=(0.0, "none")) == ([], [])


# --- Marohi Erqi's "Heavy Stuns targets with Opening Blows" (PoB 1.0: unparsed, POE2T31156) --------------------------
def test_opening_blow_heavy_stun(monkeypatch):
    from builder.search import bosses, conditions as c
    line = ["Heavy Stuns targets with Opening Blows"]
    attack = {"_main_types": {"Attack", "Melee"}, "_enemy_full_life": (0.1, ""), "_daze_fight_seconds": 100.0}
    assert c.opening_blow_stun([], attack) is None
    assert c.opening_blow_stun(line, {**attack, "_main_types": {"Spell"}}) is None
    window, fight, entries, _ = c.opening_blow_stun(line, attack)
    assert (window, fight, entries) == (0.1, 100.0, 1)
    monkeypatch.setattr(bosses, "heavy_stun_seconds", lambda stats: (4.0, "test"))
    monkeypatch.setattr(models, "at_main_share", lambda stats: stats)
    stats = {"Speed": 1.0, "HitChance": 100.0, models.OPENING_STUN_KEY: (0.1, 100.0, 1, "")}
    # (a 10 s window, a 4 s stun + a 1 s hit: 2 stuns over 100 s = +0.02 a second)
    rate, how, life = models.opening_stun_added(stats, 0.01, "base", None)
    assert rate == pytest.approx(0.03) and "Opening Blow window" in how and life is None
    # (a short window still gets the first hit's stun)
    rate, _, _ = models.opening_stun_added({**stats, models.OPENING_STUN_KEY: (0.01, 100.0, 1, "")}, 0.0, "", None)
    assert rate == pytest.approx(0.01)
    # (no hits: nothing; no key: heavy_stun_reading unchanged)
    assert models.opening_stun_added({**stats, "Speed": 0.0}, 0.01, "b", None) == (0.01, "b", None)
    # (a map monster: its first Hit stuns at once, then its cycles: alive 10 s, every 8 s, d 4 s -> 1 + 6 / 8)
    rate, _, life = models.opening_stun_added(stats, 0.0, "", {"alive": 10.0, "first": 12.0, "n": 0.0, "d": 4.0,
                                                               "every": 8.0})
    assert life["first"] == 0.0 and life["n"] == pytest.approx(1.75) and rate == pytest.approx(0.175)


# --- Fellflight's "Gain 2 Rage per second while Sprinting": Rage carried in from the walk-in -------------------------
def test_sprint_rage_feeds_the_rage_bank():
    from builder.search import bank, conditions as c
    line = ["Gain 2 Rage per second while Sprinting"]
    found = c.rage_bank_sources(line, {}, 0.0)
    assert len(found["timed"]) == 1
    t = found["timed"][0]
    assert (t.amount, t.every, t.play) == (2.0, None, True) and "Sprinting" in t.what
    assert c.rage_bank_sources([], {}, 0.0)["timed"] == ()
    # (a 10 s walk with no load: 20 Rage of a 30 maximum, against 0 without; the in-fight reader still gives it 0)
    with_ = bank.fight_start(bank.RAGE, 30.0, found["timed"], full=0.0, walk=10.0)
    without = bank.fight_start(bank.RAGE, 30.0, (), full=0.0, walk=10.0)
    assert with_.value > without.value


# --- Penance: "Enemies killed with this Weapon explode ... 1% of their maximum Life ... per Impale on them" ----------
def test_penance_impales_and_explosion(monkeypatch):
    from builder.search import bosses
    row = {"LedgerImpaleChance": 50, "LedgerImpaleChanceCrit": 50, "LedgerImpaleCount": 1, "LedgerImpaleExtract": 0,
           "AverageHit": 100.0, "TotalDPS": 100.0, "CritChance": 0}
    # (0.5 Impales a hit, 10 hits to kill a 1,000 Life add: 5; capped at the limit; at least the killing hit's)
    assert models.penance_impales(1000.0, row, 30) == pytest.approx(5.0)
    assert models.penance_impales(100000.0, row, 30) == pytest.approx(30.0)
    assert models.penance_impales(50.0, row, 30) == pytest.approx(0.5)
    assert models.penance_impales(1000.0, {**row, "LedgerImpaleChance": 0, "LedgerImpaleChanceCrit": 0}, 30) == 0.0
    line = ["Enemies killed with this Weapon explode, dealing 1% of their maximum Life as Physical Damage per Impale on "
            "them to targets within 2 metres"]
    assert models.PENANCE_LINE.match(line[0])
    king = "The King in the Mists"
    mods, notes = models.penance_explode_model(line, king, 0.0, 0.0, row, 30, True)
    assert "Penance" in notes[0]["label"] and "all beside the boss" in notes[0]["basis"]
    # (a spell main kills nothing with the crossbow; no killable adds: 0; the ledger switch)
    assert models.penance_explode_model(line, king, 0.0, 0.0, row, 30, False)[0] == []
    assert models.penance_explode_model(line, "Arbiter of Ash", 0.0, 0.0, row, 30, True)[0] == []
    assert models.penance_explode_model(line, king, 0.0, 0.0, row, 30, True, {models.PENANCE_ENTRY}) == ([], [])
    # (an add dying in reach: 2 totems / 25 s x 0.43 x 50% x 1% x 1,318 x Impales)
    monkeypatch.setattr(bosses, "hit_radius", lambda stats: (1.0, ""))
    mods, notes = models.penance_explode_model(line, king, 0.0, 0.0, row, 30, True)
    impales = models.penance_impales(1318.0, row, 30)
    assert mods and mods[0]["value"] == pytest.approx(100 * 2 * 0.43 / 25 * 0.25 * 0.01 * 1318 * impales, abs=1)


# --- The Hallowed Monarch: a Linked minion with a slain Rare's Modifiers, mapping only -----------------------------------
def test_hallowed_monarch_mapping_only():
    line = ["On Killing a Rare monster, a random Linked Minion gains its Modifiers for 60 seconds"]
    catalog = models.beast_catalog()
    assert models.hallowed_monarch_model([], True, 0.1, 1, "", catalog) == ([], [])
    mods, notes = models.hallowed_monarch_model(line, False, 0.1, 1, "", catalog)
    assert mods == [] and "Normal" in notes[0]["basis"]
    assert models.hallowed_monarch_model(line, True, 0.1, 0, "", catalog)[0] == []
    one, notes = models.hallowed_monarch_model(line, True, 0.05, 1, "test", catalog)
    assert one and all(m.get("minion") for m in one) and "95%" in notes[0]["value"]  # (1 - e^-3)
    four, _ = models.hallowed_monarch_model(line, True, 0.05, 4, "test", catalog)
    big = max(one, key=lambda m: abs(m["value"]))
    same = next(m for m in four if m["name"] == big["name"] and m["type"] == big["type"])
    assert same["value"] == pytest.approx(big["value"] / 4, rel=0.02, abs=0.02)
    # (FIX1, U334) two Links at once: each kill picks one of the two, so a lone main minion holds them 1 - e^-1.5 of the time
    shared, notes = models.hallowed_monarch_model(line, True, 0.05, 1, "test", catalog, links=(1, 2))
    same = next(m for m in shared if m["name"] == big["name"] and m["type"] == big["type"])
    assert same["value"] == pytest.approx(big["value"] * 0.7769 / 0.9502, rel=0.02, abs=0.02) and "at random" in notes[0]["basis"]
    assert models.hallowed_monarch_model(line, True, 0.05, 1, "", catalog, {models.MONARCH_ENTRY}) == ([], [])


# --- Sculpted Suffering: "Fully Armour Broken enemies you kill with Hits Shatter" -------------------------------------
def test_full_break_shatter_share():
    # (40% Break x3 against Normal: the King's totem (1,318 Life) stays below 5,375 Armour; Atziri's acolyte breaks)
    totem, acolyte = (0.0688, 1318.0, 5375.0, "Normal"), (0.0222, 32956.0, 5375.0, "Normal")
    assert models.add_full_break_share(0.4, [totem]) == 0.0
    assert models.add_full_break_share(0.4, [acolyte]) == 1.0
    assert models.add_full_break_share(0.4, [totem, acolyte]) == pytest.approx(0.0222 / (0.0688 + 0.0222))
    assert models.add_full_break_share(0.0, [acolyte]) == 0.0
    # (a Rare breaks x1, a Magic x2)
    assert models.add_full_break_share(0.4, [(1.0, 10000.0, 5000.0, "Rare")]) == 0.0
    assert models.add_full_break_share(0.4, [(1.0, 10000.0, 5000.0, "Magic")]) == 1.0
    line = ["Fully Armour Broken enemies you kill with Hits Shatter"]
    assert models.shatter_kill_chance(line, {models.ADD_FULL_BREAK_KEY: 0.25}) == pytest.approx(0.25)
    assert models.shatter_kill_chance(line, {}) == 0.0
    chill = ["Enemies Chilled by your Hits can be Shattered as though Frozen"]
    both = models.shatter_kill_chance(line + chill, {models.ADD_FULL_BREAK_KEY: 0.5, "ChillChanceOnHit": 50})
    assert both == pytest.approx(0.75)


def test_shapeshift_bonuses_scale_pobs_form_mods():
    from builder.search import models

    mods, notes = models.shapeshift_bonus_model(["25% increased bonuses gained from Shapeshifting forms"], 80)
    got = {(m["name"], m.get("condition")): m["value"] for m in mods}
    assert got[("ArmourAppliesToFireDamageTaken", "BearForm")] == pytest.approx(7.5)
    assert got[("Armour", "BearForm")] == pytest.approx(200)
    assert got[("MovementSpeed", "WolfForm")] == pytest.approx(7.5)
    assert got[("StunThreshold", "WyvernForm")] == pytest.approx(12.5)
    assert notes and notes[0]["entry"] == models.SHAPESHIFT_BONUS_ENTRY
    less, _ = models.shapeshift_bonus_model(["10% reduced bonuses gained from Shapeshifting forms"], 0)
    assert all(m["value"] < 0 for m in less) and not any(m["name"] == "Armour" for m in less)
    assert models.shapeshift_bonus_model(["+5 to Strength"], 80) == ([], [])


def test_armour_to_allies_from_the_body_armour():
    from builder.search import models

    mods, notes = models.ally_armour_model(["Grants 15% of this item's Armour to Allies in your Presence"], 3000)
    assert len(mods) == 1 and mods[0]["name"] == "Armour" and mods[0]["value"] == pytest.approx(450)
    assert mods[0].get("minion")
    assert models.ally_armour_model(["Grants 15% of this item's Armour to Allies in your Presence"], 0)[0] == []
    assert models.ALLY_ARMOUR_LINE.match("Grants 10% of this item's Armour to Allies in your Presence")


def test_glory_when_hit_at_the_enemy_hit_rate():
    from builder.search import models

    line = ["Generate 1 Glory when Hit by an Enemy"]
    assert models.glory_lines(line, {"_hits_taken_rate": 0.4})["hit"] == pytest.approx(0.4)
    assert models.glory_lines(line, {"_hits_taken_rate": 5.0})["hit"] == pytest.approx(2.0)  # (0.5 s per monster)
    none = models.glory_lines(line, {})
    assert none["hit"] == 0 and none["unread"]
