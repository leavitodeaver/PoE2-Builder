"""POBAFIX3 (the manager's ruling, 10 Dec 06:39): in the floors a part-time box adds no benefit whichever way its gate
points ("while X" or "while NOT X") and every part-time cost counts (objective.NEGATED_BOX_LINES' note)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.request.constraints import Penalty
from builder.search import objective as objective_mod
from builder.search.objective import negated_boxes, worst_per_floor

BLACK_DOUBT = "While not on Full Life, Sacrifice 10% of maximum Mana per Second to Recover that much Life"


def test_negated_boxes_by_the_builds_lines():
    names = {"conditionFullLife", "conditionEnemyShocked", "flaskSlot:Flask 1:Ruby"}
    assert negated_boxes(names, [BLACK_DOUBT]) == {"conditionFullLife"}
    assert negated_boxes(names, ["20% faster start of Energy Shield Recharge when on Full Life"]) == set()
    assert negated_boxes(names, ["10% increased Damage while under no Flask Effects"]) == {"flaskSlot:Flask 1:Ruby"}
    hit = {"conditionBeenHitRecently"}
    assert negated_boxes(hit, ["Evasion Rating is doubled if you have not been Hit Recently"]) == hit
    assert negated_boxes(hit, ["35% less Damage taken if you haven't been Hit Recently"]) == hit
    assert negated_boxes(hit, ["10% increased Armour if you've been Hit Recently"]) == set()
    assert negated_boxes({"conditionCritRecently"},
                         ["Cannot Regenerate Mana if you haven't dealt a Critical Hit Recently"]) == {"conditionCritRecently"}


def test_each_floor_at_its_worst_state():
    live = [("Skill cost sustain: Mana", 0.4, False)]
    off = [("Life", 0.2, False), ("Skill cost sustain: Mana", 0.1, False)]
    assert sorted(worst_per_floor(live, [off])) == [("Life", 0.2, False), ("Skill cost sustain: Mana", 0.4, False)]
    assert worst_per_floor([], []) == []


class _FloorBuild:
    """Two part-time boxes: On Full Life (The Black Doubt: off = +200 Life a second, -40 Mana a second) and the boss
    Shocked (a "while X" benefit: on = +30 Life a second)."""

    def __init__(self):
        self.config = {"conditionFullLife": True, "conditionEnemyShocked": True}

    @property
    def stats(self):
        life, mana = 70.0, 50.0
        if not self.config.get("conditionFullLife"):
            life, mana = life + 200.0, mana - 40.0
        if self.config.get("conditionEnemyShocked"):
            life += 30.0
        return {"LifeRegenRecovery": life, "ManaRegenRecovery": mana, "dps": 1000.0}

    def set_config(self, values):
        self.config.update(values)

    def call(self, method, **kwargs):
        if method == "sourceLines":
            return {"lines": [{"text": BLACK_DOUBT, "source": "item"}]}
        assert method == "getConfig"
        return {"input": dict(self.config)}


def _search(build):
    from builder.search.inner import Search

    active = {"conditionFullLife": {"label": "On Full Life", "value": True},
              "conditionEnemyShocked": {"label": "Shocked", "value": True}}
    build.objective = SimpleNamespace(dps=lambda stats: stats["dps"])
    search = SimpleNamespace(build=build, uptime_cache={}, uptime_floor={},
                             assumptions=SimpleNamespace(apply=lambda: False),
                             conditions=SimpleNamespace(active=active, uptimes={"conditionFullLife": 0.6,
                                                                                "conditionEnemyShocked": 0.5}))
    search.floor_without = Search.floor_without.__get__(search)
    return search


def test_floor_without_adds_the_mixed_states_for_a_negated_box():
    build = _FloorBuild()
    search = _search(build)
    states = search.floor_without({"conditionFullLife": 0.6, "conditionEnemyShocked": 0.5}, None)
    # all off; the negated box on and the rest off (every benefit off); the negated box off alone (every cost on)
    assert states == [{"LifeRegenRecovery": 170.0, "ManaRegenRecovery": -40.0},
                      {"LifeRegenRecovery": -30.0},
                      {"LifeRegenRecovery": 200.0, "ManaRegenRecovery": -40.0}]
    assert build.config == {"conditionFullLife": True, "conditionEnemyShocked": True}  # put back


def test_the_life_floor_gets_no_benefit_from_either_box_and_the_drain_counts(monkeypatch):
    from builder.data import GameData
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    ctx = Context(make_payload(BuildRequest(main_skill="Ice Nova", floors={"resists": {}, "movement_speed": None,
                                                                            "survive_boss_hits": False})))
    objective = objective_mod.Objective(ctx)
    objective.penalties = [Penalty("Life regeneration", "LifeRegenRecovery", 90.0)]
    build = _FloorBuild()
    objective.floor_deltas = _search(build).floor_without({"conditionFullLife": 0.6, "conditionEnemyShocked": 0.5}, None)
    live = {**build.stats, "ManaPerSecondCost": 200.0}  # 100 Life a second; Mana 50 against 200: 25%, met
    labels = {label: amount for label, amount, _ in objective.deficits(live)}
    # Life: 70 a second with neither box's benefit (before: the off state's 270 hid the Shocked loss)
    assert labels["Life regeneration"] == pytest.approx((90 - 70) / 90)
    # Mana: the drain counts (10 against 200: 5%, short of 10%)
    assert labels["Skill cost sustain: Mana"] == pytest.approx((objective_mod.SUSTAIN_FLOOR - 10 / 200)
                                                              / objective_mod.SUSTAIN_FLOOR)


# The Black Doubt's cap (recovery.BLACK_DOUBT's note) ------------------------------------------------------------------


def _doubt(stats, full=False):
    from builder.search import recovery

    income = recovery.Income()
    rows = recovery.black_doubt_cap(income, [BLACK_DOUBT], stats, full)
    return income, rows


def test_black_doubt_takes_only_the_mana_left_after_skills():
    # 1,000 Mana: PoB drains 100/s for 100 Life/s (x1.2 Life Recovery rate: 120); regen 130/s less the drain = 30 net
    stats = {"Mana": 1000.0, "ManaRegenRecovery": 30.0, "ManaPerSecondCost": 80.0, "LifeRecoveryRateMod": 1.2}
    income, rows = _doubt(stats)
    # 130 refill - 80 skills = 50 left: 50 sacrificed for 60 Life; 50 Mana back, 60 of PoB's 120 Life off
    assert income.rates["ManaSacrificeCapped"] == pytest.approx(50.0)
    assert income.rates["LifeSacrificeCapped"] == pytest.approx(-60.0)
    assert "drain first" in rows[0]["label"] and "short by 0.0" not in rows[0]["basis"]
    assert income.pool("Mana") == 0.0 and income.pool("Life") == 0.0  # (corrections, not event income)


def test_black_doubt_with_mana_to_spare_or_on_full_life_changes_nothing():
    rich = {"Mana": 1000.0, "ManaRegenRecovery": 300.0, "ManaPerSecondCost": 80.0}
    income, rows = _doubt(rich)
    assert income.rates["ManaSacrificeCapped"] == 0.0 and income.rates["LifeSacrificeCapped"] == 0.0 and rows
    income, rows = _doubt({"Mana": 1000.0, "ManaRegenRecovery": 30.0, "ManaPerSecondCost": 80.0}, full=True)
    assert income.rates["ManaSacrificeCapped"] == 0.0 and rows == []


def test_black_doubt_skills_short_already_sacrifices_nothing():
    stats = {"Mana": 1000.0, "ManaRegenRecovery": -50.0, "ManaPerSecondCost": 80.0}  # 50 refill < 80 spent
    income, _ = _doubt(stats)
    assert income.rates["ManaSacrificeCapped"] == pytest.approx(100.0)
    assert income.rates["LifeSacrificeCapped"] == pytest.approx(-100.0)
    from builder.search.objective import sustain

    # the sustain floor then reads the skills' own refill: 50 / 80, as without the ring
    assert sustain({**stats, **income.rates})[0] == pytest.approx(50 / 80)


# Ranks 841 / 842: the boss's crits on you (models.crit_on_you_mods' note) ------------------------------------------------


def test_morior_invictus_reads_its_filled_sockets_and_berek_its_chilled_share():
    from builder.search import models

    raw = "\n".join(["Rarity: UNIQUE", "Morior Invictus", "Grand Regalia", "Sockets: S S S S", "Rune: Soul Core of Tacati",
                     "Rune: None", "Rune: Desert Rune", "Implicits: 0"])
    assert models.filled_sockets(raw) == 2 and models.filled_sockets("Rarity: Normal\nGrand Regalia") == 0
    lines = [{"source": "item:Body Armour", "text": "Hits against you have 20% reduced Critical Damage Bonus per Socket filled"},
             {"source": "item:Ring 1", "text": "Hits against you have 50% reduced Critical Hit Chance while you are Chilled"}]
    mods, notes = models.crit_on_you_mods(lines, {"Body Armour": SimpleNamespace(raw=raw)}, 0.3, "test")
    morior, berek = mods
    assert (morior["name"], morior["type"], morior["value"], morior.get("enemy")) == ("CritMultiplier", "INC", -40.0, True)
    assert (berek["name"], berek["type"], berek["value"]) == ("EnemyCritChance", "INC", -15.0)
    assert len(notes) == 2
    # the floors' state (Chilled share 0): Berek's adds nothing, Morior's stays
    mods, notes = models.crit_on_you_mods(lines, {"Body Armour": SimpleNamespace(raw=raw)}, 0.0, "floors")
    assert [m["name"] for m in mods] == ["CritMultiplier"] and len(notes) == 2


# Item (3): the "Recently" boxes at their share, "Have Energy Shield" from the flows, plain Soul Eater ----------------------


def test_hit_and_blocked_recently_are_boxes_with_a_share(monkeypatch):
    from builder.search import boss_hits, conditions

    boxes = {c.var: c for c in conditions.CONDITIONS}
    for var in ("conditionBeenHitRecently", "conditionBlockedRecently"):
        assert boxes[var].uptime_fn is not None
    monkeypatch.setattr(boss_hits, "gain_floor", lambda stats, read: (1 - (1 - 0.3) ** (4.0 / 2.0), ""))
    share = conditions.hit_recently_share({})
    assert share == pytest.approx(1 - 0.7 ** 2)  # 51%: before, under 90% the box was off all fight
    assert boxes["conditionBeenHitRecently"].stat({}) and boxes["conditionBeenHitRecently"].uptime_fn({}) == share
    monkeypatch.setattr(conditions.bosses, "benefit_skill_time", lambda stats, stand=True: 2.0)
    monkeypatch.setattr(boss_hits, "block_share", lambda stats: 0.25)
    assert conditions.blocked_recently_share({}) == pytest.approx(1 - 0.75 ** 2)


def test_have_energy_shield_follows_the_flows(monkeypatch):
    from builder.search import conditions, recovery

    assert recovery.have_es_share({"EnergyShield": 0})[0] == 0.0
    monkeypatch.setattr(recovery, "_es_flows", lambda stats: (100.0, 150.0, 120.0, 0.0))
    assert recovery.have_es_share({"EnergyShield": 500})[0] == 1.0
    # outpaced (AUDIT72 A67-93: no flat 0): regeneration etc. beside Recharge put some back at once: held nearly all fight
    monkeypatch.setattr(recovery, "_es_flows", lambda stats: (100.0, 60.0, 0.0, 10.0))
    share, how = recovery.have_es_share({"EnergyShield": 500})
    assert share == 1.0 and "outpace" in how and "Unholy Might" in how
    # Recharge its only recovery: held the share of the fight Recharge runs (40 of 100 a second recharged: 40%)
    monkeypatch.setattr(recovery, "_es_flows", lambda stats: (100.0, 40.0, 40.0, 0.0))
    assert recovery.have_es_share({"EnergyShield": 500, "EnergyShieldRecharge": 100})[0] == pytest.approx(0.4)
    monkeypatch.setattr(recovery, "_es_flows", lambda stats: (100.0, 0.0, 0.0, 10.0))
    share, how = recovery.have_es_share({"EnergyShield": 500})
    assert share == 0.0 and "outpace" in how
    assert conditions.have_es_box_share({"EnergyShield": 500, "_have_es": (0.0, how)}) == 0.0
    assert conditions.have_es_box_share({"EnergyShield": 500}) == 1.0  # (no line reads it: as before)
    assert conditions.HAVE_ES_LINE.search("50% more Mana Cost of Skills if you have no Energy Shield")
    assert conditions.HAVE_ES_LINE.search("You have Unholy Might while you have no Energy Shield")


def test_plain_soul_eater_is_read():
    from builder.search import assumptions

    assert assumptions.SOUL_PLAIN.match("Soul Eater") and not assumptions.SOUL_PLAIN.match("Soul Eater Rare")


def test_flask_charges_used_and_gained_by_pool():
    """(POBAFIX3; POBA2D ranks 103 / 385 / 421, POBA3E's #966) the build's Flask Charges used / Life / Mana Flask Charges
    gained lines reach a Life / Mana flask's uses and charges (flasks.Charges.life_used_inc's note)."""
    from builder.search import flasks

    life = {"kind": "Flask", "pool": "Life", "chargesUsed": 10}
    mana = {"kind": "Flask", "pool": "Mana", "chargesUsed": 10}
    assert flasks.charges_per_use(life, flasks.Charges()) == 10  # (no line: as before)
    gain = flasks.Charges(life_used_inc=-20.0, life_used_more=0.5, mana_used_inc=-30.0, mana_used_more=0.5,
                          flask_not_consume=10.0)
    assert flasks.charges_per_use(life, gain) == pytest.approx(10 * 0.8 * 0.5 * 0.9)
    assert flasks.charges_per_use(mana, gain) == pytest.approx(10 * 0.7 * 0.5 * 0.9)
    charm = {"kind": "Charm", "chargesUsed": 10}
    assert flasks.charges_per_use(charm, gain) == 10  # (charms read their own Charm Charges used lines only)
    base = flasks.Charges(flask=1.0, flask_gain_inc=10.0)
    raised = flasks.Charges(flask=1.0, flask_gain_inc=10.0, life_gain_inc=30.0, mana_gain_inc=20.0)
    assert flasks.charges_per_second(life, base, "Life") == pytest.approx(1.1)
    assert flasks.charges_per_second(life, raised, "Life") == pytest.approx(1.4)
    assert flasks.charges_per_second(mana, raised, "Mana") == pytest.approx(1.3)
    assert flasks.Charges.from_bridge({"lifeChargesUsedInc": -20, "lifeChargesUsedMore": 0.5, "lifeFlaskGainInc": 30,
                                       "manaFlaskGainInc": 20}).life_used_more == 0.5


@pytest.mark.parametrize("enemy, target", [
    ("40% increased Armour and Evasion Rating if you've killed a Taunted Enemy Recently",
     "40% increased Armour and Evasion Rating if you've killed a Taunted Target Recently"),
    ("20% increased Elemental Damage if you've Killed a Cursed Enemy Recently",
     "20% increased Elemental Damage if you've Killed a Cursed Target Recently"),
    ("10% increased Damage if you've Killed an Enemy Recently", "10% increased Damage if you've Killed a Target Recently"),
    ("Adds 1 to 10 Lightning Damage for each Shocked Enemy you've Killed Recently",
     "Adds 1 to 10 Lightning Damage for each Shocked Target you've Killed Recently"),
])
def test_killed_recently_lines_read_both_wordings(enemy, target):
    """(AUDIT73 A67-94) recovery.KILLED_RECENTLY / KILLED_EACH take 1.0's "Target" as well as "Enemy" (as the ledger's
    match does since 9158448dd): each wording gives the same modifiers and the same row value."""
    from builder.search import recovery

    kills = (0.25, 0.5, "adds")
    kinds = {"Taunted": (1.0, "a Taunt"), "Cursed": (1.0, "a curse"), "Shocked": (0.5, "50%")}
    assert recovery.killed_recently_match(enemy) and recovery.killed_recently_match(target)
    a, b = recovery.killed_recently_lines([enemy], kills, kinds), recovery.killed_recently_lines([target], kills, kinds)
    assert a[0] and a[0] == b[0]
    assert [r["value"] for r in a[1]] == [r["value"] for r in b[1]]


def test_lone_warrior_blocks_the_ally_regeneration_lines():
    """(POBAFIX3; POBA4C rank 960, RESEARCH105 R105-9) "Your Aura Buffs do not affect Allies": no "Allies in your Presence"
    regeneration reaches a minion; PoB's own value (which already drops its ExtraAura parse) stays; the how names the
    other reading."""
    from builder.search import models

    lines = ["Allies in your Presence Regenerate 3% of their Maximum Life per second",
             "Allies in your Presence Regenerate 2% of your Maximum Life per second"]
    plain, _ = models.minion_regen(20.0, 1000.0, 3000.0, lines)
    assert plain == pytest.approx(20 + 30 + 0.02 * (3000 - 1000))
    blocked, how = models.minion_regen(5.0, 1000.0, 3000.0, lines + ["Your Aura Buffs do not affect Allies"])
    assert blocked == 5.0 and "other reading" in how
    assert models.minion_regen(5.0, 1000.0, 3000.0, ["Your Aura Buffs do not affect Allies"])[0] == 5.0
    assert not models.aura_buffs_blocked(["Auras from your Skills do not affect Allies"])


def test_no_life_regeneration_blocks_the_regenerate_over_1_second_lines():
    """(POBAFIX3; POBA4C rank 955, RESEARCH105 R105-8) "Regenerate ... Life over 1 second when ..." is Life Regeneration:
    "You have no Life Regeneration" leaves it at 0 (a row names the other reading); a Leech on cast stays."""
    from builder.search import recovery

    lines = ["Regenerate 10% of your Armour as Life over 1 second when you Block",
             "Regenerate 30 Life over 1 second when you Cast a Spell",
             "Leeches 1% of maximum Life when you Cast a Spell",
             "Regenerate 5% of maximum Life over 1 second when Stunned"]
    stats = {"Life": 1000.0, "Armour": 2000.0}
    rates = dict(blocked=0.5, casts=2.0, cast_how="t", stunned=0.1, stunned_how="t")
    plain = recovery.Income()
    recovery.hit_income(plain, stats, lines, **rates)
    assert plain.rates["LifeOnEventRecovery"] == pytest.approx(0.1 * 2000 * 0.5 + (30 + 10) * 2 + 0.05 * 1000 * 0.1)
    for line in ("You have no Life Regeneration", "Life Regeneration has no effect"):
        none = recovery.Income()
        recovery.hit_income(none, stats, lines + [line], **rates)
        assert none.rates["LifeOnEventRecovery"] == pytest.approx(10 * 2)  # (the cast Leech alone)
        assert sum("other reading" in p for p in none.parts) == 3


def test_presence_lowest_resistance_reaches_the_skills_elemental_dot():
    """(POBAFIX3; POBA4C rank 800, RESEARCH105 R105-5) Sacred Flame's line reaches the main skill's own elemental damage
    over time by type (PoB: hits only), beside the Ignite, while the boss is in your Presence."""
    from builder.search import models

    line = "Enemies in your Presence Resist Elemental Damage based on their Lowest Resistance"
    resists = {"found": True, "Fire": 50, "Cold": 20, "Lightning": 40}
    dots = {"FireDot": 100.0, "ColdDot": 50.0, "LightningDot": 60.0, "TotalDotInstance": 210.0, "TotalDot": 420.0}
    inside = {"_boss_in_presence": True, "_boss_presence_how": "t"}
    mods, notes = models.presence_lowest_ignite([line], resists, inside, "Flame Wall", dots=dots)
    extra = 2 * (100 * (0.8 / 0.5 - 1) + 60 * (0.8 / 0.6 - 1))  # (Cold is the lowest: x1)
    added = [m for m in mods if "PresenceLowestDot" in str(m)]
    assert len(added) == 1 and models.added_total(added) == pytest.approx(extra, rel=1e-3)
    assert any("AilmentMagnitude" in str(m) for m in mods) and len(notes) == 2
    out_mods, out_notes = models.presence_lowest_ignite([line], resists, {"_boss_in_presence": False}, "Flame Wall",
                                                        dots=dots)
    assert out_mods == [] and len(out_notes) == 2
    # Fire the lowest: no Ignite change, the Cold / Lightning DoT still gains
    mods, _ = models.presence_lowest_ignite([line], {"found": True, "Fire": 10, "Cold": 40, "Lightning": 40}, inside,
                                            "Flame Wall", dots={"ColdDot": 50.0, "TotalDotInstance": 50.0, "TotalDot": 50.0})
    assert [m for m in mods if "AilmentMagnitude" in str(m)] == [] and models.added_total(mods) == pytest.approx(
        50 * (0.9 / 0.6 - 1), rel=1e-3)


def test_mutable_star_multiplies_the_largest_defend_with_line(monkeypatch):
    """(POBAFIX3; POBA4C ranks 788-791, RESEARCH105 R105-4) one ArmourDefense MAX of (1 + other) x (1 + star) - 1.
    (HOTMECH1) The 0.5 rules' reading; under 1.0 (the 1.0.0b Hotfix) PoB's MAX leads: tests/test_hotmech1.py."""
    from builder.search import models

    monkeypatch.setenv("POE2_RULES", "0.5")

    line = "Defend against Hits as though you had 1% more Armour per 1% current Energy Shield"
    mods, notes = models.mutable_star_armour([line], {"found": True, "others": 100.0, "star": 80.0})
    assert len(mods) == 1 and mods[0]["name"] == "ArmourDefense" and mods[0]["type"] == "MAX"
    assert mods[0]["value"] == pytest.approx(100 * (2.0 * 1.8 - 1))
    assert "x1.800" in notes[0]["value"] and "Row: PoB's reading x2.000" in notes[0]["basis"]
    assert models.mutable_star_armour([line], {"found": True, "others": 0.0, "star": 80.0}) == ([], [])  # (star alone: PoB's)
    assert models.mutable_star_armour(["Defend with 200% of Armour"], {"found": True, "others": 100, "star": 80}) == ([], [])
    assert models.mutable_star_armour([line], {"found": True, "others": 100.0, "star": 80.0},
                                      {models.MUTABLE_STAR_ENTRY}) == ([], [])


def test_equal_resistance_rows_keep_pobs_reading():
    """(POBAFIX3; POBA4C ranks 804 / 873, RESEARCH105 R105-6 / R105-7) labelled rows only: Doryani's override with the
    debuffs-after reading; Carrion Call's minion cap with the no-cap reading."""
    from builder.search import models

    doryani = "Enemies in your Presence have Lightning Resistance equal to yours"
    parts = {"found": True, "elements": {"Lightning": {"yours": 75, "debuff": -30, "floor": -200}}}
    rows = models.equal_resist_rows([doryani], parts)
    assert len(rows) == 1 and rows[0]["value"].startswith("x1.000") and f"x{0.55 / 0.25:.3f}" in rows[0]["basis"]
    assert models.equal_resist_rows([doryani], {"found": True, "elements": {"Lightning": {"yours": 75, "debuff": 0}}}) == []
    carrion = "Minions' Resistances are equal to yours"
    minions = {"Skeletal Warrior": {"FireResist": 75, "ColdResist": 75, "LightningResist": 75, "ChaosResist": 20}}
    rows = models.equal_resist_rows([carrion], None, minions, {"Fire": 80, "Cold": 75, "Lightning": 70, "Chaos": 20})
    assert len(rows) == 1 and "Fire 75%" in rows[0]["basis"] and "Cold" not in rows[0]["basis"]
    assert models.equal_resist_rows([carrion], None, minions, {"Fire": 75, "Cold": 75, "Lightning": 75}) == []
