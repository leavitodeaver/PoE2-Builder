"""MECHR36 row 2: "if you've summoned a Totem Recently" from the build's own totem placements, and a totem main's
placements no longer read as its own skill's Speed (conditions.TOTEM_PLACED's note)."""
from builder.search import conditions as c

SPEED_LINE = "8% increased Attack and Cast Speed if you've summoned a Totem Recently"
SHOCKWAVE = {"index": 1, "name": "Shockwave Slam", "speed": 0.432, "totemLife": 2490, "totemDuration": 0}
WARRIOR = {"index": 2, "name": "Ancestral Warrior Totem", "speed": 0.962, "totemLife": 2988, "totemDuration": 10.032}
GEMS = {"Shockwave Totem": {"skillTypes": ["SummonsTotem"]}, "Ancestral Warrior Totem": {"skillTypes": ["SummonsTotem"]},
        "Boneshatter": {"skillTypes": ["Attack"]}}


def _groups(*names):
    return [{"index": i + 1, "enabled": True, "gems": [{"name": n}]} for i, n in enumerate(names)]


def test_placement_rate_kept_up_by_totem_duration():
    each, why, low = c.totem_placement_rate(WARRIOR)
    assert abs(each - 1 / 10.032) < 1e-9 and "Totem Duration" in why and not low


def test_placement_rate_no_duration_is_zero_labelled():
    each, why, low = c.totem_placement_rate(SHOCKWAVE)
    assert each == 0 and low and "no source" in why


def test_totem_main_not_read_at_its_own_speed():
    ev = c.event_rates(_groups("Shockwave Totem"), GEMS, "Shockwave Totem", {"SummonsTotem"}, 0.432,
                       lambda idx: [dict(SHOCKWAVE)], [SPEED_LINE])
    assert ev["SummonsTotem"][0] == 0  # (before: 0.432, the slam rate)


def test_side_totem_feeds_the_box():
    rows = [dict(WARRIOR, index=2)]
    ev = c.event_rates(_groups("Boneshatter", "Ancestral Warrior Totem"), GEMS, "Boneshatter", {"Attack"}, 1.0,
                       lambda idx: rows, [SPEED_LINE])
    rate = ev["SummonsTotem"][0]
    assert abs(rate - 1 / 10.032) < 1e-9
    on, basis, up = c.totem_placed_recently([], {"_events": ev})
    assert on and abs(up - 4 / 10.032) < 1e-6 and "MECHR36" in basis


def test_chosen_rate_wins_and_box_caps_at_one():
    rows = [dict(WARRIOR, index=2)]
    ev = c.event_rates(_groups("Boneshatter", "Ancestral Warrior Totem"), GEMS, "Boneshatter", {"Attack"}, 1.0,
                       lambda idx: rows, [SPEED_LINE], {"Ancestral Warrior Totem": 0.5})
    assert ev["SummonsTotem"][0] > 0.1
    on, _b, up = c.totem_placed_recently([], {"_events": ev})
    assert on and up <= 1.0


def test_no_totem_no_box():
    assert c.totem_placed_recently([], {"_events": {}}) == (0.0, "")
    assert any(x.var == c.TOTEM_PLACED for x in c.CONDITIONS)


# (turn 2) a totem MAIN: PoB forces the condition all fight; the counter-mod takes back the share with no placement
def test_totem_main_counter_no_placements_takes_it_all_back():
    mods, notes = c.totem_main_recently_counter([SPEED_LINE], {"TotemLife": 2490, "_events": {"SummonsTotem": (0.0, "x")}})
    assert len(mods) == 1 and mods[0]["name"] == "Speed" and mods[0]["value"] == -8
    assert "of +8%" in notes[0]["value"]


def test_totem_main_counter_at_its_placement_share():
    mods, _n = c.totem_main_recently_counter([SPEED_LINE], {"TotemLife": 2988, "_events": {"SummonsTotem": (0.1, "x")}})
    assert abs(mods[0]["value"] - (-8 * 0.6)) < 0.01


def test_totem_main_counter_kept_up_every_4s_nothing():
    assert c.totem_main_recently_counter([SPEED_LINE], {"TotemLife": 1, "_events": {"SummonsTotem": (0.25, "x")}}) == ([], [])


def test_not_a_totem_main_no_counter():
    assert c.totem_main_recently_counter([SPEED_LINE], {"TotemLife": 0, "_events": {}}) == ([], [])
