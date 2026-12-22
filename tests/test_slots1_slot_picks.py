"""SLOTS1 part 2 (THE USER, 11 Dec 2026: "click on a slot, add whatever piece of gear you want in that slot, and then the
optimizer builds around those choices"): the request's slot_picks, their legality (Check request) and the options a slot
offers. Pure: the real game data, no PoB."""

from __future__ import annotations

import os

import pytest

from builder.request import slot_picks
from builder.request.schema import BuildRequest

BASE = dict(level=95, class_name="Monk", ascendancies=["Acolyte of Chayula"])

# (SLOTS2; the manager 11 Dec 21:08, AUDIT84 pass 377) these tests use a One Hand Sword (Benevolence, a 1.0 unique, or a
# Commander Sword base): the 0.5 rules list One Hand Swords as unreleased (game_rules.yaml 'unreleased', line 15) and
# 0.5's PoB data has no sword unique (checked: GameData under POE2_RULES=0.5: 15 One Hand Sword bases, 0 sword uniques,
# no Benevolence), so they run under the 1.0 rules only
needs_swords = pytest.mark.skipif((os.environ.get("POE2_RULES") or "1.0").strip() == "0.5",
                                  reason="the 0.5 rules have no One Hand Swords (unreleased) and no Benevolence")


@pytest.fixture(scope="module")
def data():
    from builder import preview
    from builder.data import GameData

    # (TRAIN176E) the data a request is checked against (web/app.py: preview.data_for; the search: context.py's
    # preview.add_uniques): under the 1.0 rules it holds the preview uniques, UNIQ10's Benevolence among them. Plain
    # GameData() had Benevolence only through ITEMS2's duplicate tool_uniques.json copy, which ITEMS4's resolution
    # (items3-probe-m16 9e0e17b2e) dropped so the unique is defined once.
    return preview.data_for(BuildRequest(**BASE), GameData())


def problems(data, *picks, **fields):
    return slot_picks.check(BuildRequest(**{**BASE, **fields, "slot_picks": list(picks)}), data)


@needs_swords
def test_each_slot_holds_its_classes(data):
    assert "One Hand Sword" in slot_picks.slot_classes(data, "Weapon 1")
    assert "Focus" in slot_picks.slot_classes(data, "Weapon 2") and "Focus" not in slot_picks.slot_classes(data, "Weapon 1")
    assert slot_picks.slot_classes(data, "Ring 2") == ["Ring"]
    assert slot_picks.slot_classes(data, "Helmet") == ["Helmet"]
    assert all(b.get("subType") == "Life" for b in slot_picks.slot_bases(data, "Flask 1"))
    assert "Charm 1" in slot_picks.pick_slots() and "Weapon 1 Swap" in slot_picks.pick_slots()


@needs_swords
def test_slot_options_give_bases_uniques_and_mod_groups(data):
    options = slot_picks.slot_options(data, "Weapon 1")
    assert "Benevolence" in options["uniques"]
    assert any(b["type"] == "One Hand Sword" for b in options["bases"])
    helmet = slot_picks.slot_options(data, "Helmet")
    life = [m for m in helmet["mods"] if m["group"] == "IncreasedLife"]
    assert life and "#" in life[0]["line"] and "maximum Life" in life[0]["line"]


@needs_swords
def test_a_legal_pick_of_each_kind_passes(data):
    helmet_base = slot_picks.slot_bases(data, "Helmet")[0]["name"]
    assert problems(data, {"slot": "Weapon 1", "unique": "Benevolence"},
                    {"slot": "Helmet", "base": helmet_base},
                    {"slot": "Gloves", "mods": [{"group": "IncreasedLife", "line": "+# to maximum Life"}]}) == []


@needs_swords
def test_illegal_picks_are_refused_with_the_reason(data):
    assert problems(data, {"slot": "Weapon 2", "unique": "Benevolence"}) == []  # (a sword may sit in the off hand)
    found = " | ".join(problems(data, {"slot": "Helmet", "unique": "Benevolence"}))
    assert "Benevolence is a One Hand Sword, and Helmet holds a Helmet" in found
    found = " | ".join(problems(data, {"slot": "Ring 1", "base": "Commander Sword"}))
    assert "Commander Sword is a One Hand Sword, and Ring 1 holds a Ring" in found
    found = " | ".join(problems(data, {"slot": "Helmet", "unique": "Benevolence", "base": "Commander Sword"}))
    assert "pick ONE" in found
    found = " | ".join(problems(data, {"slot": "Helmet", "unique": "No Such Item"}))
    assert "no unique named" in found
    found = " | ".join(problems(data, {"slot": "Weapon 1 Swap", "unique": "Benevolence"}, weapon_swap="never"))
    assert "Weapon swap to 'never'" in found
    found = " | ".join(problems(data, {"slot": "Belt", "mods": [{"group": "NoSuchGroup", "line": "nothing"}]}))
    assert "nothing can't roll on any Belt base" in found
    found = " | ".join(problems(data, {"slot": "Neck", "unique": "Benevolence"}))
    assert "isn't one of" in found


def ctx_for(**fields):
    from builder.search.context import Context, make_payload

    return Context(make_payload(BuildRequest(**{**BASE, **fields})))


@needs_swords
def test_compile_gives_the_search_its_picks(data):
    from builder.request.constraints import compile_request

    compiled = compile_request(BuildRequest(**BASE, slot_picks=[
        {"slot": "Weapon 1", "unique": "Benevolence", "owned": True},
        {"slot": "Gloves", "mods": [{"group": "IncreasedLife"}]}]), data)
    assert not compiled.errors, compiled.errors
    assert compiled.picks["uniques"] == {"Weapon 1": "Benevolence"} and compiled.picks["owned"]["Weapon 1"]
    assert compiled.picks["rares"] == {"Gloves": {"base": None, "groups": ["IncreasedLife"], "mins": {}}}  # (SLOTS2: mins)
    bad = compile_request(BuildRequest(**BASE, slot_picks=[{"slot": "Helmet", "unique": "Benevolence"}]), data)
    assert any(i.field == "slot_picks" for i in bad.errors)


@needs_swords
def test_a_weapon_pick_decides_the_hand_it_sits_in():
    from builder.search.skeletons import enumerate_skeletons

    # a spell, no weapon rule: the picked sword in the MAIN hand
    ctx = ctx_for(slot_picks=[{"slot": "Weapon 1", "unique": "Benevolence"}])
    found, problems = enumerate_skeletons(ctx, ["Enfeeble"])
    print([s.label for s in found], problems)
    assert found and not problems and all(s.weapon == "One Hand Sword" and not s.swap for s in found)
    # the same sword picked for the OFF hand: a setup with it there
    ctx = ctx_for(slot_picks=[{"slot": "Weapon 2", "unique": "Benevolence"}])
    found, problems = enumerate_skeletons(ctx, ["Enfeeble"])
    print([s.label for s in found], problems)
    assert found and not problems and all(s.offhand == "One Hand Sword" for s in found)
    # picked for weapon swap: the user's own choice, no tick needed
    ctx = ctx_for(slot_picks=[{"slot": "Weapon 1 Swap", "unique": "Benevolence"}])
    found, problems = enumerate_skeletons(ctx, ["Ice-Tipped Arrows"])
    print([s.label for s in found], problems)
    assert found and not problems and all(s.swap and s.swap_weapon == "One Hand Sword" for s in found)
    # a main skill that can't hold it in the picked hand: the closest, with the reason
    ctx = ctx_for(slot_picks=[{"slot": "Weapon 1", "unique": "Benevolence"}])
    found, problems = enumerate_skeletons(ctx, ["Ice-Tipped Arrows"])
    print([s.label for s in found], problems)
    assert found and "Benevolence (One Hand Sword)" in " ".join(problems)


def test_has_group_reads_any_tier(data):
    ctx = ctx_for()
    assert slot_picks.has_group(ctx, "Rarity: RARE\nX\nY\n+87 to maximum Life\n", "IncreasedLife")
    assert not slot_picks.has_group(ctx, "Rarity: RARE\nX\nY\n+30% to Fire Resistance\n", "IncreasedLife")


# (SLOTS1 phase 2; THE USER 11 Dec: "that needs to account for the alterations to that screen as well, like ritualist
# having 3 ring slots and master at arms having 3 weapon swaps and any others I'm forgetting")
def layout(data, **fields):
    return {s["slot"]: s for s in slot_picks.slot_layout(BuildRequest(**{**BASE, **fields}), data)["slots"]}


def test_ring_3_exists_only_with_a_ring_slot_passive_the_request_allows(data):
    ritualist = dict(class_name=None, ascendancies=["Ritualist"])
    assert layout(data, **ritualist)["Ring 3"]["state"] == "if" and "Unfurled Finger" in layout(data, **ritualist)["Ring 3"]["why"]
    assert problems(data, {"slot": "Ring 3", "base": slot_picks.slot_bases(data, "Ring 3")[0]["name"]}, **ritualist) == []
    assert layout(data)["Ring 3"]["state"] == "no"  # (a Monk: no Ritualist)
    found = " | ".join(problems(data, {"slot": "Ring 3", "base": slot_picks.slot_bases(data, "Ring 3")[0]["name"]}))
    assert "this build has no such slot" in found and "Unfurled Finger" in found
    banned = layout(data, **ritualist, forbid={"passives": ["Unfurled Finger"]})["Ring 3"]
    assert banned["state"] == "no"


def test_the_third_weapon_set_is_shown_but_refused_until_pob_has_it(data):
    third = layout(data, class_name=None, ascendancies=[])["Weapon 1 Set 3"]
    assert third["state"] == "if" and not third["calculated"] and "Manifold Master" in third["why"]
    found = " | ".join(problems(data, {"slot": "Weapon 1 Set 3", "unique": "Benevolence"}, class_name=None,
                                ascendancies=[]))
    assert "the tool can't score a third weapon set yet" in found and "v0.25.0" in found and "pick it in weapon set 1 or 2" in found
    assert layout(data)["Weapon 1 Set 3"]["state"] == "no"  # (a Monk: no Master at Arms)
    assert layout(data, class_name=None, ascendancies=[], weapon_swap="never")["Weapon 2 Set 3"]["state"] == "no"


def test_body_armour_charm_flask_and_ring_changes_refuse_picks_with_the_reason(data):
    body = slot_picks.slot_bases(data, "Body Armour")[0]["name"]
    # The Bringer of Rain: "Can't use Body Armour"
    rain = dict(require={"uniques": ["The Bringer of Rain"]})
    assert layout(data, **rain)["Body Armour"]["state"] == "no"
    assert "Can't use Body Armour" in " | ".join(problems(data, {"slot": "Body Armour", "base": body}, **rain))
    # Smith's Masterwork required: a Normal body armour only (a base pick passes, a rare / unique pick doesn't)
    smith = dict(class_name="Warrior", ascendancies=["Smith of Kitava"], require={"passives": ["Smith's Masterwork"]})
    assert problems(data, {"slot": "Body Armour", "base": body}, **smith) == []
    found = " | ".join(problems(data, {"slot": "Body Armour", "base": body,
                                       "mods": [{"group": "IncreasedLife"}]}, **smith))
    assert "a Normal Body Armour only" in found
    # Oasis: 'Cannot use Charms'
    oasis = dict(require={"passives": ["Oasis"]})
    assert all(s["state"] == "no" for n, s in layout(data, **oasis).items() if n.startswith("Charm"))
    charm = slot_picks.slot_bases(data, "Charm 1")[0]["name"]
    assert "Cannot use Charms" in " | ".join(problems(data, {"slot": "Charm 1", "base": charm}, **oasis))
    # Thief's Torment in Ring 1: 'Can't use other Rings' turns Ring 2 off
    ring = slot_picks.slot_bases(data, "Ring 2")[0]["name"]
    found = " | ".join(problems(data, {"slot": "Ring 1", "unique": "Thief's Torment"}, {"slot": "Ring 2", "base": ring}))
    assert "Can't use other Rings" in found


def test_a_ring_3_pick_needs_three_ring_slots():
    from builder.search.required_items import rings_needed

    ctx = ctx_for(class_name=None, ascendancies=["Ritualist"],
                  slot_picks=[{"slot": "Ring 3", "base": "Gold Ring"}])
    assert not ctx.compiled.errors, ctx.compiled.errors
    assert rings_needed(ctx) == 3


RING_PASTE = """Rarity: RARE
Woe Loop
Amethyst Ring
Item Level: 80
+30% to Cold Resistance"""


@needs_swords
def test_a_pasted_pick_is_owned_by_default_and_unticked_is_priced(data):
    """(THE USER 11 Dec 15:16) the 'owned' box is ticked by default for a pasted item (free); unticked, the item is
    priced from the market. A unique / base pick isn't owned unless ticked."""
    from builder.request.constraints import compile_request

    def owned(*picks):
        compiled = compile_request(BuildRequest(**BASE, slot_picks=list(picks)), data)
        assert not compiled.errors, compiled.errors
        return compiled.picks["owned"]

    assert owned({"slot": "Ring 1", "text": RING_PASTE}) == {"Ring 1": True}
    assert owned({"slot": "Ring 1", "text": RING_PASTE, "owned": False}) == {"Ring 1": False}
    assert owned({"slot": "Weapon 1", "unique": "Benevolence"}) == {"Weapon 1": False}


def test_a_pasted_rare_reads_its_affixes_for_the_price_model():
    from builder.search.rares import AffixPools, mod_lines, rare_price

    ctx = ctx_for()
    pool = AffixPools(ctx).pool("Amethyst Ring")
    affixes = slot_picks.paste_affixes(pool, RING_PASTE, slot_picks.mods_by_id(ctx.data))
    assert len(affixes) == 1 and "Cold" in " ".join(affixes[0].lines)
    # (its tier: the one whose range holds the rolled 30)
    ranges = mod_lines(slot_picks.mods_by_id(ctx.data)[affixes[0].id])
    assert any(slot_picks._within(line, "+30% to Cold Resistance") for line in ranges), ranges
    assert rare_price("Ring 1", affixes) > 0


class _Build:  # (SLOTS2) a stand-in Build for Gear.setup: equips into a dict, no PoB
    def __init__(self, ctx):
        self.ctx, self.equipped, self.locked_slots = ctx, {}, set()

    def equip(self, slot, option, active=True):
        self.equipped[slot] = option
        return 0.0


def test_an_owned_pick_spends_one_owned_copy(data):  # (SLOTS2; AUDIT82 A67-155)
    """Requirements [X, X] with ONE owned entry and X picked (owned) for Ring 1: the pick is the owned copy, so the
    second copy is priced (before: both free, one owned copy paid for two)."""
    import random

    from builder.search.gear import OWNED, Gear

    ring = sorted(u["name"] for u in data.uniques if u.get("type") == "Ring")[0]
    ctx = ctx_for(require={"uniques": [ring, ring]}, owned_uniques=[ring],
                  slot_picks=[{"slot": "Ring 1", "unique": ring, "owned": True}])
    gear = Gear(_Build(ctx), None, None, random.Random(0))
    assert not gear.setup()
    worn = {s: o for s, o in gear.build.equipped.items() if o is not None and o.name == ring}
    assert set(worn) == {"Ring 1", "Ring 2"}, worn
    assert worn["Ring 1"].confidence == OWNED and worn["Ring 1"].price == 0
    assert worn["Ring 2"].confidence != OWNED, worn["Ring 2"]
    # two owned entries: both copies free
    ctx = ctx_for(require={"uniques": [ring, ring]}, owned_uniques=[ring, ring],
                  slot_picks=[{"slot": "Ring 1", "unique": ring, "owned": True}])
    gear = Gear(_Build(ctx), None, None, random.Random(0))
    assert not gear.setup()
    assert all(o.confidence == OWNED for o in gear.build.equipped.values() if o is not None and o.name == ring)


SPEED = {"group": "MovementVelocity", "line": "#% increased Movement Speed"}


def test_a_mods_minimum_is_checked_compiled_and_read(data):  # (SLOTS2; UI12 c5a99320f sends PickMod.min)
    from builder.request.constraints import compile_request

    top = slot_picks.mod_groups(data, "Boots")["MovementVelocity"]["top"]
    assert top and top >= 20, top  # (the group's best tier's high end)
    assert not problems(data, {"slot": "Boots", "mods": [{**SPEED, "min": top}]})
    found = " | ".join(problems(data, {"slot": "Boots", "mods": [{**SPEED, "min": top + 1}]}))
    assert f"rolls at most {top:g} (its best tier), below your minimum {top + 1:g}" in found, found
    compiled = compile_request(BuildRequest(**BASE, slot_picks=[{"slot": "Boots", "mods": [{**SPEED, "min": 20}]}]), data)
    assert not compiled.errors, compiled.errors
    assert compiled.picks["rares"]["Boots"]["mins"] == {"MovementVelocity": 20}
    ctx = ctx_for()
    rare = compiled.picks["rares"]["Boots"]
    assert slot_picks.meets_pick(ctx, "Rarity: Rare\nX\nY\n25% increased Movement Speed", rare)
    assert not slot_picks.meets_pick(ctx, "Rarity: Rare\nX\nY\n15% increased Movement Speed", rare)
    assert not slot_picks.meets_pick(ctx, "Rarity: Rare\nX\nY\n+50 to maximum Life", rare)
    assert slot_picks.meets_pick(ctx, "Rarity: Rare\nX\nY\n15% increased Movement Speed", {**rare, "mins": {}})
    assert slot_picks.lift_line("15% increased Movement Speed", 20) == "20% increased Movement Speed"
    assert slot_picks.lift_line("Adds 3 to 9 Fire Damage", 4.5) == "Adds 5 to 9 Fire Damage"


def test_the_rare_fill_holds_a_picked_mod_to_its_minimum(data):  # (SLOTS2)
    """The search's rare for a slot with a must-have mod and a minimum: the affix's first number is at least the
    minimum (rolled up within its range); a minimum past what the gear tier's tier can roll builds no rare (ensure_picks
    then says so). No PoB: a stand-in scores a longer item higher."""
    import random

    from builder import clock
    from builder.search.gear import Gear

    life = {"group": "IncreasedLife", "line": "+# to maximum Life"}

    def gear_for(low, budget={"divines": 100000}):  # (a number: the market row, rolls ~70% up each range)
        ctx = ctx_for(budget=budget,
                      slot_picks=[{"slot": "Boots", "mods": [{**life, "min": low}]}])
        build = _Build(ctx)
        build.spent = lambda: 0.0
        gear = Gear(build, None, None, random.Random(0))
        gear.restriction = lambda slot: None
        gear.deltas = lambda slot, raws: [(float(len(r)), {}) for r in raws]
        return ctx, gear

    ctx, gear = gear_for(1)
    plain = gear.build_rare("Boots", clock.now() + 30)
    assert plain is not None
    rolled = slot_picks.group_value(ctx, plain.raw, "IncreasedLife")
    pool = [a for a in gear.pools.pool(plain.base) if a.group == "IncreasedLife"]
    reach = max(slot_picks.mod_top(slot_picks.mod_by_id(data, a.id)) for a in pool)  # (the gear tier's best tier)
    print(plain.raw, rolled, reach)
    assert rolled is not None and rolled < reach  # (the gear tier rolls part way up its range)
    ctx, gear = gear_for(reach)
    held = gear.build_rare("Boots", clock.now() + 30)
    assert held is not None and slot_picks.group_value(ctx, held.raw, "IncreasedLife") == reach, held.raw
    assert slot_picks.meets_pick(ctx, held.raw, ctx.compiled.picks["rares"]["Boots"])
    # past the best tier: Check request refuses it (test above); past what THIS gear tier rolls (solo self-found, mid:
    # tier 2 at best): no rare, so ensure_picks says it couldn't be built
    ctx, gear = gear_for(reach, budget={"ssf": True, "gear_tier": "mid"})
    assert not ctx.compiled.errors and ctx.compiled.picks["rares"]["Boots"]["mins"] == {"IncreasedLife": reach}
    assert gear.build_rare("Boots", clock.now() + 30) is None


FLASK_PASTE = """Item Class: Life Flasks
Rarity: Magic
Concentrated Ultimate Life Flask of the Surgeon
--------
Quality: +20% (augmented)
Recovers 1188 Life over 3 Seconds
Consumes 10 of 75 Charges on use
Currently has 75 Charges
--------
Requirements:
Level: 60
--------
Item Level: 82
--------
{line}
--------
Right click to drink. Can only hold charges while in belt. Refill at Wells or by killing monsters."""
CHARM_PASTE = """Item Class: Charms
Rarity: Magic
Amethyst Charm of the Owl
--------
Lasts 4 Seconds
Consumes 30 of 40 Charges on use
Currently has 40 Charges
+18% to Chaos Resistance
--------
Requirements:
Level: 40
--------
Item Level: 80
--------
Used when you take Chaos damage from a Hit (implicit)
--------
Used automatically when condition is met. Can only hold charges while in belt. Refill at Wells or by killing monsters."""


def flask_line(data) -> str:
    """A real Life flask suffix line, rolled (the 1.0 data's 'of the Surgeon' or the first Life flask suffix)."""
    from builder.search.rares import mod_lines, roll

    mod = next(m for m in data.mods["Flask"] if m.get("type") == "Suffix" and m.get("affix") == "of the Surgeon")
    return roll(mod_lines(mod)[0], 1.0)


def test_a_pasted_flask_or_charm_is_read(data):  # (SLOTS2; UI12 23:35: the page waits for this reader)
    from builder.request.itemtext import parse
    from builder.request.owned import read_item

    flask = FLASK_PASTE.format(line=flask_line(data))
    got = parse(flask, data)
    assert not got.error and got.base == "Ultimate Life Flask" and got.rarity == "MAGIC"
    props = {p["name"]: p["value"] for p in got.properties}
    assert props["Recovers Life"] == "1188 over 3 Seconds" and props["Consumes"] == "10 of 75 Charges on use"
    assert props["Currently has"] == "75 Charges" and props["Quality"] == "+20%"
    assert [m.text for m in got.mods if m.kind == "explicit"] == [flask_line(data)]
    text = got.pob_text()  # (PoB works the properties out from the base and the mods)
    assert "Recovers 1188" not in text and "Consumes 10" not in text and flask_line(data) in text
    read = read_item(flask, data)
    assert not read.error and read.type == "Flask" and read.slots == ["Flask 1"] and read.slot == "Flask 1"
    assert "Flask 2" in read_item(flask, data, slot="Flask 2").error
    charm = parse(CHARM_PASTE, data)
    props = {p["name"]: p["value"] for p in charm.properties}
    assert props["Lasts"] == "4 Seconds" and props["Effect"] == "+18% to Chaos Resistance", props
    assert [m.kind for m in charm.mods] == ["implicit", "usage"], charm.mods
    assert "+18% to Chaos Resistance" not in charm.pob_text()  # (the buff: no permanent resistance in PoB)
    read = read_item(CHARM_PASTE, data, taken=["Charm 1"])
    assert not read.error and read.type == "Charm" and read.slot == "Charm 2" and "Charm 1" in read.slots
    # a slot pick takes them; Flask 2 holds a Mana flask only
    assert not problems(data, {"slot": "Flask 1", "text": flask}, {"slot": "Charm 1", "text": CHARM_PASTE})
    assert "can't go in Flask 2" in " | ".join(problems(data, {"slot": "Flask 2", "text": flask}))


def test_a_pasted_flask_is_worn_locked_and_priced_unticked(data):  # (SLOTS2)
    import random

    from builder.search.gear import OWNED, Gear

    flask = FLASK_PASTE.format(line=flask_line(data))
    for owned in (True, False):
        ctx = ctx_for(slot_picks=[{"slot": "Flask 1", "text": flask, "owned": owned},
                                  {"slot": "Charm 1", "text": CHARM_PASTE}])
        assert not ctx.compiled.errors, ctx.compiled.errors
        gear = Gear(_Build(ctx), None, None, random.Random(0))
        gear.put = lambda slot, option: gear.build.equip(slot, option)  # (no PoB: its flask numbers aren't needed here)
        assert not gear.setup_owned()
        worn = gear.build.equipped
        assert worn["Flask 1"].base == "Ultimate Life Flask" and {"Flask 1", "Charm 1"} <= gear.build.locked_slots
        assert worn["Charm 1"].confidence == OWNED  # (a paste is owned by default)
        if owned:
            assert worn["Flask 1"].confidence == OWNED and worn["Flask 1"].price == 0
        else:
            print(worn["Flask 1"].price, worn["Flask 1"].confidence)
            assert worn["Flask 1"].confidence.startswith("the magic price model (1 affixes read)")


def test_empty_charm_trials_never_take_off_a_picked_charm(data):  # (SLOTS2; AUDIT82 A67-171)
    """A base / mods charm pick isn't locked (ensure_picks rebuilds it), yet on a Sacred Flow / Magnum Opus build the
    end trial must not take it off: it is the user's choice (before: removed when the score rose, then 'Your slot picks'
    failed)."""
    import random

    from builder.search.gear import Gear

    charm = next(b["name"] for b in data.bases if b["type"] == "Charm")
    ctx = ctx_for(slot_picks=[{"slot": "Charm 1", "base": charm}])
    assert not ctx.compiled.errors, ctx.compiled.errors
    build = _Build(ctx)
    build._build_texts = lambda: ["30% increased Spirit per empty Charm slot"]
    gear = Gear(build, None, None, random.Random(0))
    taken = []
    gear.put = lambda slot, option: taken.append(slot)
    build.equipped["Charm 1"] = next(o for o in gear.options("Charm 1") if not o.unique)
    assert "Charm 1" not in build.locked_slots
    assert gear.empty_charm_trials() == [] and not taken and build.equipped["Charm 1"] is not None
