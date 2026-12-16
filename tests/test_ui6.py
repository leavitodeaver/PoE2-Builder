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


# (UI6, JOB 2) the curated Mechanics catalog (builder/request/mechanics_catalog.py) --------------------------------------

def _data():
    return _rules.__dict__.get("data") or _rules()[1]


def test_every_raw_name_is_an_entry_a_dropped_flag_or_shown_under_other():
    from builder.request import mechanics_catalog as mc

    data = _data()
    cat = mc.catalog(data, mc.game_dir(data))
    raws = mc.raw_names(data)
    covered = {r.lower() for e in cat["entries"] for r in e["raw"]} | set(mc.dropped_names())
    assert set(raws) <= covered, sorted(set(raws) - covered)  # nothing vanishes: new data shows under 'Other'
    assert not set(mc.dropped_names()) & {r.lower() for e in mc.ENTRIES for r in e[4]}  # a name is dropped OR offered
    names = [e["name"].lower() for e in cat["entries"]]
    assert len(names) == len(set(names))  # no case twins any more
    assert len(cat["entries"]) < len(raws) / 1.5  # curated: far fewer than the 233 raw names
    assert set(cat["groups"]) <= set(mc.GROUPS) and all(e["group"] in cat["groups"] for e in cat["entries"])
    for gone in ("GamepadDeflectable", "Totemable", "UseGlobalStats", "grants_active_skill"):
        assert gone not in {r for e in cat["entries"] for r in e["raw"]}
    assert all(d["evidence"] for d in cat["dropped"])


def test_entries_carry_the_games_definitions_when_the_files_are_there():
    from builder.request import mechanics_catalog as mc

    data = _data()
    where = mc.game_dir(data)
    if where is None:
        import pytest
        pytest.skip("no exported game files beside the data")
    cat = mc.catalog(data, where)
    by = {e["id"]: e for e in cat["entries"]}
    assert by["projectile"]["tooltip"].startswith("A Projectile is") and "[" not in by["projectile"]["tooltip"]
    assert by["minion"]["term"] == "Minions"
    assert sum(1 for e in cat["entries"] if e["tooltip"]) > 0.7 * sum(1 for e in cat["entries"] if not e["id"].startswith("raw:"))


def test_an_entry_means_any_of_its_raw_names_and_old_raw_names_still_load():
    from builder.request import mechanics_catalog as mc
    from builder.request.constraints import compile_request
    from builder.request.schema import BuildRequest

    assert mc.tags_for("Minions") == {"minion", "createsminion"} and mc.tags_for("CreatesSkeletonMinion") == {"createsskeletonminion"}
    assert mc.carries({"createsminion", "spell"}, "Minions") and not mc.carries({"spell"}, "Minions")
    assert mc.entry_for_raw("Channel")[1] == "Channelling skills" and mc.entry_for_raw("Totemable") is None
    data = _data()
    for name in ("Minions", "minion", "CreatesMinion", "Totemable", "Fire damage"):  # entry names and raw names alike
        issues = compile_request(BuildRequest(require={"mechanics": [name]}), data).issues
        assert not [i for i in issues if i.field.startswith("require.mechanics") or "Unknown mechanic" in i.message], (name, issues)
    # banning an entry bans every gem carrying any of its raw names
    compiled = compile_request(BuildRequest(forbid={"mechanics": ["Minions"]}), data)
    minion_gems = {g["name"] for g in data.gems if {t.lower() for t in g["tags"] + g["skillTypes"]} & {"minion", "createsminion"}}
    assert minion_gems and minion_gems <= compiled.filters.forbidden_gems


def test_required_items_and_gems_read_the_entries():
    from builder.search import required_items

    gem = {"tags": ["spell"], "skillTypes": ["CreatesMinion"]}
    assert required_items.carries(gem, "Minions") and required_items.carries(gem, "createsminion")
    assert not required_items.carries(gem, "Totems")


def test_options_serve_the_catalog_and_themes_only_when_present():
    from builder.web import app as web

    opts = web.options()
    cat = opts["mechanics_catalog"]
    assert cat["entries"] and cat["groups"] and cat["raw_to_entry"]["CreatesMinion"] == "minion"
    assert ("themes" in opts) == bool(web.theme_options())
    assert opts["lists"]["mechanics"]  # (the raw list stays for older pages)


# (UI6; AUDIT74 A67-104) one owned rune frees ONE socket of an item, not every socket ----------------------------------

def _owned_catalog(owned=1, market=1.0):
    from types import SimpleNamespace

    from builder.search.rares import RuneCatalog

    catalog = RuneCatalog(SimpleNamespace(ssf=False, price_cap=100.0, data=SimpleNamespace(runes=[])), {"Greater Iron Rune": market})
    catalog.owned, catalog.worn = {"Greater Iron Rune": owned}, lambda: {"Helmet": None}
    return catalog


def test_one_owned_rune_in_three_sockets_frees_one():
    catalog = _owned_catalog()
    three = ["Greater Iron Rune"] * 3
    assert catalog.total(three, "Helmet") == 2.0  # one free, two at market
    assert catalog.price("Greater Iron Rune", "Helmet", ["Greater Iron Rune"]) == 1.0
    assert catalog.price("Greater Iron Rune", "Helmet") == 0.0
    assert _owned_catalog(owned=3).total(three, "Helmet") == 0.0
    assert catalog.total(three[:2], "Helmet", before=["Greater Iron Rune"]) == 2.0  # a bound copy came first


def test_the_socket_filler_pays_for_the_copies_past_the_owned_one():
    import pathlib

    from builder.data import GameData
    from builder.search.gear import Gear
    from tests.test_searchc1_sockets import _StubBuild, _runes_in

    base = next(b for b in GameData().bases if b["name"] == "Daggerfoot Shoes")
    gear = Gear.__new__(Gear)
    gear.runes = _owned_catalog()
    gear.build = _StubBuild(lambda raw: 1.0, lambda raw: {"Life": 1000 + 50 * _runes_in(raw).count("Greater Iron Rune")})
    chosen: list[str] = []
    # 3 sockets, one owned copy, 1.5 div left: the first copy free, the second 1.0, the third would make 2.0 > 1.5
    gear.fill_sockets("Boots", base, "Rarity: Normal\nDaggerfoot Shoes", chosen, 0, 3, 1.0, 1.5, ["Greater Iron Rune"],
                      lambda n: True, float("inf"))
    assert chosen == ["Greater Iron Rune"] * 2
    assert gear.runes.total(chosen, "Boots") == 1.0
    assert pathlib.Path  # (pure: no PoB)


def test_a_raw_name_keeps_its_own_meaning():
    """(AUDIT74 A67-106) a raw tag equal to an entry id ('trigger', 'command', 'cooldown', 'area') meant the whole entry:
    now every raw name of the data reads as itself, so a saved request matches the same gems as before the catalog."""
    from builder.request import mechanics_catalog as mc

    data = _data()
    raws = mc.raw_names(data)
    assert not [e[1] for e in mc.ENTRIES if e[1].lower() in raws]  # no display name is a raw name
    for raw in raws.values():
        assert mc.tags_for(raw) == {raw.lower()}, raw
    count = lambda name: sum(1 for g in data.gems if mc.carries({t.lower() for t in g["tags"] + g["skillTypes"]}, name))
    old = lambda raw: sum(1 for g in data.gems if raw.lower() in {t.lower() for t in g["tags"] + g["skillTypes"]})
    for raw in ("trigger", "command", "cooldown", "area", "minion", "persistent"):
        assert count(raw) == old(raw), raw
    # the split entries: triggers vs triggered, commands vs commandable minions
    assert mc.tags_for("Triggered skills") == {"triggered", "inbuilttrigger"} and mc.tags_for("Triggers other skills") == {"triggers"}
    # (UI14) 1.0's skill type CommandsMinions means what the command tag does (Bolstered Bulwark, Fervent Cry, ...)
    assert mc.tags_for("Minion commands") == {"command", "commandsminions"} and mc.tags_for("Commandable minions") == {"commandableminion"}
