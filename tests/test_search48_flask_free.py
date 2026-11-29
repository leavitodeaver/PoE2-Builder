"""SEARCH48: a flask drunk anyway for its recovery is free in the button cap, even when its drink turns on a damage line
(THE USER, 29 Nov ~05:05, card "Free if needed anyway"); it counts only when drunk for the damage line."""
from types import SimpleNamespace

from builder.search import flasks
from builder.search import objective
from builder.search.gems import damage_flask_buttons, drunk_for_build_lines, flask_recovery_need
from builder.search.inner import Search

LINE_ROW = {"slot": "Flask 2", "name": "Ultimate Mana Flask", "dps": 5000.0,
            "why": ["turns on '20% increased Spell Damage during any Flask Effect'"]}
RAGE_ROW = {"slot": "Flask 1", "name": "Blood of the Warrior", "dps": None, "why": ["Rage"]}


def mana(cost: float, regen: float, flask: float) -> dict:
    return {"ManaPerSecondCost": cost, "ManaRegenRecovery": regen, flasks.RECOVERY_FIELDS["Mana"]: flask}


def test_a_flask_paying_the_costs_is_needed_and_one_that_doesnt_is_not():
    # (100 Mana a second of costs: regen 30 + the flask 50 with it; 30% without it: the pool runs down, so it's drunk)
    why = flask_recovery_need(mana(100, 30, 50), mana(100, 30, 0))
    assert why and "Mana costs" in why and "30% without" in why
    assert flask_recovery_need(mana(100, 120, 50), mana(100, 120, 0)) is None  # (regen alone pays every cost)
    assert flask_recovery_need(mana(0, 30, 50), mana(0, 30, 0)) is None  # (no costs, no recovery floor: not needed)
    assert flask_recovery_need(mana(100, 30, 0), mana(100, 30, 0)) is None  # (it recovers nothing: drunk for damage)


def test_the_recovery_floor_decides_only_when_the_request_sets_one(monkeypatch):
    monkeypatch.setattr(objective, "boss_recovery", lambda stats, rows=True: {"share": stats["_share"]})
    on, off = {"_share": 0.9}, {"_share": 0.4}
    assert flask_recovery_need(on, off, None) is None
    assert "recovery floor" in flask_recovery_need(on, off, 50.0)
    assert flask_recovery_need(on, off, 30.0) is None  # (met without it too)


def test_a_free_row_is_no_button_and_only_build_lines_can_be_free():
    assert damage_flask_buttons(None, [LINE_ROW]) == ["Flask: Ultimate Mana Flask"]
    assert damage_flask_buttons(None, [{**LINE_ROW, "counts": False}]) == []
    assert drunk_for_build_lines(LINE_ROW) and not drunk_for_build_lines(RAGE_ROW)
    assert not drunk_for_build_lines({**LINE_ROW, "why": [*LINE_ROW["why"], "Rage"]}) and not drunk_for_build_lines({})


def search_stub(rows: list[dict], on: dict, off_pob: dict, floor=None, cap=4):
    calls = []

    def call(method, **kwargs):
        calls.append((method, kwargs))
        return {"results": [off_pob]}

    option = SimpleNamespace(raw="Ultimate Mana Flask\n...", name="Ultimate Mana Flask")
    build = SimpleNamespace(equipped={"Flask 1": option, "Flask 2": option}, stats=on, call=call,
                            ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=cap, floors=SimpleNamespace(recovery=floor))))
    stub = SimpleNamespace(build=build)
    stub.flask_recovery_need = lambda slot: Search.flask_recovery_need(stub, slot)
    return stub, calls


def test_the_search_marks_a_needed_row_free_from_one_cached_what_if(monkeypatch):
    rows = [LINE_ROW, RAGE_ROW]
    monkeypatch.setattr(flasks, "damage_flasks_of", lambda search: [dict(r) for r in rows])
    # (PoB's Mana regeneration with the slot off; the search's own flask rate is taken off too)
    stub, calls = search_stub(rows, mana(100, 30, 50), {"ManaRegenRecovery": 30})
    out = Search.damage_flask_rows(stub)
    assert out[0]["counts"] is False and "Mana costs" in out[0]["free"]
    assert "counts" not in out[1]  # (its own damage line: still a button)
    assert damage_flask_buttons(None, out) == ["Flask: Blood of the Warrior"]
    Search.damage_flask_rows(stub)
    assert [c for c in calls if c[0] == "itemDeltas"] == calls[:1] and len(calls) == 1  # (cached on the same stats)
    assert calls[0][1]["cases"] == [{"slot": "Flask 2", "raw": "Ultimate Mana Flask\n...", "active": False}]


def test_a_flask_the_costs_dont_need_stays_a_button(monkeypatch):
    monkeypatch.setattr(flasks, "damage_flasks_of", lambda search: [dict(LINE_ROW)])
    stub, _ = search_stub([LINE_ROW], mana(100, 120, 50), {"ManaRegenRecovery": 120})
    assert "counts" not in Search.damage_flask_rows(stub)[0]


def test_no_button_cap_reads_nothing_and_marks_nothing(monkeypatch):
    monkeypatch.setattr(flasks, "damage_flasks_of", lambda search: [dict(LINE_ROW)])
    stub, calls = search_stub([LINE_ROW], mana(100, 30, 50), {"ManaRegenRecovery": 30}, cap=None)
    assert Search.damage_flask_rows(stub) == [LINE_ROW] and calls == []


def test_maelstrom_and_blood_of_the_warrior_always_count_even_when_needed_for_recovery(monkeypatch):
    # (THE USER, 29 Nov ~08:45: they ALWAYS count as a button whenever picked; their recovery is an ancillary effect)
    maelstrom = {"slot": "Flask 2", "name": "Melting Maelstrom", "dps": 9000.0,
                 "why": ["deals Chaos damage to enemies near you (its own line)"]}
    warrior = {"slot": "Flask 1", "name": "Blood of the Warrior", "dps": 4000.0,
               "why": ["Rage when hit during its effect (1% more Attack damage per Rage)"]}
    # (even listed with a build line alone, by name)
    lined = [{**row, "why": LINE_ROW["why"]} for row in (maelstrom, warrior)]
    for row in (maelstrom, warrior, *lined):
        assert not drunk_for_build_lines(row)
    rows = [maelstrom, *lined[1:]]
    monkeypatch.setattr(flasks, "damage_flasks_of", lambda search: [dict(r) for r in rows])
    # (costs that their recovery pays: a plain flask would be free here)
    stub, calls = search_stub(rows, {**mana(100, 30, 50), "LifePerSecondCost": 100, "LifeRegenRecovery": 30,
                                     flasks.RECOVERY_FIELDS["Life"]: 50}, {"ManaRegenRecovery": 30, "LifeRegenRecovery": 30})
    out = Search.damage_flask_rows(stub)
    assert all("counts" not in row for row in out) and calls == []
    assert damage_flask_buttons(None, out) == ["Flask: Melting Maelstrom", "Flask: Blood of the Warrior"]
