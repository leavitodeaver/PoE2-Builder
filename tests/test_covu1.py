"""COVU1 (the affix / unique coverage lane, 5 Dec 2026): pure tests for its models and ledger entries (no PoB)."""
import pytest

from builder.ledger import model_entry
from builder.search import models


def test_guided_tempest_and_freezing_shrines_are_added_sources():
    """The Tempest bolts (GSShrineLightningPlayer: effectiveness 10, ~1 on the boss a second, R92-1) and the Freezing shards
    (MPSShrineColdPlayer: 0.6, ~2 shards a second on the boss, the manager's ruling on R92-1) as fixed added sources at the boss's resistance."""
    tempest = ["Grants effect of Guided Tempest Shrine"]
    mods, notes = models.guided_tempest_freezing_model(tempest, 90, {"Lightning": 30.0}, (1.0, "x"))
    hit = models.shrine_hit(models.TEMPEST_EFFECTIVENESS, 90)
    # half a meteor's effectiveness (10 vs 20) at the same level
    assert hit == pytest.approx(models.meteor_hit(90) / 2)
    rate = 1.0  # (COVU3: RESEARCH92 R92-1's direct count on the boss, 1 bolt a second; was COVU1's 4 m / 1 m disc)
    assert models.added_total(mods) == pytest.approx(hit * 0.7 * rate, abs=0.01)
    assert len(notes) == 1 and notes[0]["confidence"] == "LOW" and "R92-1" in notes[0]["basis"]
    assert "0.5 a second" in notes[0]["basis"] and "2 a second" in notes[0]["basis"]
    # the boss's hit radius no longer moves the headline (the disc model is a cross-check only)
    assert models.added_total(models.guided_tempest_freezing_model(tempest, 90, {"Lightning": 30.0}, (5.0, "x"))[0])         == pytest.approx(models.added_total(mods))
    # the cross-check: a wider zone hits less; a huge boss is capped at every bolt
    assert models.tempest_hits_per_second(1.0, 6.0) < models.tempest_hits_per_second(1.0, 3.0)
    assert models.tempest_hits_per_second(10.0) == pytest.approx(models.TEMPEST_BOLTS)

    freezing = ["Grants effect of Guided Freezing Shrine"]
    mods, notes = models.guided_tempest_freezing_model(freezing, 90, None)
    shard = models.shrine_hit(models.FREEZING_EFFECTIVENESS, 90)
    # (COVU3: the manager's ruling on R92-1 (b): 2 shards a second on the boss, rows 1 / 3 / 0.45; was 1 per 2.5 s)
    assert models.added_total(mods) == pytest.approx(shard * 2.0, abs=0.01)
    assert "not read: 0 taken" in notes[0]["basis"] and "Freeze buildup (+350%" in notes[0]["basis"]
    assert all(f"{b:g} a second" in notes[0]["basis"] for b in (1, 3, 0.45)) and "R92-1" in notes[0]["basis"]

    # the Meteoric one stays guided_meteor_model's; no shrine line, nothing
    assert models.guided_tempest_freezing_model(["Grants effect of Guided Meteoric Shrine"], 90, None) == ([], [])
    assert models.guided_tempest_freezing_model(["+20 to Intelligence"], 90, None) == ([], [])


def test_guided_shrine_lines_have_the_covu1_model_entry():
    for line in ("Grants effect of Guided Freezing Shrine", "Grants effect of Guided Tempest Shrine"):
        assert model_entry(line).id == "model-covu1-guided-tempest-freezing-shrines"
    assert model_entry("Grants effect of Guided Meteoric Shrine").id != "model-covu1-guided-tempest-freezing-shrines"


def test_batch2_entries_match_their_lines():
    from builder.ledger import translate
    cases = {
        "Grants (51-56)% of Life Recovery to Minions": "model-read-covu1-flask-life-recovery-to-minions",
        "Thorns Damage is Lucky against targets with Fully Broken Armour": "model-read-covu1-lucky-thorns-fully-broken",
        "Allies in your Presence Regenerate (2-3)% of their Maximum Life per second": "model-read-covu1-sacred-flame-ally-regen",
        "Every 3 seconds, Consume a nearby Corpse to Recover 20% of maximum Life": "model-read-covu1-devouring-diadem-corpse",
    }
    for line, entry in cases.items():
        assert model_entry(line).id == entry, line
    assert models.FLASK_TO_MINIONS.match("Grants 54% of Life Recovery to Minions")  # (a rolled flask)
    assert models.LUCKY_THORNS.match("Thorns Damage is Lucky against targets with Fully Broken Armour")
    # the split Deflect line: play rows (left out of model_entry, so no item re-score)
    from builder.ledger import play_row_entry
    assert model_entry("Deflected no Hits Recently") is None
    assert play_row_entry("Deflected no Hits Recently").id == "model-read-covu1-deflect-rested-second-half"
    assert play_row_entry("Prevent +5% of Damage from Deflected Hits if you've").id == "model-read-covu1-deflect-rested-first-half"
    # Cat O' Nine Tails: PoB's own form at the mean; His Dark Horizon: no effect (no league carrier)
    assert translate("Gain Physical Thorns damage equal to 8% - 12% of maximum Life")[1] == [
        "Gain Physical Thorns damage equal to 10% of maximum Life"]
    entry, lines = translate("Grants Skill: Level (1-20) His Dark Horizon")
    assert entry.id == "unreachable-covu1-his-dark-horizon" and not lines


def test_timeless_conquest_lines():
    from builder.ledger import translate
    for line in ("Passives in radius are Conquered by the Abyssals", "Passives in radius are Conquered by the Kalguur"):
        entry, lines = translate(line)
        assert entry.id == "no-effect-covu1-timeless-conquered-line" and not lines
    for line in ("Passives in radius are Conquered by the Vaal", "Passives in radius are Conquered by the Eternal Empire",
                 "Bathed in the blood of (100-8000) sacrificed in the name of Xibaqua",
                 "Denoted service of (500-8000) dekhara in the akhara of Balbala"):
        assert translate(line)[0].id == "unreachable-covu1-poe1-timeless-jewels", line
    # the live seed lines stay PoB's (they carry the conquest)
    assert translate("Glorifying the defilement of (79-30977) souls in tribute to Amanamu") is None


def test_unholy_might_magnitude_adds_its_share_of_the_chaos_gain():
    lich = ["42% increased Magnitude of Unholy Might buffs you grant", "You have Unholy Might"]
    mods, notes = models.unholy_might_magnitude_model(lich)
    assert mods == [models.line("Gain 1% of Damage as Extra Chaos Damage", 30 * 0.42)]
    assert "+12.6% as Chaos" == notes[0]["value"]
    mods, notes = models.unholy_might_magnitude_model(lich[:1])
    assert mods == [] and notes[0]["value"] == 0
    assert models.unholy_might_magnitude_model(["You have Unholy Might"]) == ([], [])
    assert model_entry("(28-56)% increased Magnitude of Unholy Might buffs you grant").id == "model-covu1-unholy-might-magnitude"


def test_batch5_unreachable_and_crafting_lines():
    from builder.ledger import translate
    for line, entry in {
        "Can roll Marksman modifiers": "no-effect-covu1-influence-rune-can-roll",
        "Can roll Soul modifiers": "no-effect-covu1-influence-rune-can-roll",
        "On Corruption, Item gains two Enchantments": "no-effect-covu1-essence-corrupt-two-enchantments",
    }.items():
        found, lines = translate(line)
        assert found.id == entry and not lines, line
    assert translate("Can roll Ring Modifiers")[0].id != "no-effect-covu1-influence-rune-can-roll"
    # (2ee60769's "no carrier" was WRONG: Way of the Stonefist turns a glove's Marksman "increased Projectile Damage"
    # into HandWrapsMarksmanInfluenceProjectileDamage's "Melee Attacks fire N additional Projectiles": stonefist.py)
    # (COVU3, the manager's ruling 5 Dec: closed as a play row with RESEARCH92 R92-5's evidence)
    assert translate("Melee Attacks fire an additional Projectile")[0].id == "model-read-covu3-melee-extra-projectiles"


def test_corona_leech_heals_each_minion_by_your_leech_rate():
    line = "Leeching Life from your Hits causes Allies in your Presence to also Leech the same amount of Life"
    assert models.ally_leech_heal([line], 412.5)[0] == pytest.approx(412.5)
    assert models.ally_leech_heal([line], 0)[0] == 0 and "leeches none" in models.ally_leech_heal([line], 0)[1]
    assert models.ally_leech_heal(["+10 to Strength"], 400) == (0.0, "")
    assert model_entry(line).id == "model-covu1-ally-leech-corona"
    assert model_entry("Can have 3 additional Instilled Modifiers").id == "model-read-covu1-strugglescream-instilled"


def test_infinite_parry_range_entry_and_pattern():
    assert models.INFINITE_PARRY.match("Infinite Parry Range")
    assert model_entry("Infinite Parry Range").id == "model-covu1-infinite-parry-range"


def test_infinite_parry_range_counts_counterstancing_projectile_parries_at_range():
    from builder.search import models as m
    melee_line = "Successfully Parrying a Projectile Hit grants 40% increased Damage to your next Melee Attack"
    mace = m.Skill("Mace Strike", attack=True, melee=True)
    parry = m.Skill("Parry", attack=True)
    base = {"enemySkillTime": 0.7, "Speed": 2.0, "HitChance": 100, "_main_types": {"Attack", "Melee"},
            "_boss": "Xesht, We That Are One", "_distance": 5.0}
    far = m.parry_model([parry, mace], {**base, "_texts": [melee_line]}, mace)
    assert not any(x.get("line") == "1% increased Damage" for x in far[0])
    infinite = m.parry_model([parry, mace], {**base, "_texts": [melee_line, "Infinite Parry Range"]}, mace)
    inc = next(x for x in infinite[0] if x.get("line") == "1% increased Damage")
    assert inc["scale"] == pytest.approx(40 * min(1.0, (1 / m.PARRY_EVERY) * 0.50 / 2.0))


def test_legacy_resistance_penalty_lines_are_unreachable():
    from builder.ledger import translate
    for e in ("Fire", "Cold", "Lightning"):
        found, lines = translate(f"{e} Resistance is unaffected by Area Penalties")
        assert found.id == "unreachable-covu1-resistance-unaffected-by-area-penalties" and not lines


def test_legacy_versions_count_like_legacy_variants(tmp_path):
    """coverage.legacy_variant_templates reads PoB's "Version: Pre 0.x" / {version:N} tags (Olroth's Resolve) as it
    reads "Variant: Pre 0.x" ones; a line with a Current version or no tag stays."""
    import json

    from builder.ledger.coverage import legacy_variant_templates
    raw = "\n".join(["Olroth's Resolve", "Ultimate Life Flask", "Version: Pre 0.4.0", "Version: Pre 0.5.0",
                     "Version: Current", "{version:1,2}Instant Recovery", "(100-150)% increased Charges per use",
                     "{version:3}Gain Guard equal to Current Runic Ward for 10 seconds when Effect ends",
                     "{version:2}Excess Life Recovery added as Guard for 20 seconds"])
    (tmp_path / "uniques.json").write_text(json.dumps({"uniques": [{"name": "Olroth's Resolve", "raw": raw}]}),
                                           encoding="utf-8")
    got = legacy_variant_templates(tmp_path)
    assert ("Olroth's Resolve", "Instant Recovery") in got
    assert got[("Olroth's Resolve", "Excess Life Recovery added as Guard for # seconds")] == ["Pre 0.5.0"]
    assert not any(k[1].startswith(("Gain Guard", "#% increased Charges")) for k in got)


def test_removed_unique_lines_are_unreachable():
    from builder.ledger import translate
    for line in ("Deal your Thorns Damage to Enemies you Stun with Melee Attacks", "Recover all Mana when Used"):
        found, lines = translate(line)
        assert found.id == "unreachable-covu1-removed-unique-lines" and not lines
