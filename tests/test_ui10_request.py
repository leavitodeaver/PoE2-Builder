"""(UI10, 21 Dec 2026) FRESH_AUDIT A7 (requests that can't work), A10 (a missed floor's figure), A14 (impossible pasted items)
and B6 / B8 (texts out of date since launch). Pure: no PoB, no server."""

import json
from types import SimpleNamespace

import pytest

from builder.data import GameData
from builder.request import constraints, legal
from builder.request.constraints import compile_request, fmt_against, fmt_gap
from builder.request.owned import read_item
from builder.request.schema import BuildRequest


@pytest.fixture(scope="module")
def data():
    return GameData()


def found(data, **request) -> dict[str, list[str]]:
    """{rule: ["level: message", ...]} for UI10's rules."""
    out: dict[str, list[str]] = {}
    for issue in compile_request(BuildRequest(**request), data).issues:
        rule = issue.field.removeprefix("rules.")
        if rule in ("required_banned", "weapon_conflict", "skill_weapon", "ledger_ids"):
            out.setdefault(rule, []).append(f"{issue.level}: {issue.message}")
    return out


# A7 --------------------------------------------------------------------------------------------------------------------

def test_the_audits_impossible_requests_are_said(data):
    assert found(data) == {}
    spark = found(data, require={"skills": ["Spark"]}, forbid={"skills": ["spark"]})
    assert spark["required_banned"][0].startswith("error: Spark is both required and banned")
    minions = found(data, require={"mechanics": ["minion"]}, forbid={"mechanics": ["Minion"]})
    assert minions["required_banned"][0].startswith("error: ")
    bow = found(data, weapon_type="Bow", forbid={"item_classes": ["Bow"]})
    assert bow["weapon_conflict"][0].startswith("error: The weapon type asked for is Bow")
    ice = found(data, weapon_type="Bow", weapon_unique="The Whispering Ice")
    assert "is a Staff" in ice["weapon_conflict"][0] and "skill_weapon" not in ice
    slam = found(data, weapon_type="Bow", require={"skills": ["Boneshatter"]})
    assert slam["skill_weapon"] == ["warning: Boneshatter can't be used with a Bow: it would need a weapon of its own in weapon set 2."]
    assert "sit in the build unused" in found(data, weapon_type="Bow", weapon_swap="never", require={"skills": ["Boneshatter"]})["skill_weapon"][0]


def test_requests_that_do_work_stay_quiet(data):
    assert found(data, weapon_type="Bow", require={"skills": ["Lightning Arrow", "Herald of Ice", "Spark"]}) == {}
    assert found(data, weapon_type="Staff", require={"skills": ["Spark"]}) == {}
    assert found(data, weapon_unique="The Whispering Ice", weapon_type="Staff") == {}
    assert found(data, require={"mechanics": ["Fire"]}, forbid={"mechanics": ["Cold"]}) == {}
    assert found(data, offhand="shield", forbid={"item_classes": ["Focus"]}) == {}


def test_a_banned_mechanic_against_what_has_it(data):
    sniper = found(data, require={"skills": ["Skeletal Sniper"]}, forbid={"mechanics": ["Minion"]})
    assert sniper["required_banned"][0].startswith("error: Skeletal Sniper is required")
    minion_support = next(g["name"] for g in data.gems if g["name"] in data.supports and "minion" in {t.lower() for t in g["tags"]})
    support = found(data, require={"supports": [minion_support]}, forbid={"mechanics": ["Minion"]})
    assert support["required_banned"][0].startswith(f"warning: {minion_support}"), "the ban's own check leaves supports out"
    off = found(data, offhand="shield", forbid={"item_classes": ["Shield"]})
    assert off["weapon_conflict"][0].startswith("error: The off hand asked for")


def test_an_unknown_ledger_id_is_said(data):
    from builder.ledger import entries

    known = entries()[0].id
    got = found(data, forbid_ledger_entries=[known, known + "x"])
    assert len(got["ledger_ids"]) == 1 and got["ledger_ids"][0].startswith("warning: ") and f"Did you mean {known}" in got["ledger_ids"][0]


def test_every_new_rule_is_in_the_table():
    ids = {r["id"] for r in legal.table()}
    assert {"required_banned", "weapon_conflict", "skill_weapon", "ledger_ids"} <= ids


def test_an_unknown_league_is_said(monkeypatch, tmp_path):
    from builder.data.prices import PriceFeed
    from builder.web import app as web

    feed = PriceFeed(cache_dir=tmp_path)
    monkeypatch.setattr(web, "prices", feed)
    assert web.league_issues(BuildRequest(league="Nope")) == [], "no cached list: nothing to compare with"
    (tmp_path / "leagues.json").write_text(json.dumps({"fetched_at": 0, "payload": [{"id": "Standard"}]}), encoding="utf-8")
    said = web.league_issues(BuildRequest(league="Nope"))
    assert [i["level"] for i in said] == ["warning"] and "'Nope'" in said[0]["message"] and "Standard" in said[0]["message"]
    assert web.league_issues(BuildRequest(league="Standard")) == [] and web.league_issues(BuildRequest()) == []


# A10 -------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("have, floor, text", [
    (24.6, 25, "24.6"), (24.96, 25, "24.96"), (24.4, 25, "24"), (25, 25, "25"), (25.4, 25, "25"), (24.99999, 25, "just under 25"),
    (4999.7, 5000, "4,999.7"), (-3.2, 0, "-3"), (float("inf"), 10, "∞"), (0, 5, "0"),
])
def test_a_missed_floor_never_reads_as_met(have, floor, text):
    assert fmt_against(have, floor) == text


def test_the_gap_never_reads_zero():
    assert fmt_gap(0.4) == "0.4" and fmt_gap(12.4) == "12" and fmt_gap(0.0001) == "under 0.001" and fmt_gap(0) == "0"


def test_the_floor_row_and_the_way_out_say_different_numbers(data):
    from builder.search.run import relaxations

    compiled = compile_request(BuildRequest(), data)
    facts = {"stats": {"MovementSpeedIncrease": 24.6, "FireResist": 74.9}, "skillGroups": [], "passives": [], "items": [], "warnings": [],
             "className": "", "ascendClassName": ""}
    rows = {r.label: r for check in compiled.checks for r in [check(facts)] if r.label in ("Movement speed (% increased)", "Fire resistance")}
    speed = rows["Movement speed (% increased)"]
    assert (speed.requested, speed.delivered, speed.ok) == ("≥ 25", "24.6", False)
    assert rows["Fire resistance"].delivered == "74.9"
    hint = relaxations([speed.__dict__])[0]
    assert "floor to 24, the most found" in hint, hint


def test_the_gate_and_the_part_time_rows_too():
    from builder.search.run import dps_gate_on_headline, floors_at_full_uptime, whole_below

    row = [{"label": "DPS gate", "requested": "≥ 100", "delivered": "0", "ok": False, "note": ""}]
    dps_gate_on_headline(row, 100, 99.7)
    assert row[0]["delivered"] == "99.7" and row[0]["ok"] is False
    life = [{"label": "Life", "requested": "≥ 3,000", "delivered": "3,200", "ok": True, "note": ""}]
    floors_at_full_uptime(life, [SimpleNamespace(stat="Life", floor=3000, label="Life")], {"Life": 3200}, [{"Life": -200.4}])
    assert life[0]["delivered"].startswith("2,999.6 with part-time effects off")
    assert whole_below(life[0]["delivered"]).startswith("2,999 with part-time effects off")
    assert whole_below("820") == "820" and whole_below("-3.2") == "-4" and whole_below("just under 25") == "24"


def test_the_way_out_is_a_floor_the_build_meets(data):
    """AUDIT107 A67-522: a figure far below its floor is shown rounded, and the hint took the rounded one."""
    from builder.search.run import dps_gate_on_headline, relaxations

    compiled = compile_request(BuildRequest(), data)
    facts = {"stats": {"FireResist": 30.6}, "skillGroups": [], "passives": [], "items": [], "warnings": [], "className": "",
             "ascendClassName": ""}
    fire, = [r for check in compiled.checks for r in [check(facts)] if r.label == "Fire resistance"]
    assert fire.delivered == "31" and "floor to 30, the most found" in relaxations([fire.__dict__])[0]
    gate = [{"label": "DPS gate", "requested": "≥ 100,000", "delivered": "0", "ok": False, "note": ""}]
    dps_gate_on_headline(gate, 100_000, 45_678.6)
    assert gate[0]["delivered"] == "45,679" and relaxations(gate)[0].startswith("lower the DPS gate to 45,678")
    short = [{**fire.__dict__, "delivered": "31 with part-time effects off (80 with them on)"}]
    assert "to 30 with part-time effects off (80 with them on), the most" in relaxations(short)[0]


def test_a_soft_floors_warning_and_the_rarity_row():
    row = constraints.soft_check(constraints.Penalty("Survives the boss's Fire hit", "FireMaximumHitTaken", 9000, soft=True), 8999.7)
    assert "8,999.7 of 9,000 (0.3 short" in row.delivered
    rarity = constraints.rarity_check(constraints.Penalty(constraints.RARITY_LABEL, constraints.RARITY_STAT, 60),
                                      {"stats": {constraints.RARITY_STAT: 59.8}})
    assert rarity.delivered == "59.8 (short by 0.2)"


# A14 -------------------------------------------------------------------------------------------------------------------

RING = "Item Class: Rings\nRarity: Rare\nDoom Loop\nSapphire Ring\n--------\nItem Level: 80\n--------\n"


def test_impossible_pasted_items_get_a_remark_and_are_still_used(data):
    slip = read_item(RING + "+99999 to maximum Life", data, "Ring 1")
    assert slip.error is None and len(slip.remarks) == 1 and "+99999 to maximum Life" in slip.remarks[0]
    assert slip.remarks[0] in slip.card["notes"]
    twelve = read_item(RING + "\n".join(f"+{n} to maximum Life" for n in range(40, 52)), data, "Ring 1")
    assert "at least 12 affixes" in twelve.remarks[0] and "normally holds 6" in twelve.remarks[0]
    bows = read_item(RING.replace("Rings", "Bows") + "+30 to maximum Life", data, "Ring 1")
    assert "Item Class: Bows" in bows.remarks[0] and bows.type == "Ring"


def test_check_request_says_them_too(data):
    issues = compile_request(BuildRequest(owned_items=[{"text": RING + "+99999 to maximum Life", "slot": "Ring 1"}],
                                          slot_picks=[{"slot": "Amulet", "text": RING.replace("Rings", "Amulets").replace(
                                              "Sapphire Ring", "Azure Amulet") + "+45000 to maximum Mana"}]), data).issues
    said = [(i.level, i.field, i.message) for i in issues if "Check the number" in i.message]
    assert [s[:2] for s in said] == [("warning", "owned_items.0"), ("warning", "slot_picks")], issues


def test_real_items_get_no_remark(data):
    # every item text the item-reader's own tests hold (the game's, trade's and PoB's copies of real items)
    import test_itemtext
    import test_owned_items

    texts = {v for module in (test_itemtext, test_owned_items) for v in vars(module).values()
             if isinstance(v, str) and "\n" in v and ("Rarity:" in v or "Item Class:" in v)}
    assert len(texts) >= 3
    remarked = {read.name: read.remarks for text in texts if (read := read_item(text, data)).remarks}
    assert not remarked, remarked


def test_a_figure_two_affixes_add_up_to_is_fine_and_a_slip_of_a_digit_is_not(data):
    for line, odd in (("+238 to maximum Life", False), ("+1100 to maximum Life", True), ("+45% to Fire Resistance", False),
                      ("+450% to Fire Resistance", True)):
        assert bool(read_item(RING + line, data, "Ring 1").remarks) is odd, line


def test_hybrid_lines_and_a_wide_ring_are_fine(data):
    six = RING + ("+110 to maximum Life\n+140 to maximum Mana\nAdds 10 to 18 Fire damage to Attacks\n+40% to Fire Resistance\n"
                  "+40% to Cold Resistance\n+40% to Lightning Resistance")
    assert read_item(six, data, "Ring 1").remarks == []


@pytest.mark.parametrize("said, kind", [("Two Hand Maces", "Two Hand Mace"), ("Quarterstaves", "Staff"), ("Foci", "Focus"),
                                        ("Boots", "Boots"), ("Gloves", "Gloves"), ("Body Armours", "Body Armour"), ("Nonsense", None)])
def test_the_games_class_words(data, said, kind):
    from builder.request.oddities import class_of

    assert class_of(said, {b["type"] for b in data.bases}) == kind


# B6 / B8 -----------------------------------------------------------------------------------------------------------------

def test_no_text_waits_for_the_launch(monkeypatch):
    from builder.data import tree10 as page_tree
    from builder.pob import tree10

    monkeypatch.setattr(tree10, "active", lambda: True)
    for text in (tree10.preview_note(), page_tree.LABEL, legal.THIRD_SET_NOTE):
        assert "subject to change" not in text and "PREVIEW" not in text and "until 1.0" not in text, text
    assert "v0.25.0" in legal.THIRD_SET_NOTE


def test_the_pages_tree_carries_todays_label(monkeypatch, tmp_path):
    # the converted tree on disk was written before launch, with the label of that day, and the page showed that one
    from builder.data import tree10 as page_tree

    old = {"treeVersion": "1_0", "label": "1.0.0 preview tree (GGG 11 Dec), subject to change", "source": page_tree.SOURCE,
           "nodes": [], "classes": []}
    path = tmp_path / "tree.json"
    monkeypatch.setenv("POE2_TREE_FILE", str(path))
    path.write_text(json.dumps(old), encoding="utf-8")
    assert GameData().page_tree["label"] == page_tree.LABEL
    path.write_text(json.dumps({**old, "source": "another export", "label": "its own"}), encoding="utf-8")
    assert GameData().page_tree["label"] == "its own"


def test_a_jewels_numbers_are_read_against_jewel_affixes(data):
    """AUDIT107 A67-523: gear rolls far more of the same line than a jewel can, or doesn't roll it at all."""
    jewel = "Item Class: Jewels\nRarity: Rare\nHonour Bane\nRuby\n--------\nItem Level: 80\n--------\n"
    for line, odd in (("12% increased Global Physical Damage", False), ("24% increased Global Physical Damage", False),
                      ("18% increased Thorns damage", False), ("60% increased Global Physical Damage", True),
                      ("90% increased Thorns damage", True)):
        assert bool(read_item(jewel + line, data).remarks) is odd, line
