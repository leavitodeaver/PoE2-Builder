"""MECHC79 (RESEARCH73's R73-3; conditions.RAGE_FILL_ON_HIT's note): Sudden Infuriation and Ngamahu's Chosen TOP UP Rage
to the maximum (the maximum less the Rage held), not a whole maximum each time; the node's and the Vaal mod's chances
are one stat and add."""
from builder.search import conditions as c

INF = "16% chance that if you would gain Rage on Hit, you instead gain up to your maximum Rage"
NODE = "4% chance that if you would gain Rage on Hit, you instead gain up to your maximum Rage"
NGAMAHU = "Grants up to your maximum Rage on use"


def stats(**extra):
    return {"Speed": 1.5, "HitChance": 100, "MaximumRage": 30, "CritChance": 50,
            "_main_types": {"Attack", "Melee"}, **extra}


def test_a_fill_tops_up_from_the_rage_held():
    st = stats(**{c.RAGE_FILL_ON_HIT_KEY: 0.16, c.RAGE_FILL_HELD_KEY: 20.0})
    gain, events, how = c._rage_gain("Gain 1 Rage on Hit", st, True)
    assert abs(gain / events - (1 + 0.16 * (30 - 20 - 1))) < 1e-9
    assert "top up" in how and st[c.RAGE_FILL_USED_KEY]
    full = stats(**{c.RAGE_FILL_ON_HIT_KEY: 0.16, c.RAGE_FILL_HELD_KEY: 30.0})
    gain, events, _ = c._rage_gain("Gain 1 Rage on Hit", full, True)
    assert abs(gain / events - 1.0) < 1e-9  # at the maximum a fill adds nothing over the plain gain


def test_ngamahus_chosen_tops_up_too():
    st = stats(_item_uses={NGAMAHU: (0.2, "x")}, **{c.RAGE_FILL_HELD_KEY: 12.0})
    gain, events, how = c._rage_gain(NGAMAHU, st, True)
    assert abs(gain - 0.2 * 18) < 1e-9 and events == 0.2 and "top-up" in how


def test_the_node_and_the_vaal_mod_add():
    st = stats()
    c._rage_held([NODE, INF, "Gain 1 Rage on Hit"], st)
    assert abs(st[c.RAGE_FILL_ON_HIT_KEY] - 0.20) < 1e-9


def test_held_is_solved_below_the_whole_maximum_reading():
    """A spender at 3 Rage/s against 1.5 plain gains a second: the whole-maximum reading had 8.46 Rage/s coming in; the
    top-up is solved where the held count stops paying for the fills."""
    st = stats(_rage_spend={"X": 3.0})
    held, how = c._rage_held(["Gain 1 Rage on Hit", INF], st)[:2]
    assert 0 < st[c.RAGE_FILL_HELD_KEY] < 30
    gain = 1.5 * (1 + 0.16 * max(0.0, 30 - st[c.RAGE_FILL_HELD_KEY] - 1))
    assert gain < 1.5 * (0.84 + 0.16 * 30)
    assert held in (0.0, 30.0)


def test_without_a_fill_line_nothing_changes():
    a, b = stats(_rage_spend={"X": 1.0}), stats(_rage_spend={"X": 1.0})
    assert c._rage_held(["Gain 1 Rage on Hit"], a)[:2] == c._rage_held_once(["Gain 1 Rage on Hit"], b)[:2]
