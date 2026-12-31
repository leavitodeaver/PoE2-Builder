"""SQUIRE2 (U144; THE USER 24 Dec: "I don't know if the pob code will show how his squire is geared (something we need in our
version)"): your Squire's own gear is taken in with a request, put on him, chosen by the search and shown. Pure: stubbed Build
and Gear, small made-up builds. Real PoB: the runs in SQUIRE2's report."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.data import GameData
from builder.pob import codes
from builder.request import schema, squire_items
from builder.request.constraints import compile_request
from builder.request.owned import read_item
from builder.request.schema import BuildRequest
from builder.search import squire_gear
from builder.search.context import ItemOption
from builder.search.gear import Gear

MAUL = """Item Class: Two Hand Maces
Rarity: Rare
Doom Crusher
Blacksmith Maul
--------
Item Level: 80
--------
Adds 20 to 40 Physical Damage"""
SHIELD = "Rarity: Normal\nAegis Buckler"
RING = "Rarity: RARE\nWoe Loop\nAmethyst Ring\nItem Level: 80\n+30% to Cold Resistance"


@pytest.fixture(scope="module")
def data():
    return GameData()


def _xml(*gems, enabled="true", support=()):
    inner = "".join(f'<Gem nameSpec="{g}" gemId="Metadata/Items/Gems/{"SupportGem" if g in support else "SkillGem"}X" enabled="true"/>'
                    for g in gems)
    return ('<PathOfBuilding2><Skills activeSkillSet="1"><SkillSet id="1">'
            f'<Skill enabled="{enabled}">{inner}</Skill></SkillSet></Skills></PathOfBuilding2>')


# The request -----------------------------------------------------------------------------------------------------------

def test_each_kind_of_item_has_one_place_on_him(data):
    read = read_item(MAUL, data, wearer="squire")
    assert (read.error, read.slot) == (None, "Weapon 1")
    assert read_item(SHIELD, data, wearer="squire").slot == "Weapon 2"
    assert "no Ring slot" in read_item(RING, data, wearer="squire").error
    assert "not Helmet" in read_item(MAUL, data, "Helmet", wearer="squire").error
    assert squire_items.weapon_kind("Staff", "Warstaff") and not squire_items.weapon_kind("Staff", None)
    assert not squire_items.weapon_kind("Talisman", None) and not squire_items.weapon_kind("Bow", None)


def test_his_items_stay_apart_from_yours(data):
    request = BuildRequest(owned_items=[{"text": MAUL, "wearer": "squire"}, {"text": MAUL}])
    compiled = compile_request(request, data)
    assert not compiled.errors
    assert [r.slot for r in compiled.squire_owned] == ["Weapon 1"] and [r.slot for r in compiled.owned] == ["Weapon 1"]
    assert BuildRequest(owned_items=[{"text": MAUL}]).owned_items[0].wearer == "me"  # (a request saved before)


def test_two_items_for_one_place_and_a_shield_beside_a_two_hander_are_errors(data):
    def errors(*texts):
        request = BuildRequest(owned_items=[{"text": t, "wearer": "squire"} for t in texts])
        return " ".join(e.message for e in compile_request(request, data).errors)

    assert "another of his items already takes Weapon 1" in errors(MAUL, MAUL, MAUL)
    assert "takes both hands" in errors(MAUL, SHIELD) and "takes both hands unless Giant's Blood" in errors(MAUL, MAUL)
    with pytest.raises(ValueError, match="your Squire has no 'Ring 1' slot"):
        BuildRequest(owned_items=[{"text": RING, "slot": "Ring 1", "wearer": "squire"}])


def test_a_pasted_squire_build_says_his_gear_is_missing(data):
    code = codes.encode(_xml("Summon Squire", "Boneshatter"))

    def said(**more):
        return [i.message for i in compile_request(BuildRequest(seed_code=code, **more), data).issues if i.field == "rules.squire_gear"]

    assert any("gear is missing, so this number is too low" in m for m in said())
    assert not any("gear is missing" in m for m in said(owned_items=[{"text": MAUL, "wearer": "squire"}]))
    kept = {"kind": "continue", "squire_items": {"Weapon 1": {"raw": MAUL}}}
    assert not any("gear is missing" in m for m in said(origin=kept))


def test_a_squire_is_found_in_a_code_only_where_he_fights():
    assert squire_items.in_xml(_xml("Summon Squire", "Boneshatter"))
    assert not squire_items.in_xml(_xml("Summon Squire"))
    assert not squire_items.in_xml(_xml("Summon Squire", "Brutality I", support=("Brutality I",)))
    assert not squire_items.in_xml(_xml("Summon Squire", "Boneshatter", enabled="false"))
    assert not squire_items.in_xml(_xml("Boneshatter"))
    assert not squire_items.in_code("not a code") and not squire_items.in_code(None)


def test_the_page_shows_his_boxes_only_with_a_squire():
    assert not squire_items.in_request(BuildRequest())
    assert squire_items.in_request(BuildRequest(owned_items=[{"text": MAUL, "wearer": "squire"}]))
    assert squire_items.in_request(BuildRequest(require={"passives": ["Esteemed Mentor"]}))
    assert not squire_items.in_request(BuildRequest(forbid={"passives": ["Esteemed Mentor"]}))
    assert squire_items.in_request(BuildRequest(seed_code=codes.encode(_xml("Summon Squire", "Boneshatter"))))


# The search ------------------------------------------------------------------------------------------------------------

def _option(name, slot_type="Gloves", price=0.0, raw=None, unique=False, rare=False, sub_type=None):
    return ItemOption(name, name, slot_type, sub_type, raw or name.upper(), unique, price, "estimate", 1, rare=rare)


class FakeBuild:
    def __init__(self, scores, skills=("Boneshatter",), mine=None):
        self.scores, self.squire_gear, self.sets, self.equipped, self.score = scores, {}, [], {}, 0.0
        if mine is not None:
            self.equipped["Weapon 1"] = mine
        self._groups = [{"index": 1, "enabled": True, "gems": [{"name": n, "support": False, "enabled": True, "level": 20}
                                                              for n in (("Summon Squire", *skills) if skills else ())]}]

    def groups(self):
        return self._groups

    def spent(self):
        return sum(o.price or 0.0 for o in self.squire_gear.values()) + self.squire_weapon_price(self._groups)

    def squire_weapon_price(self, groups):
        copied = squire_gear.copy_of_yours(self)
        return float(copied.price or 0.0) if copied is not None else 0.0

    def squire_gear_deltas(self, slot, raws):
        return [(self.scores.get(raw, 0.0), {}) for raw in raws]

    def set_squire_gear(self, slot, option):
        self.sets.append((slot, option and option.name))
        self.score += self.scores.get(option.raw, 0.0) if option else 0.0
        if option is None:
            self.squire_gear.pop(slot, None)
        else:
            self.squire_gear[slot] = option


def _gear(build, options, rares=None, budget=100.0, squire_owned=(), origin=None, two_hand=("Maul",)):
    g = object.__new__(Gear)
    g.build, g.lam, g.built, g.resolve = build, 0.1, [], None
    bases = {n: {"name": n, "type": "Two Hand Mace", "tags": {"two_hand_weapon": True}} for n in two_hand}
    g.ctx = SimpleNamespace(budget=budget, ssf=False, level=90, bases_by_name=bases, gems={},
                            compiled=SimpleNamespace(squire_owned=list(squire_owned)), request=SimpleNamespace(origin=origin))
    g.options = lambda slot: options.get(slot, [])
    g.ctx.data, g.ctx.item_options = SimpleNamespace(bases=[]), {}

    def built(slot, deadline):
        assert g._squire_slot == slot  # (every what-if, budget and restriction inside is the Squire's)
        g.built.append(slot)
        return (rares or {}).get(slot)

    g._build_rare = built
    return g


@pytest.fixture(autouse=True)
def _rules(monkeypatch):
    monkeypatch.delenv("POE2_SEARCH_SQUIRE_GEAR", raising=False)


def test_the_round_buys_his_weapon_first_then_the_rest_after_their_price():
    build = FakeBuild({"RARE MAUL": 50.0, "CROWN": 5.0, "CHEAP HAT": 4.9, "DEAR BOOTS": 0.5})
    g = _gear(build, {"Helmet": [_option("Crown", "Helmet", 9.0, unique=True), _option("Cheap Hat", "Helmet", 0.5, unique=True)],
                      "Boots": [_option("Dear Boots", "Boots", 20.0, unique=True)]},
              {"Weapon 1": _option("Maul", "Two Hand Mace", 3.0, raw="RARE MAUL", rare=True)})
    assert squire_gear.round_(g, math.inf)
    assert build.sets == [("Weapon 1", "Squire's Maul"), ("Helmet", "Cheap Hat")]  # (5 - 0.9 < 4.9 - 0.05; boots cost more)
    assert g._squire_slot is None and "Weapon 2" not in g.built  # (a two-hander leaves no hand for a shield)


def test_his_other_pieces_are_judged_after_the_weapon_settles_and_a_worse_whole_is_put_back():
    build = FakeBuild({"RARE MAUL": 50.0, "CROWN": 5.0})
    options = {"Helmet": [_option("Crown", "Helmet", 9.0, unique=True)]}
    g = _gear(build, options, {"Weapon 1": _option("Maul", "Two Hand Mace", 3.0, raw="RARE MAUL", rare=True)})
    said = []
    g.settle = lambda: (said.append(sorted(build.squire_gear)), setattr(build, "score", 55.0))
    assert squire_gear.round_(g, math.inf) and said == [["Weapon 1"], ["Helmet", "Weapon 1"]]
    worse = FakeBuild({"RARE MAUL": 50.0})
    g = _gear(worse, {}, {"Weapon 1": _option("Maul", "Two Hand Mace", 3.0, raw="RARE MAUL", rare=True)})
    g.settle = lambda: setattr(worse, "score", 0.0)  # (settled, it gives nothing for its 3 divine)
    assert not squire_gear.round_(g, math.inf) and worse.squire_gear == {}


def test_a_pair_that_only_works_together_is_found(monkeypatch):
    # (Crown of Eyes makes Spell damage count for Attacks; Irongrasp's Iron Will gives Spell damage from Strength)
    crown = _option("Crown of Eyes", "Helmet", 0.2, raw="Increases and Reductions to Spell damage also apply to Attacks", unique=True)
    grasp = _option("Irongrasp", "Body Armour", 0.2, raw="Iron Will", unique=True)
    hat = _option("Good Hat", "Helmet", 1.0, raw="HAT", unique=True)

    class Pair(FakeBuild):
        def value(self, worn):
            names = {o.name for o in worn.values() if o is not None}
            return 10.0 + 5.0 * ("Good Hat" in names) + 40.0 * ({"Crown of Eyes", "Irongrasp"} <= names)

        def squire_gear_deltas(self, slot, raws):
            known = {o.raw: o for o in (crown, grasp, hat)}
            return [(self.value({**self.squire_gear, slot: known.get(raw)}), {}) for raw in raws]

        def set_squire_gear(self, slot, option):
            super().set_squire_gear(slot, option)
            self.score = self.value(self.squire_gear)

    build = Pair({})
    build.squire_gear["Weapon 1"] = _option("Maul", "Two Hand Mace")
    build.score = 10.0
    options = {"Helmet": [crown, hat], "Body Armour": [grasp]}
    monkeypatch.setattr(squire_gear, "options_for", lambda gear, slot: options.get(slot, []))
    g = _gear(build, options)
    assert squire_gear.round_(g, math.inf)
    assert {s: o.name for s, o in build.squire_gear.items() if s != "Weapon 1"} == {"Helmet": "Crown of Eyes", "Body Armour": "Irongrasp"}
    assert build.score == 50.0
    squire_gear.round_(g, math.inf)
    assert not squire_gear.round_(g, math.inf) and build.score == 50.0  # (at rest)
    alone = Pair({})
    alone.squire_gear["Weapon 1"], alone.score = _option("Maul", "Two Hand Mace"), 10.0
    options.pop("Body Armour")
    squire_gear.round_(_gear(alone, options), math.inf)
    assert alone.squire_gear["Helmet"].name == "Good Hat"  # (the crown alone is put back)


def test_a_slot_is_tried_again_only_when_something_changed():
    build = FakeBuild({"RARE MAUL": 50.0})
    g = _gear(build, {}, {"Weapon 1": _option("Maul", "Two Hand Mace", 3.0, raw="RARE MAUL", rare=True)})
    squire_gear.round_(g, math.inf)
    g.built.clear()
    assert not squire_gear.round_(g, math.inf) and g.built == []
    build._groups[0]["gems"].append({"name": "Perfect Strike", "support": False, "enabled": True, "level": 20})
    squire_gear.round_(g, math.inf)
    assert g.built == ["Weapon 1", "Gloves", "Body Armour", "Helmet", "Boots"]


def test_his_own_weapon_replaces_the_copy_you_pay_for():
    mine = _option("Maul", "Two Hand Mace", 40.0)
    build = FakeBuild({None: 50.0, "RARE MAUL": 49.0}, mine=mine)
    assert squire_gear.copy_of_yours(build) is mine and build.spent() == 40.0
    g = _gear(build, {}, {"Weapon 1": _option("Maul", "Two Hand Mace", 3.0, raw="RARE MAUL", rare=True)})
    assert squire_gear.gear_left(g, "Weapon 1") == 100.0  # (the copy's money is his weapon's to spend)
    assert squire_gear.round_(g, math.inf) and build.spent() == 3.0  # (1 less damage, 37 divine saved)
    sceptre = FakeBuild({}, mine=_option("Sceptre", "Sceptre", 40.0))
    assert squire_gear.copy_of_yours(sceptre) is None


def test_a_copy_of_your_weapon_the_money_doesnt_cover_makes_way(data):
    """(A67-610: your owned weapon at 300 with a budget of 100. A copy costs 300, so he gets the best one the money covers.)"""
    build = FakeBuild({None: 50.0, "RARE MAUL": 20.0}, mine=_option("Maul", "Two Hand Mace", 300.0))
    build.score = 50.0
    g = _gear(build, {}, {"Weapon 1": _option("Maul", "Two Hand Mace", 3.0, raw="RARE MAUL", rare=True)})
    g.lam, g.settle = 0.0, lambda: setattr(build, "score", 20.0)  # (less than the copy's 50, which nobody can pay)
    assert squire_gear.round_(g, math.inf) and build.squire_gear["Weapon 1"].name == "Squire's Maul" and build.spent() == 3.0

    def armed(price):
        build = FakeBuild({}, skills=("Whirl",), mine=_option("Maul", "Two Hand Mace", price))
        g = _gear(build, {})
        g.ctx.data, g.ctx._base_ok = data, lambda base: not base.get("hidden")
        g.ctx.gems = {"Whirl": {"weaponTypes": ["Staff", "One Hand Mace"]}}
        gems = SimpleNamespace(build=build, ctx=g.ctx, budget_left=lambda: 100.0, usage_stats=dict)
        return squire_gear.arm(gems, "Summon Squire", math.inf), build.squire_gear.get("Weapon 1")

    assert armed(60.0) == (False, None)  # (a copy he can pay for)
    done, plain = armed(300.0)
    assert done and plain.price == 0.0 and plain.type in ("Staff", "One Hand Mace")


def test_what_you_say_he_wears_is_free_and_kept():
    read = SimpleNamespace(slot="Gloves", name="My Mitts", base="Mitts", type="Gloves", sub_type=None, text="MITTS", unique=False,
                           level=1, rarity="RARE")
    build = FakeBuild({"MITTS": 1.0, "BEST GLOVES": 99.0})
    g = _gear(build, {"Gloves": [_option("Best Gloves", price=1.0, unique=True)]}, squire_owned=[read])
    squire_gear.setup(g)
    squire_gear.round_(g, math.inf)
    worn = build.squire_gear["Gloves"]
    assert (worn.name, worn.price, worn.confidence) == ("My Mitts", 0.0, "owned") and "Gloves" not in g.built


def test_he_never_stands_there_with_empty_hands(data):
    """(a pasted build without his gear: scored 0 until his gear round came, so a start made around him lost at once)"""
    def bare(mine=None, owned=()):
        build = FakeBuild({}, skills=("Whirl",), mine=mine)
        g = _gear(build, {}, squire_owned=owned)
        g.ctx.data, g.ctx._base_ok = data, lambda base: not base.get("hidden")
        g.ctx.gems = {"Whirl": {"weaponTypes": ["Staff", "One Hand Mace"]}}
        g.ctx.bases_by_name = {b["name"]: b for b in data.bases}
        squire_gear.setup(g)
        return g, build.squire_gear.get("Weapon 1")

    _, worn = bare(mine=_option("Chronal Sceptre", "Sceptre", 40.0))
    assert worn.type in ("Staff", "One Hand Mace") and worn.price == 0.0 and worn.level <= 89
    assert bare(mine=_option("Maul", "Two Hand Mace", 40.0))[1] is None  # (he holds a copy of yours)
    shield = SimpleNamespace(slot="Weapon 2", name="My Wall", base="Wall", type="Shield", sub_type=None, text="WALL", unique=False,
                             level=1, rarity="RARE")
    g, worn = bare(owned=[shield])
    assert worn.type == "One Hand Mace"  # (you say he wears a shield: no two-hander beside it, here or in the search)
    offered = squire_gear.options_for(g, "Weapon 1")
    assert offered and not any(squire_gear.two_handed(g.ctx, o) for o in offered)


def test_his_gear_comes_first_by_his_share_of_the_damage(monkeypatch):
    """(POE2T38419: behind your own slots, on the same clock, an ordinary search never reached it)"""
    from builder.search import gear as gear_module

    if not rules10.on():
        pytest.skip("1.0 rules only")
    build = FakeBuild({})
    g = _gear(build, {})
    rows = [{"name": "Summon Squire", "dps": 900.0, "count": 1}, {"name": "Best Ignite DPS", "source": "Summon Squire", "dps": 60.0,
                                                                  "count": 1}, {"name": "Shield Skill", "dps": 40.0, "count": 1}]
    build.call = lambda method, **args: {"SkillDPS": rows}
    assert squire_gear.first_share(g) == pytest.approx(0.5 * 0.96)
    now, given = 1000.0, []
    monkeypatch.setattr(gear_module.clock, "now", lambda: now)
    monkeypatch.setattr(squire_gear, "round_", lambda gear, deadline: given.append(deadline) or True)
    assert g.squire_gear_round(1100.0, first=True) and given == [pytest.approx(1048.0)]
    rows[:2] = []
    assert not g.squire_gear_round(1100.0, first=True) and len(given) == 1  # (he deals nothing: your slots first, his after)
    assert g.squire_gear_round(1100.0) and given[-1] == 1100.0
    assert squire_gear.first_share(_gear(FakeBuild({}, skills=()), {})) == 0.0


def test_the_finish_never_goes_without_his_gear(monkeypatch):
    """(POE2T38420: a crowded 10-minute run finished without one gear round, his slots never looked at)"""
    if not rules10.on():
        pytest.skip("1.0 rules only")
    build = FakeBuild({}, mine=_option("Maul", "Two Hand Mace"))
    g = _gear(build, {})
    build.call = lambda method, **args: {"SkillDPS": [{"name": "Summon Squire", "dps": 80.0, "count": 1},
                                                      {"name": "Other", "dps": 20.0, "count": 1}]}
    given = []
    monkeypatch.setattr(squire_gear.clock, "now", lambda: 1000.0)
    monkeypatch.setattr(g, "squire_gear_round", given.append, raising=False)
    assert squire_gear.finish(g, lambda end: end) == 0.0 and given == [pytest.approx(1000.0 + 150.0 * 0.8)]
    squire_gear.finish(g, lambda end: min(end, 990.0))  # (past the run's hard end: the least form still runs)
    assert given[-1] == pytest.approx(1000.0 + 90.0 * 0.8)
    squire_gear.judged(build).update({"Weapon 1", "Body Armour", "Helmet", "Boots", "Gloves"})  # (a two-hander: no shield)
    assert squire_gear.finish(g, lambda end: end) is None and len(given) == 2
    assert squire_gear.finish(_gear(FakeBuild({}, skills=()), {}), lambda end: end) is None


def test_the_finish_measures_his_share_again_with_a_real_weapon(monkeypatch):
    """(POE2T38421: half the damage with a plain staff, 95% with a real one; his time was the plain staff's)"""
    if not rules10.on():
        pytest.skip("1.0 rules only")
    build, now, share, given = FakeBuild({}, mine=_option("Maul", "Two Hand Mace")), [1000.0], [0.5], []
    g = _gear(build, {})
    build.call = lambda method, **args: {"SkillDPS": [{"name": "Summon Squire", "dps": share[0], "count": 1},
                                                      {"name": "Other", "dps": 1 - share[0], "count": 1}]}
    monkeypatch.setattr(squire_gear.clock, "now", lambda: now[0])

    def round_to(end):
        given.append(end)
        now[0], share[0] = end, 0.95

    monkeypatch.setattr(g, "squire_gear_round", round_to, raising=False)
    assert squire_gear.finish(g, lambda end: end) == pytest.approx(150.0 * 0.95)
    assert given == [pytest.approx(1075.0), pytest.approx(1142.5)]  # (one clock: the second round gets what is left of it)


def test_a_visit_cut_short_still_compares_the_rare_it_built(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(squire_gear.clock, "now", lambda: now[0])
    build = FakeBuild({"RARE MAUL": 50.0, "BEST MAUL": 99.0})
    g = _gear(build, {"Weapon 1": [_option("Best Maul", "Two Hand Mace", 1.0, unique=True)]})

    def built(slot, deadline):
        now[0] = deadline + 1.0
        return _option("Maul", "Two Hand Mace", 3.0, raw="RARE MAUL", rare=True)

    g._build_rare = built
    assert squire_gear.round_(g, 10.0) and build.squire_gear["Weapon 1"].raw == "RARE MAUL"
    assert not squire_gear.judged(build) and "Weapon 1" not in g._squire_tried  # (looked at again next time, uniques too)


def test_a_continue_puts_back_what_the_earlier_result_gave_him():
    build = FakeBuild({"OLD MAUL": 5.0, "RARE MAUL": 50.0})
    result = {"squire_gear": {"Weapon 1": {"name": "Squire's Maul", "base": "Maul", "type": "Two Hand Mace", "raw": "OLD MAUL",
                                           "price": 2.0, "confidence": "estimate", "rare": True, "level": 60},
                              "Gloves": {"name": "No text", "base": "Mitts"}}}
    items = schema.origin_squire(result)
    assert list(items) == ["Weapon 1"]
    assert schema.origin_squire({"squire_gear": {"Weapon 1": {"raw": "X", "copy_of_yours": True}}}) == {}
    g = _gear(build, {}, {"Weapon 1": _option("Maul", "Two Hand Mace", 3.0, raw="RARE MAUL", rare=True)},
              origin=SimpleNamespace(squire_items=items))
    squire_gear.setup(g)
    assert build.squire_gear["Weapon 1"].price == 2.0 and "kept from your earlier result" in build.squire_gear["Weapon 1"].confidence
    squire_gear.round_(g, math.inf)
    assert build.squire_gear["Weapon 1"].raw == "RARE MAUL"  # (his to replace: only your own items are locked)


def test_without_a_squire_his_items_come_off():
    build = FakeBuild({}, skills=())
    build.squire_gear["Gloves"] = _option("Mitts")
    assert not squire_gear.round_(_gear(build, {}), math.inf) and build.squire_gear == {}


def test_his_weapon_is_one_the_most_of_his_skills_can_use():
    gems = {"A": {"weaponTypes": ["Two Hand Mace", "One Hand Mace"]}, "B": {"weaponTypes": ["Two Hand Mace", "Talisman"]},
            "Cry": {"weaponTypes": []}}
    assert squire_gear.weapon_types(["A", "B", "Cry"], gems) == {"Two Hand Mace"}
    assert "Staff" in squire_gear.weapon_types(["Cry"], gems)


def test_a_bare_squire_gets_a_plain_weapon_before_his_skills_are_judged(data):
    if not rules10.on():
        pytest.skip("1.0 rules only")
    build = FakeBuild({}, skills=())
    build._groups = [{"index": 1, "enabled": True, "gems": [{"name": "Summon Squire", "support": False, "enabled": True}]}]
    gems = {"Whirl": {"name": "Whirl", "weaponTypes": ["Staff"], "skillTypes": ["Attack", "Melee"], "support": False},
            "Smash": {"name": "Smash", "weaponTypes": ["Two Hand Mace"], "skillTypes": ["Attack", "Melee"], "support": False}}
    build.gem_deltas = lambda cases: [(9.0 if c["gem"] == "Whirl" else 4.0, {}) for c in cases]
    ctx = SimpleNamespace(data=data, gems=gems, level=90, _base_ok=lambda base: not base.get("hidden"))
    rounds = SimpleNamespace(build=build, ctx=ctx, budget_left=lambda: 0.0, usage_stats=lambda: None,
                             _offered=lambda name, left, usage: True)
    assert squire_gear.arm(rounds, "Summon Squire", math.inf)
    worn = build.squire_gear["Weapon 1"]
    assert (worn.type, worn.sub_type, worn.price) == ("Staff", "Warstaff", 0.0) and worn.level <= 89
    assert not squire_gear.arm(rounds, "Summon Squire", math.inf)  # (he has one now)
    assert not squire_gear.arm(rounds, "Keeper of the Flame", math.inf)


# The result ------------------------------------------------------------------------------------------------------------

def test_the_result_shows_his_gear_his_skills_and_where_to_put_them(data):
    build = FakeBuild({})
    build.squire_gear = {"Weapon 1": ItemOption("Squire's Blacksmith Maul", "Blacksmith Maul", "Two Hand Mace", None, MAUL, False,
                                                3.0, "estimate", 60, rare=True)}
    squire_gear.judged(build).update({"Weapon 1", "Gloves"})
    shown = squire_gear.describe(build, data)["Weapon 1"]
    assert shown["raw"] == MAUL and shown["card"] and shown["level"] == 60 and "copy_of_yours" not in shown
    panel = squire_gear.panel(build, BuildRequest())
    assert panel["skills"] == ["Boneshatter"] and "Skills Panel" in panel["where"] and panel["note"] is None
    assert panel["free_slots"] == ["Gloves"] and "Weapon 1" not in panel["untried"] and panel["pasted"] is None
    assert "Boots" in panel["untried"]  # (never looked at: no "nothing there adds damage")
    seeded = BuildRequest(seed_code=codes.encode(_xml("Summon Squire", "Boneshatter")))
    assert "its own number was too low" in squire_gear.panel(build, seeded)["pasted"]
    build.squire_gear = {}
    assert "gear is missing" in squire_gear.panel(build, seeded)["note"]
    build.squire_gear = {"Weapon 1": ItemOption("Maul", "Maul", "Two Hand Mace", None, "MAUL", False, 0.0, "found", 60)}
    assert "within what your budget leaves" in squire_gear.panel(build, BuildRequest())["note"]
    squire_gear.judged(build).clear()
    assert "no time left" in squire_gear.panel(build, BuildRequest())["note"]
    build.squire_gear = {}
    assert "found no gear" in squire_gear.panel(build, BuildRequest())["note"]
    assert squire_gear.panel(FakeBuild({}, skills=()), BuildRequest()) is None


def test_the_copy_of_your_weapon_is_shown_as_one():
    build = FakeBuild({}, mine=_option("Maul", "Two Hand Mace", 40.0))
    shown = squire_gear.describe(build)
    assert shown["Weapon 1"]["copy_of_yours"] and shown["Weapon 1"]["price"] == 40.0
    note = squire_gear.panel(build, BuildRequest())["note"]  # (he isn't empty-handed: no "too low" there)
    assert "second copy" in note and "too low" not in note


def test_his_items_are_on_the_shopping_list_and_in_the_total(data):
    from builder.report.shopping import shopping_list

    build = FakeBuild({})
    build.squire_gear = {"Weapon 1": ItemOption("Squire's Blacksmith Maul", "Blacksmith Maul", "Two Hand Mace", None, MAUL, False,
                                                3.0, "estimate", 60, rare=True),
                         "Gloves": ItemOption("My Mitts", "Stocky Mitts", "Gloves", None, "x", False, 0.0, "owned", 1, rare=True)}
    shop = shopping_list({"gear": {}, "squire_gear": squire_gear.describe(build), "request": {}}, data, {})
    rows = {i["slot"]: i for i in shop["items"]}
    assert rows["Squire's Weapon 1"]["wearer"] == "squire" and shop["total"] == pytest.approx(3.0)
    assert rows["Squire's Gloves"]["owned"] and rows["Squire's Gloves"]["note"].startswith("Your Squire's")


def test_his_gloves_are_searched_right_after_his_weapon():
    """(POE2T38423: a 600 s Optimize ran out of time before them, and they add 40 to 50%; the item panel keeps the game's order)"""
    from builder.request.squire_items import SLOTS

    assert squire_gear.ROUND_SLOTS[:2] == ("Weapon 1", "Gloves") and set(squire_gear.ROUND_SLOTS) == set(SLOTS)
