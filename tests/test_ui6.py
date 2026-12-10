"""UI6 (THE USER, 10 Dec: "you could pick master at arms and giant's blood ... and have 6 two-handed weapons, two per
weapon set"): the 'hands' / 'two_handed' rules COMBINE their exceptions: hands = 2 per weapon set x the sets the build
can have (1 / 2 / 3 with Master at Arms); a two-handed axe / mace / sword takes 1 hand while Giant's Blood (or The
Bringer of Rain) can be in the build. Pure: the rule table on the real data, no PoB."""

from __future__ import annotations

from builder.request import legal
from tests.test_ui5 import _rules

GIANTS_BANS = {"passives": ["Giant's Blood"], "uniques": ["Treefingers", "Flesh Crucible", "The Bringer of Rain"]}


def _two_handers(data, n, kind="Two Hand Mace"):
    names = sorted({u["name"] for u in data.uniques if u.get("type") == kind})
    return [names[i % len(names)] for i in range(n)]


def _hands(found):
    return {f for f in found if f[0] in ("hands", "two_handed")}


def test_hand_slots_counts_the_exceptions():
    assert legal.hand_slots(["Two Hand Sword"] * 6) == 12
    assert legal.hand_slots(["Two Hand Sword"] * 6, giants=True) == 6
    assert legal.hand_slots(["Bow"] * 2, giants=True) == 4  # Giant's Blood: axes, maces and swords only
    assert legal.hand_slots(["Bow", "Quiver"]) == 2  # the game's own pairing
    assert legal.hand_slots(["Staff", "Focus"]) == 3 and legal.hand_slots(["Staff", "Focus"], focus_staff=True) == 2
    assert legal.hand_slots(["Talisman", "Sceptre"], sceptre_talisman=True) == 2


def test_the_giants_blood_sources_are_found_by_meaning():
    data = _rules.__dict__.get("data") or _rules()[1]
    found = legal._source_possible("Giant's Blood", legal.GIANTS_LINES, [], {}, legal.unique_info(data))
    assert {"Giant's Blood", "Treefingers", "Flesh Crucible", "The Bringer of Rain"} <= set(found)
    assert "From Nothing" not in found  # it frees passives in the keystone's radius, it doesn't grant it
    # banned: gone, unless required
    assert legal._source_possible("Giant's Blood", legal.GIANTS_LINES, [], GIANTS_BANS, legal.unique_info(data)) == []
    assert legal._source_possible("Giant's Blood", legal.GIANTS_LINES, ["Treefingers"], GIANTS_BANS,
                                  legal.unique_info(data)) == ["Treefingers"]


def test_six_two_handers_master_at_arms_and_treefingers_is_a_warning():
    data = _rules()[1]
    six = _two_handers(data, 6)
    found, _ = _rules(require={"uniques": six + ["Treefingers"]}, class_name="Duelist", level=100)
    assert ("hands", "warning") in found and ("hands", "error") not in found
    # the class open (Master at Arms possible) and the keystone not banned: the same
    assert ("hands", "warning") in _hands(_rules(require={"uniques": six}, level=100)[0])


def test_six_two_handers_without_giants_blood_are_blocked():
    data = _rules()[1]
    six = _two_handers(data, 6)
    assert ("hands", "error") in _rules(require={"uniques": six}, forbid=GIANTS_BANS, level=100)[0]
    # bows can't go in one hand at all: 6 bows are blocked even with Giant's Blood and Master at Arms possible
    assert ("hands", "error") in _rules(require={"uniques": _two_handers(data, 6, "Bow")}, level=100)[0]
    # Master at Arms impossible (another class's ascendancy): 6 two-handed maces need 6 hands > 4
    sorc = next(c for c, ascs in data.classes.items() if "Stormweaver" in ascs)
    assert ("hands", "error") in _rules(require={"uniques": six}, class_name=sorc, level=100)[0]


def test_four_two_handers_fit_two_sets_with_giants_blood():
    data = _rules()[1]
    sorc = next(c for c, ascs in data.classes.items() if "Stormweaver" in ascs)
    four = _two_handers(data, 4)
    found = _hands(_rules(require={"uniques": four}, class_name=sorc, level=100)[0])
    assert found == {("two_handed", "warning")}  # needs Giant's Blood; no third set involved
    assert ("hands", "error") in _rules(require={"uniques": four}, class_name=sorc, forbid=GIANTS_BANS, level=100)[0]
    assert not _hands(_rules(require={"uniques": four[:2]}, class_name=sorc, level=100)[0])  # one per set: fine


def test_a_shield_beside_a_staff_has_no_exception():
    data = _rules()[1]
    staff = next(u["name"] for u in data.uniques if u.get("type") == "Staff")
    shield = next(u["name"] for u in data.uniques if u.get("type") == "Shield")
    focus = next(u["name"] for u in data.uniques if u.get("type") == "Focus")
    assert ("hands", "error") in _rules(require={"uniques": [staff, shield]}, weapon_swap="never", level=100)[0]
    found = _hands(_rules(require={"uniques": [staff, focus]}, weapon_swap="never", level=100)[0])
    assert found == {("two_handed", "warning")}  # Instruments of Power
    assert ("hands", "error") in _rules(require={"uniques": [staff, focus]}, weapon_swap="never",
                                        forbid={"passives": ["Instruments of Power"]}, level=100)[0]
