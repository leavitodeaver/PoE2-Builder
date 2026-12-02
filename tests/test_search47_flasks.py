"""SEARCH47: every flask drunk for its damage is a button in the search's cap (THE USER, 27 Nov ~10:45: "if there are
any [other flasks], they should count toward the number of buttons as well"), from MECH-C's flasks.damage_flasks_of
rows, not Melting Maelstrom alone."""
from types import SimpleNamespace

from builder.search.gems import Gems, damage_flask_buttons
from builder.search.inner import Search

MAELSTROM_MOD = {"kind": "Derived", "name": "Maelstrom", "fn": "maelstrom", "value": 120000, "args": {}}
WARRIOR_ROW = {"slot": "Flask 1", "name": "Blood of the Warrior", "dps": None, "why": ["Rage"]}
MAELSTROM_ROW = {"slot": "Flask 2", "name": "Melting Maelstrom", "dps": None, "why": ["Chaos damage"]}


def test_a_listed_flask_is_a_button_unless_measured_at_no_damage():
    assert damage_flask_buttons(None, [WARRIOR_ROW]) == ["Flask: Blood of the Warrior"]  # (not measured: counted)
    assert damage_flask_buttons(None, [{**WARRIOR_ROW, "dps": 900.0}]) == ["Flask: Blood of the Warrior"]
    assert damage_flask_buttons(None, [{**WARRIOR_ROW, "dps": 0.0}]) == []  # (measured: adds nothing)
    assert damage_flask_buttons(None, [{**WARRIOR_ROW, "name": ""}]) == [] and damage_flask_buttons(None, None) == []


def test_maelstrom_stays_decided_by_its_own_derived_input():
    # (2b75b: damage_flasks_of lists Maelstrom unmeasured while its pulses are 0, no Mana spent: no button)
    assert damage_flask_buttons([{**MAELSTROM_MOD, "value": 0}], [MAELSTROM_ROW]) == []
    assert damage_flask_buttons([MAELSTROM_MOD], [MAELSTROM_ROW]) == ["Flask: Melting Maelstrom"]  # (once)
    # (no derived input at all: the row decides, as MECHC71's rule)
    assert damage_flask_buttons([], [MAELSTROM_ROW]) == ["Flask: Melting Maelstrom"]
    assert damage_flask_buttons([MAELSTROM_MOD], [WARRIOR_ROW]) == ["Flask: Melting Maelstrom", "Flask: Blood of the Warrior"]


def test_gems_reads_the_rows_the_search_hands_over():
    stub = SimpleNamespace(assumptions=SimpleNamespace(mods=[MAELSTROM_MOD]), damage_flask_rows=lambda: [WARRIOR_ROW])
    assert Gems.damage_flask_names(stub) == ["Flask: Melting Maelstrom", "Flask: Blood of the Warrior"]
    alone = SimpleNamespace(assumptions=SimpleNamespace(mods=[MAELSTROM_MOD]), damage_flask_rows=None)
    assert Gems.damage_flask_names(alone) == ["Flask: Melting Maelstrom"]  # (a Gems without a search: as before)


def test_a_search_with_no_equipment_lists_no_damage_flask():
    assert Search.damage_flask_rows(SimpleNamespace(build=SimpleNamespace())) == []


WARRIOR_RAW = ("Rarity: UNIQUE\nBlood of the Warrior\nGargantuan Life Flask\n90% less Life Recovered\n"
               "Gain 4 Rage when Hit by an Enemy during effect\nNo Inherent loss of Rage during effect")


def test_over_the_cap_the_search_may_switch_a_listed_damage_flask_off():
    """A cap of 1 with Spark and Blood of the Warrior (MECHC71's list, no derived input): its slot off is the way out."""
    from builder.search import gear as gear_mod
    from builder.search import inner

    build = SimpleNamespace(equipped={"Flask 1": SimpleNamespace(raw=WARRIOR_RAW)}, score=1.0,
                            groups=lambda: [], objective=SimpleNamespace(score=lambda s: 1.0), stats={},
                            ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=1)))
    build.call = lambda method, **kw: {"active": {"Flask 1": not getattr(build, gear_mod.CAPPED_FLASKS, None)}}
    g = object.__new__(gear_mod.Gear)
    g.build, g.sync_flasks = build, lambda: None
    assert g.damage_flask_slots() == []  # (not a Maelstrom: before SEARCH47 the cap had no way to drop it)
    search = object.__new__(inner.Search)
    search.build, search.gear, search.settle = build, g, lambda: None
    search.assumptions = SimpleNamespace(mods=[])

    def rows():
        off = (getattr(build, gear_mod.CAPPED_FLASKS, None) or {}).get("Flask 1")
        return [] if off else [WARRIOR_ROW]
    search.gems = SimpleNamespace(damage_flask_rows=rows,
                                  buttons=lambda: ["Spark"] + damage_flask_buttons(None, rows()))
    assert search.fit_buttons() is True
    assert getattr(build, gear_mod.CAPPED_FLASKS) == {"Flask 1": WARRIOR_RAW}
    assert search.gems.buttons() == ["Spark"]


def test_a_published_row_measured_at_no_dps_is_free_in_the_result_count():
    # (MECHC73's damage_flasks_of rows carry "dps", which constraints.damage_flask_button didn't read: settled)
    from builder.request.constraints import damage_flask_button

    assert damage_flask_button({**WARRIOR_ROW, "dps": 0.0}) is None
    assert damage_flask_button({**WARRIOR_ROW, "dps": 900.0}) == "Flask: Blood of the Warrior"
    assert damage_flask_button(WARRIOR_ROW) == "Flask: Blood of the Warrior"  # (unmeasured: counted)
    assert damage_flask_button({**WARRIOR_ROW, "damage": 0}) is None and damage_flask_button("Flask: X") == "Flask: X"


def test_an_own_line_damage_flask_always_counts_as_a_button():
    # (MECHC86 / SEARCH55; THE USER 29 Nov ~08:45, LANE_RULES "OWN-LINE DAMAGE FLASKS ALWAYS COUNT AS BUTTONS": 2b75e's
    # delivered 0238, Ice Nova, picked Blood of the Warrior, whose Rage adds nothing to a spell: measured 0, it was free)
    warrior = {"slot": "Flask 1", "name": "Blood of the Warrior", "dps": 0.0, "why": ["Rage"], "own": True}
    assert damage_flask_buttons(None, [warrior]) == ["Flask: Blood of the Warrior"]
    assert damage_flask_buttons(None, [{**warrior, "counts": False}]) == ["Flask: Blood of the Warrior"]  # (recovery: still)
    assert damage_flask_buttons(None, [{**warrior, "own": False}]) == []  # (a build-line flask measured at 0: free, as before)
    own_maelstrom = {**MAELSTROM_ROW, "dps": 0.0, "own": True}
    assert damage_flask_buttons([{**MAELSTROM_MOD, "value": 0}], [own_maelstrom]) == ["Flask: Melting Maelstrom"]
