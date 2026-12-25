"""Ledger entries: loading, matching and translating lines PoB ignores."""

from __future__ import annotations

import re

from builder.ledger import ACTIVE, Entry, entries, translate


def test_every_entry_loads_with_a_valid_pattern_and_status():
    found = entries()
    assert found, "ledger/entries should hold at least one entry"
    assert len({e.id for e in found}) == len(found)
    for entry in found:
        assert entry.status in ACTIVE
        assert entry.confidence
        assert entry.pattern is not None or entry.kind == "condition" or (entry.kind == "model" and entry.raw.get("model"))


def test_translations_fill_numbers_and_arithmetic():
    entry = Entry("x", "x", "pob_gap", re.compile(r"^(\d+)% increased Thing per (\d+) Stuff$"),
                  ("{1}% increased Cast Speed", "{g1*2}% increased Damage", "+{g2/2} to Strength"), "theory", "proposed")
    assert entry.translate("10% increased Thing per 4 Stuff") == [
        "10% increased Cast Speed", "20% increased Damage", "+2 to Strength"]
    assert entry.translate("something else") is None


def test_no_effect_entries_translate_to_nothing():
    found = translate("30% increased Movement Speed")
    assert found is not None and found[1] == []


def test_rolled_ranges_stay_ranges():
    entry = Entry("x", "x", "pob_gap", re.compile(r"^(\(\d+-\d+\)|\d+)% chance to Thing$"),
                  ("{g1*2}% more Damage",), "theory", "proposed")
    assert entry.translate("(15-30)% chance to Thing") == ["(30-60)% more Damage"]
    assert entry.translate("22% chance to Thing") == ["44% more Damage"]


def test_conditional_corrections_read_as_conditions():
    from builder.ledger import readable

    # (No Mercy's flat "if:Witchbane 36% more Damage" is retired: passive_models.no_mercy_model works it out, COVB4)
    found = translate("Deal up to 40% more Damage to Enemies based on their missing Concentration")
    assert found is not None and found[0].conditional
    assert [readable(line) for line in found[1]] == ["enables NoMercy"]
    assert readable("if:Witchbane 36% more Damage") == "36% more Damage (with Witchbane)"
    assert readable("flag:Witchbane") == "enables Witchbane"
    # a share of the fight (COV11): Spike Pit's line counts its full value x the boss's share in Jagged Ground
    spike = translate("Enemies in Jagged Ground you create take 10% increased Damage")
    assert spike is not None and spike[0].conditional
    assert spike[1] == ["share:JaggedGround Nearby Enemies have 10% increased Damage taken"]
    assert readable(spike[1][0]) == "Nearby Enemies have 10% increased Damage taken (x the share of the fight with JaggedGround)"


def test_conditions_and_wrong_lines_load():
    from builder.ledger import conditions, wrong

    assert {"GloryUsesPast6s", "GloryBuff6s", "JaggedGround"} <= {c["id"] for c in conditions()} and "SpellEcho" not in {c["id"] for c in conditions()}
    fixed = wrong("Take 40% less Damage over time")
    assert fixed is not None and fixed[1] == "20% less Damage over Time taken"


def test_an_entry_matches_a_rolled_range_at_both_ends():
    """A line as the audit sees it, "(16-23)% chance ...", against a pattern with a plain-number group: matched at the
    range's two ends and translated as a range (COV5; before, 17 entries missed every ranged line)."""
    from builder.ledger import model_entry, translate

    entry, lines = translate("(16-23)% chance for Mace Slam Skills you use yourself to cause an additional Aftershock")
    assert entry.id == "aftershock-chance-mace"
    assert lines == ["Slam Skills have (16-23)% more DPS while wielding a Mace"]
    assert translate("16% chance for Mace Slam Skills you use yourself to cause an additional Aftershock")[1] == \
        ["Slam Skills have 16% more DPS while wielding a Mace"]
    assert model_entry("Projectile Attacks have a (10-18)% chance to fire two additional Projectiles while moving") is None
    assert translate("Projectile Attacks have a (10-18)% chance to fire two additional Projectiles while moving")[0].id \
        == "no-effect-run-and-gun"


def test_the_audit_counts_debuff_lines_the_uptime_models_rate():
    """Maim / Blind / Intimidate lines on your hits, crits or Blocks feed conditions.debuff_uptime; wordings it rates 0
    (a kill) or that aren't sources stay open (COV5). (COV37: a Stun on you is rated since MECHC25, Blinding Flash, so
    "Blind Enemies when they Stun you" counts now: tests/test_coverage.py's debuff test.)"""
    from builder.ledger.coverage import resolver_condition

    assert resolver_condition("(10-15)% chance to Maim on Hit").var == "conditionEnemyMaimed"
    assert resolver_condition("Intimidate Enemies on Block for 8 seconds").var == "conditionEnemyIntimidated"
    assert resolver_condition("Break Armour equal to (2-4)% of Physical Damage dealt").var == "conditionEnemyArmourBroken"
    for line in ("Blind does not affect your Light Radius", "Blind Enemies when you Kill them",
                 "Socketed Gems are supported by Level 10 Blind"):
        assert resolver_condition(line) is None, line


def test_the_runic_ward_unlucky_rune_line_counts_at_the_ward_damaged_share_once():
    """COV14 (RESEARCH6's missing Unlucky lines): the Warding Rune of Bodyguards' Bonded "Damage of Enemies Hitting you is
    Unlucky if / your Runic Ward has been damaged Recently" (two lines in PoB's rune data). COV22 (MECHC15's switch): it
    counts at the share of the fight the Ward was damaged Recently (condition RunicWardDamaged, ward_damaged_recently:
    Runic Reprieve's blocked hits), never the always-on 6.67% of unlucky-enemy-damage; the 4% / 3% sit on the first
    half or the joined line, and the second half adds nothing, so the bonus counts once either way."""
    from builder.ledger import conditions, translate

    share = ["share:RunicWardDamaged 4% less Damage taken from Hits", "share:RunicWardDamaged 3% less Damage taken from Hits"]
    for line in ("Damage of Enemies Hitting you is Unlucky if",
                 "Damage of Enemies Hitting you is Unlucky if your Runic Ward has been damaged Recently"):
        entry, lines = translate(line)
        assert entry.id == "unlucky-enemy-damage-runic-ward" and lines == share, line
    entry, lines = translate("your Runic Ward has been damaged Recently")
    assert entry.id == "unlucky-enemy-damage-runic-ward-tail" and lines == []
    assert translate("Damage of Enemies Hitting you is Unlucky")[0].id == "unlucky-enemy-damage"
    assert any(c["id"] == "RunicWardDamaged" and c.get("ward_damaged_recently") for c in conditions())


def test_cov15_item_lines_translate_to_lines_pob_parses():
    """COV15 (the coverage report's open item templates): each translation is a line PoB parses for the same game
    wording (scratch/cov15 parse probe); the affix-count implicits are recorded as read by the rare generator."""
    from builder.ledger import model_entry

    cases = {
        "Minions have 40% increased Magnitude of Damaging Ailments":
            ["Minions have 40% increased Magnitude of Damaging Ailments you inflict"],
        "Lightning Damage from Hits also Contributes to Flammability and Ignite Magnitudes": ["Your Lightning Damage can Ignite"],
        "Cold Damage from Hits also Contributes to Flammability and Ignite Magnitudes": ["Your Cold Damage can Ignite"],
        "15% increased Mana Cost Efficiency of Spells": ["Spells have 15% increased Mana Cost Efficiency"],
        # (COV48: model-read since MECH93's spell_ailment_magnitude_mods; the stand-ins doubled it on search-built items)
        "35% increased Magnitude of Elemental Ailments you inflict with Spells": [],
        "Minions' Strikes have Melee Splash": [],
    }
    for line, want in cases.items():
        assert translate(line)[1] == want, line
    for line in ("-1 Prefix Modifier allowed", "+2 Suffix Modifiers allowed"):
        assert model_entry(line).id == "items-affix-count-implicits", line
    # the "you inflict" form PoB already parses is left to PoB
    assert translate("20% increased Magnitude of Damaging Ailments you inflict") is None


def test_the_audit_leaves_debuff_lines_on_kills_and_freezes_open_as_the_uptime_model_does():
    """COV15 (the manager, 13 Nov): coverage.resolver_condition's event filter had backspace characters where its regex
    word boundaries belong (a Bash heredoc's mangling), so its "kill" and "frozen by" alternatives never matched and a
    debuff line on a kill or a Freeze, which conditions._debuff_source rates 0, would have counted as read. A word
    boundary, so "Skills" isn't a kill."""
    from pathlib import Path

    from builder.ledger.coverage import resolver_condition

    assert resolver_condition("Blind Enemies on Hit if you have Killed Recently") is None
    assert resolver_condition("Blind Enemies Frozen by you on Hit") is None
    assert resolver_condition("Blind Enemies on Hit with Skills").var == "conditionEnemyBlinded"
    assert resolver_condition("Blind Enemies on Hit").var == "conditionEnemyBlinded"
    root = Path(__file__).resolve().parents[1]
    for path in list((root / "builder" / "ledger").glob("*.py")) + list((root / "tests").glob("*.py")):
        assert chr(8) not in path.read_text(encoding="utf-8"), f"a backspace character in {path.name}"


def test_cov16_item_lines_translate():
    """COV16: the ailment-chance lines drop only the word PoB leaves over; Rune of Culmination's min / max rolls keep
    the average (counted as PoB already counts it)."""
    assert translate("(20-30)% increased chance to Poison")[1] == ["(20-30)% increased to Poison"]
    assert translate("15% increased chance to inflict Bleeding")[1] == ["15% increased to inflict Bleeding"]
    entry, lines = translate("Rolls only the minimum or maximum Damage value for Physical Damage")
    assert entry.id == "items-physical-rolls-minimum-or-maximum" and lines == []


def test_recovery_lines_the_audit_counts_are_the_lines_the_recovery_model_reads():
    """COV17: models-recovery.yaml tells the audit that MECHC12's recovery model (builder/search/recovery.py) counts these
    lines; each must be a line the model's own pattern reads (rolled, as bridge.sourceLines gives it), and the lines no
    rate reads yet (recovery.EVENT_UNREAD) must stay open (Indigon's restriction counts since MECHC14: COV21)."""
    from builder.ledger import model_entry
    from builder.ledger.coverage import ignored_line_status
    from builder.search import recovery

    read = {
        "Recover 4% of your maximum Life when an Enemy dies in your Presence": (recovery.PRESENCE_DEATH, "search"),
        "Recover 3% of Maximum Mana when you collect a Remnant": (recovery.REMNANT_PICKUP, "search"),
        "Recover 150 Life when Used": (recovery.CHARM_OWN, "match"),
        "Recover 20 Mana when Used": (recovery.CHARM_OWN, "match"),
        "Recover 5% of maximum Mana when a Charm is used": (recovery.CHARM_ANY, "search"),
        "Recover 2% of maximum Life and Mana when you use a Warcry": (recovery.WARCRY_BOTH, "search"),
        "Recover 4% of maximum Life when you use a Warcry": (recovery.WARCRY_LIFE, "search"),
        "Recover 50% of maximum Life when you Heavy Stun a Rare or Unique Enemy": (recovery.HEAVY_STUN_UNIQUE, "search"),
        "Recover 1% of maximum Life when you Ignite an Enemy": (recovery.IGNITE_PCT, "search"),
        "Recover 50 Life when you Ignite an Enemy": (recovery.IGNITE_FLAT, "search"),
        "Recover 3% of maximum Mana when you Shock an Enemy": (recovery.SHOCK_PCT, "search"),
    }
    for line, (pattern, how) in read.items():
        assert getattr(pattern, how)(line), line
        entry = model_entry(line)
        assert entry is not None and entry.raw["model"] == "recovery", line
        assert ignored_line_status(line, False)[0] == "model", line
    # the item's ranged form reaches the audit; the bridge gives the model the rolled one
    assert ignored_line_status("Recover (3-5)% of your maximum Mana when an Enemy dies in your Presence", False)[0] == "model"
    # (COV29) the Power and Endurance Charge lines are read since MECHC13 (recovery.POWER_SPENT at build.charge_flow's Power consumed,
    # assumptions.py): items-cultivated-cov29.yaml's cultivated-mana-on-power-charge-consumed names the reader
    assert recovery.POWER_SPENT.search("Recover 2% of maximum Mana when you consume a Power Charge")
    assert model_entry("Recover 2% of maximum Mana when you consume a Power Charge").raw["model"] == "recovery"
    assert model_entry("Recover 5% of maximum Life for each Endurance Charge consumed").raw["model"] == "recovery"
    for line in ("Recover all Mana when Used",):
        assert model_entry(line) is None, line
    # (COV21) Indigon's restriction counts since MECHC14: the bridge zeroes PoB's Mana leech / on-hit / recoup outputs
    # and flasks.mana_regen_only its Mana flasks (models-read-cov21.yaml)
    assert model_entry("Mana Recovery other than Regeneration cannot Recover Mana").raw["model"] == "mana_regen_only"
    # (COV27) Recoup is MECHC21's recovery model's now (it was recorded as no effect while recovery wasn't checked); the
    # Tribute-conditional form (Twice Bled) isn't read by it, so it is open, no longer "no effect"
    assert ignored_line_status("12% of Physical Damage prevented Recouped as Life", False)[:2] == \
        ("model", "model-prevented-recouped-as-life")
    assert ignored_line_status("(5-10)% of Physical Damage prevented Recouped as Life", False)[0] == "model"
    # (COV29) ... and since MECHC25 the Tribute form too (recovery.PREVENTED_LIFE_TRIBUTE): twice-bled is a model entry
    assert ignored_line_status("20% of Physical Damage prevented Recouped as Life if you have at least 100 Tribute",
                               True)[:2] == ("model", "twice-bled")


def test_share_lines_have_an_item_form_and_other_conditional_lines_dont():
    """COV17: `share:` lines go on items as "LedgerShare:" stand-ins; flag:, if: and mult: lines stay passives only, and
    the audit says so. Seed of Cataclysm's crit-bonus loss now counts (an OVERCOUNT while PoB dropped it)."""
    from builder.ledger import item_lines
    from builder.ledger.coverage import ignored_line_status

    assert item_lines(["share:X 5% more Damage", "+5 to Strength"]) == ["LedgerShare:X 5% more Damage", "+5 to Strength"]
    seed = "5% reduced Critical Spell Damage Bonus per Critical Hit you've dealt with Spells Recently"
    entry, lines = translate(seed)
    assert entry.on_items and lines == ["share:SpellCritsRecently 5% reduced Critical Spell Damage Bonus"]
    assert ignored_line_status(seed, False)[0] == "ledger"
    flagged = [e for e in entries() if e.kind == "pob_gap" and any(re.match(r"^(flag|if|mult):", r) for r in e.replace)]
    assert flagged and not any(e.on_items for e in flagged)


def test_item_lines_a_model_already_reads_are_counted_by_the_audit():
    """COV17: item lines a model reads that the audit called uncounted: the Remnant double-pickup affix (the item wording
    of DUPLICATE_PICKUP's stat), Dodge Roll distance / speed (models.dodge_roll), Runic Ward per charm used / on kill
    (models.ward_income), and Onslaught sources conditions._onslaught_source rates from the build's events. A Vaal
    skill's Onslaught (rated 0) and a conditional Dodge Roll wording stay open."""
    from builder.ledger.coverage import ignored_line_status
    from builder.search import assumptions, conditions, models

    read = {"(10-12)% chance for Remnants you pick up to count as picking up an additional Remnant": assumptions.DUPLICATE_PICKUP,
            "+(0.3-0.4) metres to Dodge Roll distance": models.DODGE_DISTANCE, "(20-30)% faster Dodge Roll": models.DODGE_SPEED,
            "Recover (32-45) Runic Ward when a Charm is used": models.WARD_ON_CHARM,
            "Recover 1% of maximum Runic Ward on Kill": models.WARD_ON_KILL,
            "Gain Onslaught for 3 seconds when Hit": conditions.ONSLAUGHT_SOURCE}
    for line, pattern in read.items():
        rolled = re.sub(r"\((-?[\d.]+)-(-?[\d.]+)\)", r"\1", line)
        assert pattern.search(rolled), line
        assert ignored_line_status(line, False)[0] == "model", line
    for line in ("You gain Onslaught for 20 seconds on using a Vaal Skill",):  # (Lioneye's +2 m: read since COV45)
        assert ignored_line_status(line, False)[0] == "none", line
    # a socketed-jewel condition the Onslaught model doesn't check stays open
    assert ignored_line_status("With a Searching Eye Jewel Socketed, Attacks have 25% chance to grant Onslaught On Kill",
                               False)[0] == "none"


def test_flask_lines_the_bridge_reads_are_counted_by_the_audit():
    """COV17: Reverie's and Crown of Thorns' lines the bridge's flask data reads (engine/bridge.lua: lifeFlaskUnusable,
    lifeFlaskConstant, lifeFlaskLess, lifeLossPerUse), and that the bridge still reads them with its own patterns."""
    from pathlib import Path

    from builder.ledger.coverage import ignored_line_status

    bridge = (Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    for line, lua in {"Cannot use Life Flasks": "cannot use life flasks",
                      "Non-Unique Life Flasks apply their Effects constantly": "life flasks apply their effects constantly",
                      "(40-60)% less Life Flask Recovery": "less life flask recovery",
                      "Lose 5 Life when you use a Skill": "life when you use a skill"}.items():
        assert lua in bridge, lua
        assert ignored_line_status(line, False)[:1] == ("model",), line


def test_cov18_item_lines_a_model_already_reads_are_counted_by_the_audit():
    """COV18: Divine Charge lines (conditions._divinity), Hateforge's Rage reset and Blood of the Warrior's Rage lines
    (conditions.rage_held) and Steal Charges (conditions._charges_held, 0 against a boss) are read by their patterns
    and counted by the audit. Redflare Conduit's "Lose all Power Charges on reaching maximum" stays open: the charges
    held don't read it (an OVERCOUNT routed to MECH-C)."""
    from builder.ledger.coverage import ignored_line_status
    from builder.search import conditions

    read = {"+10 to maximum Divine Charges": conditions.DIVINE_MAX,
            "Gain a Divine Charge on Hit": conditions.DIVINE_ON_HIT,
            "Lose all Divine Charges when you gain Divinity": conditions.DIVINE_LOSE,
            "Lose all Rage on reaching Maximum Rage": conditions.RAGE_RESET_AT_MAX,
            "No Inherent loss of Rage during effect": conditions.RAGE_NO_LOSS,
            "Gain (3-5) Rage when Hit by an Enemy during effect": conditions.RAGE_SOURCE,
            "10% chance to Steal Power, Frenzy, and Endurance Charges on Hit": conditions.STEAL_CHARGES}
    for line, pattern in read.items():
        rolled = re.sub(r"\((-?[\d.]+)-(-?[\d.]+)\)", r"\1", line)
        assert pattern.search(rolled), line
        assert ignored_line_status(line, False)[0] == "model", line
    # (COV21) read since MECHC14 (conditions.CHARGE_RESET_AT_MAX / charges_with_reset; models-read-cov21.yaml)
    assert conditions.CHARGE_RESET_AT_MAX.search("Lose all Power Charges on reaching maximum Power Charges")
    assert ignored_line_status("Lose all Power Charges on reaching maximum Power Charges", False)[0] == "model"


def test_cov20_cull_on_block_and_ironbound_are_counted_and_cadiros_arrows_stay_open():
    """COV20: Doomgate's Cull on Block (assumptions.cull_on_block) and Ironbound's Return (models.return_model) are read
    by their patterns and counted by the audit; Cadiro's Gambit, read for all six arrow kinds since MECHB22's
    cadiro_model, is a model line too (COV26, models-read-cov26.yaml; it stayed open while only its Reversing arrows were
    read)."""
    from builder.ledger.coverage import ignored_line_status
    from builder.search import conditions, models

    read = {"Enemies are Culled on Block": conditions.CULL_ON_BLOCK_LINE,
            "Arrows Return if they have Pierced a target which had Fully Broken Armour": models.IRONBOUND_RETURN}
    for line, pattern in read.items():
        assert pattern.search(line), line
        assert ignored_line_status(line, False)[0] == "model", line
    cadiro = "Each Arrow fired is a Crescendo, Splinter, Reversing, Diamond, Covetous, or Blunt Arrow"
    assert models.CADIRO_ARROWS.search(cadiro) and ignored_line_status(cadiro, False)[0] == "model"


def test_raw_mod_lines_have_an_item_form_and_apply_on_items():
    """COV25: a `mod:` line (a raw PoB modifier, for a line no PoB text carries) goes on items as "LedgerMod:<Name>
    <TYPE> <value>"; it isn't conditional, so it applies on items and bonded lines; Rune of Reach's reduced Remnant effect
    is one, and the audit counts it as the ledger's."""
    from builder.ledger import RAW_MOD, item_lines
    from builder.ledger.coverage import ignored_line_status

    assert item_lines(["mod:RemnantEffect INC -25", "+5 to Strength"]) == ["LedgerMod:RemnantEffect INC -25", "+5 to Strength"]
    assert not RAW_MOD.match("mod:RemnantEffect LESS -25") and not RAW_MOD.match("mod:RemnantEffect INC (15-25)")
    line = "Remnants you create have 25% reduced effect"
    entry, lines = translate(line)
    assert lines == ["mod:RemnantEffect INC -25"] and entry.on_items and not entry.conditional
    assert ignored_line_status(line, False)[0] == "ledger"


def test_model_entry_is_memoised_and_answers_as_the_plain_lookup_does():
    """COV26 (PERF14): model_entry is cached for the process; a cached answer is the same Entry the plain lookup finds,
    for lines with and without a model, and asking again is a cache hit returning the very same object."""
    from builder.ledger import entries, model_entry

    plain = model_entry.__wrapped__
    lines = ["Archon Buffs also grant 30% increased Critical Hit Chance", "-1 Prefix Modifier allowed",
             "Mana Recovery other than Regeneration cannot Recover Mana", "+10 to Strength", "not a line at all"]
    for line in lines:
        first = model_entry(line)
        hits = model_entry.cache_info().hits
        assert model_entry(line) is first and model_entry.cache_info().hits == hits + 1, line
        assert first is plain(line), line
    assert model_entry("+10 to Strength") is None
    assert all(e is f for e, f in zip(entries(), entries()))  # the ledger is loaded once: nothing to invalidate


def test_thorns_and_cadiro_lines_feed_their_models():
    """COV26 (MECHB23 / MECHC21's hand-backs): the Thorns lines models.thorns_model reads and Cadiro's Gambit's arrow line
    models.cadiro_model reads are model lines to the audit (and to item_read_by_models), adding nothing to PoB."""
    from builder.ledger import model_entry
    from builder.search import models

    cases = {"(15-25)% chance to deal your Thorns Damage to Enemies you Hit with Melee Attacks": "thorns",
             "Deal your Thorns damage to enemies you Critically Hit with Melee Attacks": "thorns",
             "Thorns can Retaliate against all Hits": "thorns",
             "Each Arrow fired is a Crescendo, Splinter, Reversing, Diamond, Covetous, or Blunt Arrow": "cadiro"}
    for line, model in cases.items():
        entry = model_entry(line)
        assert entry.raw["model"] == model and entry.translate(line) == [], line
    assert models.THORNS_ON_HIT.search("20% chance to deal your Thorns Damage to Enemies you Hit with Melee Attacks")
    assert models.CADIRO_ARROWS.search("Each Arrow fired is a Crescendo, Splinter, Reversing, Diamond, Covetous, or Blunt Arrow")
    assert model_entry("Deal your Thorns Damage to Enemies you Stun with Melee Attacks") is None  # (not counted yet)


def test_the_adorneds_cultivated_rare_jewel_outcome_is_offered_as_pob_joins_it():
    """COV34 (CULT9 section 2): the outcome's two lines get empty stand-ins (ledger items-cov34.yaml): PoB joins them and
    parses the sentence whole (Item.lua 1240-1251; probe POE2T2564), so the outcome is offered with its lines as they
    are, nothing added."""
    from builder.search import cultivated

    offered = [o for o in cultivated.outcomes("The Adorned") if o["mod"] == "UniqueMutatedVaalCorruptedRareJewelModEffect"]
    assert len(offered) == 1
    from builder import rules10

    # (TRAIN 171: ITEMS1 cbbc2f541, 1.0.0 line 504: the outcome rolls 3-29% under 1.0; 0.5's 0-75%)
    roll = "(3-29)%" if rules10.on() else "(0-75)%"
    assert cultivated.outcome_lines(offered[0]) == [f"{roll} increased Effect of Jewel Socket Passive Skills",
                                                    "containing Corrupted Rare Jewels"]


def test_cov41_item_lines_translate_to_lines_pob_parses():
    """COV41: lines PoB drops though it calculates their modifier, each replacement parsed whole by PoB's own
    modLib.parseMod (probes POE2T3854 / POE2T3855): the Hand Wraps' mana leech rate drawback (INC ManaLeechRate, the Life
    twin's reading), Emergent Possibility's Chaos taken as a random element (a third to each, PoB's reading of the
    Physical twin) and Idol of the Sycophant's Companion lines (PoB's "Companions ..." form)."""
    cases = {
        "Leech Mana (20-25)% slower": ["(20-25)% reduced Mana leeched per second"],
        "Leech Mana 22% slower": ["22% reduced Mana leeched per second"],
        "Leech Mana 10% faster": ["10% increased Mana leeched per second"],
        "15% of Chaos Damage from Hits taken as Damage of a random Element":
            ["5% of Chaos Damage from Hits taken as Fire Damage", "5% of Chaos Damage from Hits taken as Cold Damage",
             "5% of Chaos Damage from Hits taken as Lightning Damage"],
        "Companions in your Presence Gain 20% of Damage as Extra Damage of a random Element":
            ["Companions Gain 20% of Damage as Extra Damage of a random Element"],
        "Companions in your Presence have -20% to all Elemental Resistances":
            ["Companions have -20% to all Elemental Resistances"],
        "Companions in your Presence have -20% to Chaos Resistance": ["Companions have -20% to Chaos Resistance"],
    }
    for line, want in cases.items():
        assert translate(line)[1] == want, line


# Stats two active ledger entries may both claim (overlapping skills), each pair reviewed: two different readers of one
# stat, not one reader written twice. Add a pair here only with its reason.
TWO_READERS = {
    **{(stat, "model-missing8-holyflame-link", "model-squire2-link-fire"):
       "one Link, one Fire: where squire.link_fire gives it, missing8.holyflame_link takes only the Mana (given=True)"
       for stat in ("flame_link_added_fire_attack_damage_from_life_%", "flame_link_minimum_fire_attack_damage",
                    "flame_link_maximum_fire_attack_damage")},
    ("meta_skill_base_costs_equals_%_total_base_costs_from_all_socketed_skills", "model-mech138-animus-splinters",
     "model-missing1-animus-copy-held"):
        "one press cost, two kinds of group: MECH138 adds the copy of a group outside Full DPS, MISSING1 holds the skills of one "
        "in Full DPS or the main one to the same presses (assumptions.animus_splinters takes one branch a group)",
    # (TRAIN 170: the three lanes-met pairs with two code readers of different effects; read-only audit at f6501b7b)
    ("base_skill_detonation_time", "model-gem76-gas-grenade-cloud-fuse", "model-mech143-grenade-fuse"):
        "two readers of one fuse on different sets: MECH143 cuts Gas Grenade's Impact set (models.grenade fuse), GEM76's "
        "cloud_born its cloud's explosions and Poisons (assumptions); models routes the cloud to GEM76",
    ("reaver_enrage_base_life_%_degen_per_minute", "model-mechb113-reaver-enrage-degen", "model-ramp15-reaver-enrage"):
        "one feeds the other (the manager's reconcile, 5 Dec 20:07): MECHB113 charges the Enrage deaths, RAMP15 then gives "
        "only the Rage over the alive time (reaver_mechb)",
    ("reaver_enrage_decay_rate_increase_+%_final", "model-mechb113-reaver-enrage-degen", "model-ramp15-reaver-enrage"):
        "as reaver_enrage_base_life_%_degen_per_minute",
    ("is_ice_crystal_explosion", "model-stats-ice-crystal-type", "model-gem74-ice-crystal-explosions"):
        "two readers: the bridge's Ice Crystal type for the early-hazard lines (gems-models-read-gem1) and GEM74's "
        "explosions on the boss a use (models.crystal_explosion_model)",
    ("is_area_damage", "gem-active-pob-area-flag", "model-stats-is-area-damage"):
        "PoB's own Area flag from baseFlags for the listed skills; the bridge's model for sets PoB lacks it on",
    ("bear_slam_spend_X_rage_for_stronger_slam", "model-gem17-furious-slam-rage", "model-gem1-jagged-ground"):
        "two models: the Enraged slam's Rage gate (GEM17) and the Jagged Ground it leaves (GEM1)",
    ("active_skill_requires_X_endurance_charges", "model-stats-charge-requirements", "model-missing6-warrior-totems"):
        "two readers: usage.py lets the gem in only with a source of the Charge, and missing6.warrior_totems turns the Charges "
        "a second into the Ancestral Warrior Totems kept up",
    ("lightning_damage_roll_always_min_or_max", "model-gem51-esh-prowess-lucky", "model-read-cov60-train151-readers"):
        "two readers: the bridge's Shock chance over the two rolls (MECH110 / MECH111, bridge.lua 726-756) and GEM51's "
        "hit-damage mean under Lucky Lightning (models.esh_lucky_model)",
    ("refresh_ignite_duration_on_critical_strike_chance_%", "model-mech116-eternal-flame-iii",
     "model-mech136-eternal-flame-refresh"):
        "two readers (MECH141, after TRAIN 168): the Ignite's size and DPS uptime (MECH116, models.eternal_flame_refresh) "
        "and the boss's Ignited share for 'against Ignited' lines (MECH136, conditions.refreshed_absent_factor)",
    # (MECHB114, the TRAIN 168 rebase: COV66's model-read entries on main and MECHB108's models on mechb110-c)
    # (MECHB117: MECHB116's one-rule stay cuts on mechb110-c read the same stats as the skill's older model, as a factor
    # on top: the boss walking out of the area; neither entry wins over the other)
    ("base_number_of_runic_aftershocks_allowed", "model-mechb116-kalguur-rune-stay", "model-mechb53-kalguur-rune"):
        "two readers: MECHB53's rune Aftershocks count and MECHB116's boss-still-on-the-rune share on them",
    ("bell_shockwave_cooldown_ms", "model-read-cov55-tempest-bell-constants", "model-mechb116-tempest-bell-stay"):
        "two readers: COV55's Bell shockwave rate and MECHB116's boss-by-the-Bell stay over a shockwave's time",
    ("rain_hit_delay_ms", "model-mechb116-hailstorm-rain-stay", "model-mechb51-hailstorm-rounds"):
        "two readers: MECHB51's rain bolts a use and MECHB116's boss-in-the-rain stay over their delays",
    ("solar_orb_base_maximum_number_of_orbs", "model-mechb116-placed-skills", "model-ramp13-named-limits"):
        "two readers: RAMP13's Orb Limit and MECHB116's main Solar Orb stay over its window",
    ("support_hardy_totems_trigger_splinter_explosion_on_death_chance_%", "model-mechb116-tawhoa-blast-stay",
     "model-mechb40-tawhoa-vengeance"):
        "two readers: MECHB40's blast on a totem's death and MECHB116's boss-still-in-reach share of those deaths",
    ("unleash_static_field_number_of_pluses", "model-read-cov60-train151-readers", "model-mechb116-crash-lightning-stay"):
        "two readers: the pulses counted (COV60's record) and MECHB116's boss-in-the-area stay over the 3 s",
    ("unleash_static_field_time_till_final_strike_ms", "model-read-cov68-crash-lightning-final",
     "model-mechb116-crash-lightning-stay"):
        "two readers: the Final Strike's delay (COV68's record) and MECHB116's boss-still-there share at it",
    ("volcano_fires_projectiles_every_x_ms", "model-read-cov57-volcano-sprays", "model-mechb116-volcano-sprays-stay"):
        "two readers: COV57's sprays a second and MECHB116's sprays-that-land-on-the-boss share",
    ("skill_hollow_shell_spent_ward_%_to_grant_as_guard", "model-mech137-hollow-shell-guard", "model-mechb111-minion-guard"):
        "two readers (met at MECHB117's TRAIN 169 rebase): MECH137's no-player-Guard row and MECHB111's minions' Guard "
        "from Hollow Shell (minion_guard_stats)",
    ("plague_burst_triggered_by_bursting_plague_death", "model-read-cov66-plague-burst", "model-mechb108-plague-burst"):
        "two readers: the lone-boss zero (no other enemy dies near it, COV66's record) and MECHB108's Plague Burst model "
        "(PLAGUE_BURST_ENTRY, the preset's adds)",
    ("triggered_by_deadly_current_support", "model-read-cov66-coursing-current", "model-mechb108-coursing-current"):
        "two readers: COURSING_CURRENT's no-second-Drenched-enemy zero (COV66's record) and MECHB108's R60-8 origin row "
        "(COURSING_ORIGIN_ENTRY)",
    ("support_%_chance_to_trigger_deadly_current_on_shock", "model-read-cov66-coursing-current",
     "model-mechb108-coursing-current"):
        "the same pair as triggered_by_deadly_current_support",
    ("stun_threshold_+%_while_channelling", "model-covu5-resonating-shield-alt-quality-stun", "model-mechb53-channelling-lines"):
        "one model, two sources: MECHB53's channelling model reads the item / passive lines, COVU5 (c51d6bee) feeds it "
        "Resonating Shield's own alternate-quality stat from levelStats (pob_on False): neither reads the other's source",
}


def test_no_stat_has_two_ledger_entries_for_the_same_skills():
    """COV46 (the manager 01:30, 20 Nov): GEM24's model-gem24-link-multiple-charges-per-action repeated MECHC43's entry for
    skill_can_add_multiple_charges_per_action, which then won by file order and failed train 97 at the merge. Any stat
    claimed by two active entries whose skills overlap (an entry without `skill` covers every skill) fails here, in the
    lane, unless TWO_READERS lists the pair with its reason."""
    from collections import defaultdict

    from builder.ledger import entries

    by_stat = defaultdict(list)
    for entry in entries():
        for stat in entry.raw.get("stats") or []:
            by_stat[stat].append(entry)
    found = []
    for stat, claimed in by_stat.items():
        for i, a in enumerate(claimed):
            for b in claimed[i + 1:]:
                skills_a, skills_b = set(a.raw.get("skill") or []), set(b.raw.get("skill") or [])
                if (not skills_a or not skills_b or skills_a & skills_b) and (stat, a.id, b.id) not in TWO_READERS \
                        and (stat, b.id, a.id) not in TWO_READERS:
                    found.append((stat, a.id, b.id))
    assert not found, f"a stat with two ledger entries for the same skills (merge them, or list the pair): {found}"
