"""1.0's "Enemy" -> "Target" wording (1.0.0 line 587; R10 REL1's one sweep): the swept regexes and plain-text checks take
the 0.5 ("Enemy") and the 1.0 ("Target") wording alike."""
from pathlib import Path

from builder import wording10
from builder.search import bosses, conditions, models, passive_models, recovery


def test_target_wording_and_helpers():
    assert wording10.target_wording("Recover 3% of maximum Life when you Ignite an Enemy") == \
        "Recover 3% of maximum Life when you Ignite a Target"
    assert wording10.target_wording("Enemies in your Presence count as having double Power") == \
        "Targets in your Presence count as having double Power"
    assert wording10.target_wording("pinned enemies cannot perform actions") == "pinned targets cannot perform actions"
    assert wording10.target_wording("enemyModList stays") == "enemyModList stays"  # identifiers untouched
    assert wording10.wordings("no such word") == ("no such word",)
    assert wording10.contains("near targets you mark are blinded", "near enemies you mark")
    assert wording10.contains("near enemies you mark are blinded", "near enemies you mark")
    assert wording10.with_target_keys({"Hits Enemies": 1}) == {"Hits Enemies": 1, "Hits Targets": 1}


def test_swept_regexes_match_both_wordings():
    pairs = [
        (recovery.IGNITE_PCT, "Recover 3% of maximum Life when you Ignite an Enemy"),
        (models.THORNS_ON_HIT, "25% chance to deal your Thorns Damage to Enemies you Hit with Melee Attacks"),
        (conditions.REVEAL_WEAKNESS, "Reveal Weaknesses against Rare and Unique enemies"),
        (bosses.STUN_DURATION_LINE, "20% increased Stun Duration on Enemies"),
        (conditions.ENEMY_FULL_LIFE_TEXT, "Blind full life Enemies on Hit"),
        (passive_models.CATEGORY_LINE, "10% increased Damage against Undead Enemies"),
    ]
    for pattern, old in pairs:
        new = wording10.target_wording(old)
        assert new != old
        assert pattern.search(old), (pattern.pattern, old)
        assert pattern.search(new), (pattern.pattern, new)
    m = passive_models.CATEGORY_LINE.search("10% increased Damage against Undead Targets")
    assert passive_models.CATEGORY_NAME[m.group(3).lower()] == "Undead"
    # the captured numbers keep their group (the alternations are non-capturing)
    assert recovery.IGNITE_PCT.search("Recover 3% of maximum Life when you Ignite a Target").group(1) == "3"


def test_plain_text_checks_take_both_wordings():
    assert bosses.pin_stops_actions({"_texts": ["Pinned Enemies cannot perform actions"]})
    assert bosses.pin_stops_actions({"_texts": ["Pinned Targets cannot perform actions"]})
    key = next(k for k, v in conditions.ENDURANCE_SUPPORT_TEXT.items() if v == "stun")
    assert conditions.ENDURANCE_SUPPORT_TEXT[wording10.target_wording(key)] == "stun"


def test_a65_31_bell_eaters_and_aggravated_on_take_both_wordings():
    """AUDIT65 A65-31: Devour / Killing Palm's bell descriptions were a plain `in` check (an UNDERCOUNT once 1.0 says
    'target'); models.AGGRAVATED_ON is keyed by a captured line part."""
    words = conditions.BELL_EATER_TEXT["Devour"]
    full = "Devour a corpse or Cullable Target in front of you".lower()
    assert wording10.contains(full, words) and words not in full
    assert "wording10.contains(full, words)" in Path(conditions.__file__).read_text(encoding="utf-8")
    m = models.SOME_BLEEDS_AGGRAVATED.match("Bleeding you inflict on Pinned Targets is Aggravated")
    assert models.AGGRAVATED_ON[m.group(1).lower()] == "Pinned"
    assert models.AGGRAVATED_ON["shocked enemies"] == "Shocked" and models.AGGRAVATED_ON["shocked targets"] == "Shocked"


def test_regexes_added_since_the_sweep_take_both_wordings():
    """(A66-38, after TRAIN171) the re-sweep of game-text regexes added since 568d97f29: a sample, both wordings."""
    from builder.search import flasks

    for word in ("Enemies", "Targets"):
        assert conditions.DAZING_BLOCKS.match(f"20% chance to Daze {word} whose Hits you Block with a raised Shield")
        assert models.POISON_VS_SLOWED.match(f"25% increased Duration of Poisons you inflict against Slowed {word}")
        assert models.HERALD_POISON_VS_SLOWED.match(f"25% increased Duration of Poisons you inflict against Slowed {word}")
        assert models.FULL_LIFE_EVADE_LINE.match(f"{word} which are on Full Life cannot Evade your Hits")
        assert models.POISON_KILL_LIFE.match(f"Recover 1% of maximum Life per Poison affecting {word} you Kill")
    for who in ("an enemy", "a target"):
        assert flasks.LOCAL_KILL_CHARGE.search(f"20% chance to gain a charge when you kill {who}")
