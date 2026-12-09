"""1.0's "Enemy" -> "Target" wording (1.0.0 line 587; R10 REL1's one sweep): the swept regexes and plain-text checks take
the 0.5 ("Enemy") and the 1.0 ("Target") wording alike."""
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
