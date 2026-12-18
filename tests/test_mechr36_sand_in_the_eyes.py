"""MECHR36 row 3: Sand in the Eyes' "Blind you inflict with Hits against Enemies is also applied to You" sets PoB's
"Are you Blinded?" box at the boss's Blinded share (conditions.SELF_BLIND_LINE's note)."""
from builder.search import conditions as c

LINE = "Blind you inflict with Hits against Enemies is also applied to You"


def test_no_line_no_box():
    assert c.self_blinded(["9% increased Attack Speed"], {"_found_so_far": ({}, {"conditionEnemyBlinded": 1.0})}) == (0.0, "")


def test_box_at_the_boss_blinded_share():
    on, basis, up = c.self_blinded([LINE], {"_found_so_far": ({}, {"conditionEnemyBlinded": 0.6})})
    assert on and abs(up - 0.6) < 1e-9 and "20% less Accuracy" in basis


def test_boss_never_blinded_box_off_with_its_reason():
    value, basis = c.self_blinded([LINE], {"_found_so_far": ({}, {})})
    assert value is False and "never Blinded" in basis


def test_a_found_blind_without_uptime_reads_full():
    on, _b, up = c.self_blinded([LINE], {"_found_so_far": ({"conditionEnemyBlinded": (True, "x")}, {})})
    assert on and up == 1.0


def test_registered_after_the_debuff_boxes():
    names = [x.var for x in c.CONDITIONS]
    assert names.index(c.SELF_BLIND_VAR) > names.index("conditionEnemyBlinded")
