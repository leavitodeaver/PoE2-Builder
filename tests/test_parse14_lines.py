"""PARSE14: 1.0 item lines PoB 1.0 can't read (the unread_10 list)."""
from types import SimpleNamespace

from builder.search import gear

ECHO = ("Echo of Kalandra\nPrimordial Blade\nLevelReq: 90\nSockets: J\nImplicits: 1\nBejewelled\n"
        "(150-200)% increased Physical Damage\nGain 10% of Physical Damage as Extra Fire Damage per Ruby Socketed\n"
        "Can only be wielded in the Main Hand\n")
PLAIN = "Plain\nPrimordial Blade\nImplicits: 0\n(150-200)% increased Physical Damage\n"


def _gear(locked=()):
    slots = {"Weapon 1": gear.SlotSpec("Two Hand Sword"), "Weapon 2": gear.SlotSpec("Two Hand Sword"),
             "Weapon 1 Swap": gear.SlotSpec("Two Hand Sword"), "Weapon 2 Swap": gear.SlotSpec("Two Hand Sword")}
    fake = SimpleNamespace(slots=slots, bans_kept_skill=lambda option: False, restriction=lambda slot: None,
                           build=SimpleNamespace(locked_slots=set(locked)))
    fake.dual_wields = lambda: gear.Gear.dual_wields(fake)
    return fake


def test_a_main_hand_only_item_is_no_choice_for_an_off_hand():
    echo, plain = SimpleNamespace(raw=ECHO), SimpleNamespace(raw=PLAIN)
    g = _gear()
    for slot in ("Weapon 2", "Weapon 2 Swap"):
        assert gear.Gear.allowed(g, slot, echo) is False
        assert gear.Gear.allowed(g, slot, plain) is True
    for slot in ("Weapon 1", "Weapon 1 Swap"):
        assert gear.Gear.allowed(g, slot, echo) is True
    tagged = SimpleNamespace(raw="X\nPrimordial Blade\n{variant:1}Can only be wielded in the Main Hand\n")
    assert gear.Gear.allowed(g, "Weapon 2", tagged) is False


def test_a_required_main_hand_only_unique_skips_the_off_hands():
    echo = SimpleNamespace(raw=ECHO, type="Two Hand Sword", sub_type=None, unique=True, base="Primordial Blade")
    plain = SimpleNamespace(raw=PLAIN, type="Two Hand Sword", sub_type=None, unique=True, base="Primordial Blade")
    assert gear.Gear.slot_for(_gear(), echo) == "Weapon 1"
    assert gear.Gear.slot_for(_gear(locked=("Weapon 1",)), echo) == "Weapon 1 Swap"
    assert gear.Gear.slot_for(_gear(locked=("Weapon 1", "Weapon 1 Swap")), echo) is None
    assert gear.Gear.slot_for(_gear(locked=("Weapon 1",)), plain) == "Weapon 2"


# --- Siegebreaker's revival cut reaches the callers that read the uncut timer before (PARSE13's gap) -------------------
from builder.search import models  # noqa: E402
from builder.search.models import Skill  # noqa: E402


def test_offering_casts_take_siegebreakers_cut():
    offering = next(iter(models.OFFERING_SECONDS))
    skills = [Skill(offering, group=1, cast_time=0.1),
              Skill("Raise Skeletal Warriors", group=2, summon={"persistent": True, "limit": 1})]
    plain, plain_how, _ = models.offering_casts(skills, [])
    stats = {models.BUNKER_STAT: (0.5, 1.5, "probe")}  # (0.5 casts/s x 1.5 s: the wait / 1.75)
    cut, cut_how, _ = models.offering_casts(skills, [], stats)
    assert plain > 0 and abs(cut / plain - 1.75) < 1e-6, (plain, cut, plain_how, cut_how)
    assert models.offering_casts(skills, [], {models.BUNKER_STAT: None})[0] == plain


def test_revive_seconds_reads_the_cut_only_with_casts():
    skel = [Skill("Raise Skeletal Warriors", group=2, summon={"persistent": True, "limit": 2})]
    base = models.revive_seconds(skel)[0]
    assert models.revive_seconds(skel, {models.BUNKER_STAT: (0.0, 1.5, "")})[0] == base
    assert abs(models.revive_seconds(skel, {models.BUNKER_STAT: (1.0, 1.5, "")})[0] - base / 2.5) < 1e-9


# --- Shatter on kill destroys the add's corpse (Loreweave / Venopuncture / Polcirkeln) --------------------------------
def test_shatter_kill_chance_from_the_lines():
    bleed = ["Bleeding Enemies you Kill with Hits Shatter"]
    chill = ["Enemies Chilled by your Hits can be Shattered as though Frozen"]
    stats = {"CritChance": 0, "BleedChanceOnHit": 40, "ChillChanceOnHit": 50}  # (no Cold hit: PoB's chance)
    assert models.shatter_kill_chance([], stats) == 0.0
    assert abs(models.shatter_kill_chance(bleed, stats) - 0.4) < 1e-9
    assert abs(models.shatter_kill_chance(chill, stats) - 0.5) < 1e-9
    assert abs(models.shatter_kill_chance(bleed + chill, stats) - 0.7) < 1e-9  # (1 - 0.6 x 0.5)
    attack = {"CritChance": 50, "MainHand.BleedChanceOnHit": 20, "MainHand.BleedChanceOnCrit": 100}
    assert abs(models.shatter_kill_chance(bleed, attack) - 0.6) < 1e-9  # (20% x 0.5 + 100% x 0.5)
    assert models.shatter_kill_chance(bleed, {"BleedChanceOnHit": 0}) == 0.0
    # (POE2T31149: Frostbolt's ChillChanceOnHit is 0 against the boss; its Cold hit Chills the add it kills)
    assert models.shatter_kill_chance(chill, {"ChillChanceOnHit": 0, "ColdHitAverage": 120}) == 1.0
    assert models.shatter_kill_chance(chill, {"MainHand.ColdHitAverage": 5}) == 1.0
    assert models.shatter_kill_chance(chill, {"ChillChanceOnHit": 0, "ColdHitAverage": 0}) == 0.0


def test_shattered_kills_leave_fewer_add_corpses():
    stats = {models.ADD_KILLS_STAT: 2.0, models.KILLS_DESTROYED_STAT: 0.8 * 0.5}  # (hit share 0.8 x Shatter 0.5)
    assert abs(models.add_corpse_rate(stats) - 2.0 * 0.6) < 1e-9


def test_purify_on_kill_line():
    assert models.PURIFY_ON_KILL.match("Purifies on Killing Blow")
    assert not models.PURIFY_ON_KILL.match("Purifies on Killing Blow with Spells")


# --- Keeper of the Arc's 1.0 Runic Influx at its cycle's average -----------------------------------------------------
def test_runic_influx_reads_its_average():
    from builder.ledger import translate

    assert translate("Runic Influx")[1] == ["25% less Damage taken from Hits", "25% less Damage over Time taken"]
    assert translate("Runic Influx: 40% less Damage taken from Hits, scaling down to 10% over 10 seconds, then back up "
                     "to 40%")[1] == ["25% less Damage taken from Hits"]
    assert translate("Runic Influx: 10% less Damage taken from Damage over Time, scaling up to 40% over 10 seconds, "
                     "then back down to 10%")[1] == ["25% less Damage over Time taken"]


# --- Ervig's Cane: "Enemies you Heavy Stun are permanently Crushed" -------------------------------------------------
ERVIG = ["Enemies you Heavy Stun are permanently Crushed"]


def test_heavy_stun_crush_from_the_first_stun(monkeypatch):
    from builder.search import conditions

    assert models.heavy_stun_crush([], {}) == (0.0, "")
    monkeypatch.setattr(models, "heavy_stun_reading", lambda stats: (0.5, "probe", None))
    monkeypatch.setattr(conditions, "boss_pool", lambda name, reading=None: 1000.0)
    up, how = models.heavy_stun_crush(ERVIG, {"FullDPS": 100.0})  # (a 10 s fight, the first stun after 2 s)
    assert abs(up - 0.8) < 1e-9, how
    assert models.heavy_stun_crush(ERVIG, {"FullDPS": 0.0})[0] == 1.0  # (the fight's length not read: steady)
    monkeypatch.setattr(models, "heavy_stun_reading", lambda stats: (0.0, "no stun", None))
    assert models.heavy_stun_crush(ERVIG, {"FullDPS": 100.0})[0] == 0.0


def test_heavy_stun_crush_on_map_monsters(monkeypatch):
    monkeypatch.setattr(models, "heavy_stun_reading",
                        lambda stats: (0.4, "map bar", {"alive": 4.0, "first": 1.0, "n": 1.0, "d": 1.0, "every": 2.5}))
    assert abs(models.heavy_stun_crush(ERVIG, {})[0] - 0.75) < 1e-9


def test_dionadair_1_0_wording_doubles_the_raised_threshold():
    from builder.ledger import model_entry
    from builder.search import recovery

    for line in ("Stun Threshold is Doubled while Blocking", "Double Stun Threshold while Shield is Raised"):
        assert recovery.RAISED_DOUBLE.match(line)
        assert model_entry(line).id == "model-read-raised-shield-stun-threshold"


# --- The Thaumic Draw: "Benefits granted by Archmage / Mana Tempest also apply to Attacks" ---------------------------
THAUMIC = ["Benefits granted by Archmage also apply to Attacks", "Benefits granted by Mana Tempest also apply to Attacks"]


def test_thaumic_mana_tempest_twin_only_with_the_line():
    from builder.search import parse14_lines

    spell = "Gain 1% of Damage as Extra Lightning Damage with Spells"
    assert parse14_lines.attack_twins("mana_tempest", spell, THAUMIC) == [
        "Gain 1% of Damage as Extra Lightning Damage with Attacks"]
    assert parse14_lines.attack_twins("mana_tempest", spell, THAUMIC[:1]) == []  # (Archmage's line only)
    assert parse14_lines.attack_twins("lunar_blessing", spell, THAUMIC) == []
    assert parse14_lines.attack_twins(None, spell, THAUMIC) == []


def test_thaumic_archmage_on_attacks_while_active():
    from builder.search import parse14_lines

    archmage = models.Skill("Archmage")
    mods, notes = parse14_lines.archmage_attack_lines(THAUMIC, [models.Skill("Lightning Arrow", attack=True), archmage])
    assert [m["line"] for m in mods] == ["Gain 1% of Damage as Extra Lightning Damage with Attacks per 100 maximum Mana"]
    assert mods[0]["scale"] == 4.0 and notes[0]["entry"] == parse14_lines.ENTRY
    assert parse14_lines.archmage_attack_lines(THAUMIC, [models.Skill("Lightning Arrow")])[0] == []  # (not active: 0)
    assert parse14_lines.archmage_attack_lines(THAUMIC[1:], [archmage]) == ([], [])  # (no Archmage line)
    archmage.level_stats[parse14_lines.ARCHMAGE_STAT] = 5.0
    assert parse14_lines.archmage_attack_lines(THAUMIC, [archmage])[0][0]["scale"] == 5.0


def test_thaumic_ledger_entry():
    from builder.ledger import model_entry

    for line in THAUMIC:
        assert model_entry(line).id == "parse14-model-thaumic-draw"


def test_ako_bell_limit_reaches_the_all_bells_row():
    from builder.search import parse14_lines

    assert parse14_lines.bell_limit_plus(["Skills which create Bells have +2 to Limit", "+5 to Strength"]) == 2.0
    assert parse14_lines.bell_limit_plus([]) == 0.0
    from builder.ledger import model_entry
    assert model_entry("Skills which create Bells have +2 to Limit").id == "parse14-model-bell-limit"
