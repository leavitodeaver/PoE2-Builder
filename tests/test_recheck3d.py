"""RECHECK3D (11 Dec 2026): the 1.0 re-check's fix lane. Each test names the 1.0 export row it rests on."""
import pytest

from builder.data import tool_uniques_for_rules
from builder.search import conditions, flasks, mecha2, models, r10_mechc2, recovery


# --- (a) the readers keyed on the patch notes' wording now read the REAL 1.0 lines (RECHECK3C's helper, h_verdicts) ---
# Each real line below is the 1.0 PoB overlay's ModItemExclusive.lua text (data/pob-data-1_0/game-27312575), the same
# words as the 1.0 export's Mods row's stat description.
BRISK_REAL = "Consume a Corpse in your Presence every 3 seconds"  # UniqueConsumeNearbyCorpse1
NEB_CHAOS_REAL = ("Damaging Attacks which do not already consume Endurance Charges consume an Endurance Charges if able to "
                  "Gain 150% of damage as Chaos damage")  # UniqueConsumeEnduranceChargeChaosDamage1
NEB_CRIT_REAL = ("Damaging Attacks which do not already consume Endurance Charges consume an Endurance Charges if able to "
                 "Critically Hit")  # UniqueConsumeEnduranceChargeAlwaysCrit1 (the 1.0 client's words for the 0.5 line)
SENTRY_REAL = ["Ignites you inflict deal Damage 10% faster per Ignite you",
               "have inflicted Recently, up to a maximum of 200%"]  # UniqueIgnitesFasterBurnPerRecentIgnite1 (two lines)
OLROTH_REAL = ["Lose 50% of current Runic Ward when Effect ends to gain",
               "200% of that amount as Guard for 10 seconds"]  # UniqueFlaskWardGainedAsGuard2 (two lines)
MEG_RAGE_REAL = "Gain 5 Rage when any Life Flask effect ends if you have at least 200 Strength"
MEG_GLORY_REAL = "Skills which require Glory generate 10 Glory every second if you have used a Life Flask Recently"


def test_briskwrap_tick_reads_the_1_0_order_and_the_notes():
    assert flasks._brisk_every(BRISK_REAL) == 3.0
    assert flasks._brisk_every("Every 3 seconds, Consume a Corpse in your Presence") == 3.0
    assert flasks._brisk_every("Every 3 seconds, Consume a Corpse in your Presence to gain 1 Defiler") is None
    took, how = flasks.brisk_consumes([BRISK_REAL], corpses=1.0, asked=0.2)
    assert took == pytest.approx(1 / 3) and "every 3 s" in how
    took, _ = flasks.brisk_consumes([BRISK_REAL], corpses=0.25, asked=0.0)
    assert took == pytest.approx(0.25)  # (the corpses that lie spare cap it)


def test_nebuloch_1_0_lines_read():
    assert conditions.NEBULOCH_CRIT.match(NEB_CRIT_REAL)
    assert conditions.NEBULOCH_CRIT.match("Attacks consume an Endurance Charge to Critically Hit")
    assert not conditions.NEBULOCH_CRIT.match(NEB_CHAOS_REAL)
    assert r10_mechc2.nebuloch_spends(NEB_CHAOS_REAL, conditions.NEBULOCH_CRIT)
    assert r10_mechc2.nebuloch_spends(NEB_CRIT_REAL, conditions.NEBULOCH_CRIT)
    mods, notes = models.nebuloch_chaos_model([NEB_CHAOS_REAL], "Boneshatter", (0.5, "Endurance from X", 0.5, 1.0))
    assert [m["value"] for m in mods] == [pytest.approx(75.0)] and "150%" in notes[0]["basis"]


def test_nebuloch_chaos_line_off_under_the_0_5_rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not r10_mechc2.nebuloch_spends(NEB_CHAOS_REAL, conditions.NEBULOCH_CRIT)


def test_the_sentry_reads_its_two_line_1_0_mod():
    mods, notes = mecha2.sentry_mods(["Adds 25 to 40 Fire Damage", *SENTRY_REAL], 2.0, "test")
    assert [m["value"] for m in mods] == [pytest.approx(80.0)]  # (2 a second x 4 s x 10%, under the 200% cap)
    mods, _ = mecha2.sentry_mods(SENTRY_REAL, 10.0, "test")
    assert [m["value"] for m in mods] == [pytest.approx(200.0)]
    old = ["Your Ignites deal Damage 10% faster per Ignite you have inflicted Recently, up to a maximum of 200%"]
    assert mecha2.sentry_mods(old, 2.0, "test")[0]  # (the note's wording, still read)
    assert mecha2.sentry_mods(SENTRY_REAL[:1], 2.0, "test") == ([], [])  # (one fragment alone: nothing)


def test_olroths_two_line_1_0_mod_joins():
    joined = models.join_split_lines(["Instant Recovery", *OLROTH_REAL])
    m = next(m for t in joined if (m := recovery.WARD_END_GUARD_10.match(t.strip())))
    assert (m.group(1), m.group(2), m.group(3)) == ("50", "200", "10")
    assert len(joined) == 4  # (the fragments stay, one joined line added)


def test_meginords_1_0_lines_read():
    assert r10_mechc2.FLASK_ENDS.search(MEG_RAGE_REAL)
    stats = {"_events": {"LifeFlask": (0.125, "Flask 1")}, "Str": 250}
    rate, how = r10_mechc2.flask_end_event(MEG_RAGE_REAL, stats)
    assert rate == pytest.approx(0.125)
    glory, how = r10_mechc2.glory_during_life_flask(MEG_GLORY_REAL, stats)
    assert glory == pytest.approx(10 * 0.5)  # (a use every 8 s: one in the past 4 s half the time)


def test_meginords_lines_turn_on_the_flask_use_events():
    """conditions builds stats["_events"]["LifeFlask"] (Conditions._item_uses) only for texts that name a flask event:
    the 1.0 Meginord lines now do (before: "if you have used ..." and "when any Life Flask effect ends" named none, so
    both lines read 0 in a real run, an UNDERCOUNT)."""
    import inspect
    src = inspect.getsource(conditions.Conditions.evidence)
    assert "_r10_mechc2().FLASK_ENDS.search(t)" in src and "GLORY_IF_LIFE_FLASK_RECENTLY" in src
    assert not conditions.FLASK_EVENT.search(MEG_GLORY_REAL) and not conditions.FLASK_EVENT.search(MEG_RAGE_REAL)


@pytest.mark.parametrize("name,line", [
    ("Briskwrap", BRISK_REAL), ("Nebuloch", NEB_CHAOS_REAL),
    ("Olroth's Resolve", "\n".join(OLROTH_REAL)), ("The Sentry", "\n".join(SENTRY_REAL)),
])
def test_the_tools_1_0_copies_carry_the_export_words(name, line, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    raw = next(r["raw"] for r in tool_uniques_for_rules() if r["name"] == name)
    plain = "\n".join(l.replace("{version:3}", "") for l in raw.splitlines())
    assert line in plain


# --- (b) OVERCOUNTS: Executioner's damage on Hits only; Boneshatter's charges on Heavy Stuns only ----------------------
def test_executioner_damage_is_hits_only_and_held_while_worn():
    """The 1.0 KeywordPopups Executioner: "100% increased Culling Strike Threshold and 100% increased Damage with Hits
    against Enemies that are on Low Life"; the item line is "You have Executioner" (Mods UniqueHasExecutioner1)."""
    mods, notes = mecha2.executioner_mods(["You have Executioner"])
    cull, dmg = mods
    assert cull["name"] == "CullPercent" and cull["value"] == 100
    assert dmg["name"] == "Damage" and dmg["value"] == 100 and dmg["modFlags"] == ["Hit"]
    assert dmg["enemyCondition"] == "LowLife" and "Hits" in notes[0]["value"]


def test_the_executioner_line_turns_on_the_low_life_weighing():
    import inspect
    from builder.search import inner
    src = inspect.getsource(inner)
    assert "mecha2.EXECUTIONER_LINE.search(t) for t in lines" in src
    assert not conditions.LOW_LIFE_LINE.search("You have Executioner")  # (why the line needs its own trigger)


# --- (c) the 1.0 attack speed multipliers and Added Attack Times the tables missed (the 1.0 export) --------------------
def _attack(name, asm, added=0.0, mult=1.0):
    from builder.search.models import Skill
    skill = Skill(name, group=1, attack=True)
    skill.attack_speed_multiplier, skill.attack_time_added, skill.speed_mult = asm, added, mult
    return skill


@pytest.mark.parametrize("name,asm05,asm10,added", [
    ("Boneshatter", -40, 0, 0.45), ("Whirling Assault", -15, 0, 1.5), ("Earthquake", -25, 0, 0.2),
    ("Lightning Arrow", -10, 0, 0.0), ("Rolling Magma", -15, 0, 0.0), ("Elemental Sundering", -45, -20, 0.0),
    ("Glacial Cascade", -25, -20, 0.0), ("Stormcaller Arrow", -20, -10, 0.0)])
def test_1_0_attack_speed_of_base(name, asm05, asm10, added, monkeypatch):
    """GrantedEffectsPerLevel level 20, AttackSpeedMultiplier and _unnamed23 (Added Attack Time, ms): snapshot-26744644
    vs snapshot-27312575 (scratch/recheck3d/speed_sweep.py)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    old_total = 1.0 if name == "Whirling Assault" else 0.0  # (0.5's Total Attack Time, PoB's data)
    mods, notes = models.added_attack_time_1_0(_attack(name, asm05, old_total, 1.2))
    speed = [m for m in mods if m.get("key") == "attackSpeedMultiplier"]
    assert [m["value"] for m in speed] == [asm10]
    base = [m for m in mods if m.get("name") == "Speed" and m.get("type") == "BASE"]
    assert [m["value"] for m in base] == ([pytest.approx(added)] if added else [])
    assert models.added_attack_time_1_0(_attack(name, asm10, 0.0, 1.2)) == ([], [])  # (the data already 1.0: no change)


def test_shattering_spites_1_0_added_time_is_the_exports_half_second():
    assert models.ADDED_ATTACK_TIME_1_0["Shattering Spite"] == 0.5  # (ShatteringSpitePlayer _unnamed23 500; note: 0.45)


def test_the_1_0_speed_tables_off_under_0_5(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.added_attack_time_1_0(_attack("Boneshatter", -40)) == ([], [])
