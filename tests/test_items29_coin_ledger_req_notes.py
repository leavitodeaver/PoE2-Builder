"""ITEMS29 (18 Dec 2026): (1) Prospero's Coin lines pass through the ledger (coins.pob_lines, Build.set_coins), and the
Shaper of Storms coin's "Physical Damage from Hits also Contributes to Shock Chance" gets PoB's "Your Physical Damage can
Shock" (real PoB POE2T33740: the line unparsed, the stand-in PhysicalCanShock, ShockChance 0 -> read); (2) the result
says why an attribute requirement check passed (inner.req_override_notes / req_override_rows / with_req_override_facts,
constraints' "Attribute requirements" note)."""
from __future__ import annotations

from types import SimpleNamespace

from builder.ledger import translate, wrong
from builder.search import coins
from builder.search.state import Build

SHAPER = "Physical Damage from Hits also Contributes to Shock Chance"


def test_ledger_translates_the_can_shock_lines():
    found = translate(SHAPER)
    assert found and found[1] == ["Your Physical Damage can Shock"] and found[0].on_items
    found = translate("All Elemental Damage from Hits Contributes to Shock Chance")
    assert found and found[1] == ["Your Elemental Damage can Shock"]


def test_the_shaper_of_storms_coin_carries_the_line():
    mod = next(m for m in coins.pool() if m["id"] == "AssassinCoinShaperofStorms1")
    assert coins.rolled(mod, 0.5) == [SHAPER]


def test_pob_lines_adds_stand_ins_after_an_unread_line_and_corrects_a_wrong_one():
    assert coins.pob_lines([SHAPER], [False]) == [SHAPER, "Your Physical Damage can Shock"]
    # a line PoB reads is left alone when no `pob_wrong` entry corrects it
    assert coins.pob_lines([SHAPER], [True]) == [SHAPER]
    line = "Lightning damage from Hits Contributes to Electrocution Buildup"
    fixed = wrong(line)
    assert fixed and fixed[1]
    assert coins.pob_lines([line], [True]) == fixed[1].split("\n")
    # a `share:` stand-in can't ride custom text (bridge installLedgerShare reads item explicit lines only): kept as is
    share = "4% less Damage taken of each Elemental Damage Type per matching Adaptation"
    assert translate(share) and translate(share)[1][0].startswith("share:")
    assert coins.pob_lines([share], [False]) == [share]


def test_custom_text_uses_the_corrected_lines():
    chosen = [{"mod": {"id": "a"}, "lines": [SHAPER], "pob_lines": [SHAPER, "Your Physical Damage can Shock"]},
              {"mod": {"id": "b"}, "lines": ["10% increased Damage"]}]
    assert coins.custom_text(chosen) == f"{SHAPER}\nYour Physical Damage can Shock\n10% increased Damage"


def test_set_coins_asks_pob_which_lines_it_reads_once_and_sends_the_corrected_text():
    calls = []

    def call(method, **kwargs):
        calls.append((method, kwargs))
        if method == "parseLines":
            return {"results": [{"line": l, "supported": l != SHAPER} for l in kwargs["lines"]]}
        return {}

    build = Build.__new__(Build)
    build.call = call
    build._committed = lambda result: 1.0
    build.objective = SimpleNamespace(fields=[])
    coin = {"mod": {"id": "AssassinCoinShaperofStorms1"}, "lines": [SHAPER]}
    build.set_coins([coin])
    build.set_coins([coin])
    assert [m for m, _ in calls].count("parseLines") == 1
    sent = [k["vars"]["customMods"] for m, k in calls if m == "setConfig"]
    assert sent == [f"{SHAPER}\nYour Physical Damage can Shock"] * 2
    assert build.coins[0]["pob_lines"] == [SHAPER, "Your Physical Damage can Shock"]


def test_req_override_notes_rows_and_facts():
    from builder.search import inner

    build = SimpleNamespace(req_overrides={"ReqStr": (489.0, 157.0)},
                            req_override_notes=["Ignore Strength Requirements of main hand Weapon: Str 489 -> 157"])
    notes = inner.req_override_notes(build)
    assert notes[0] == "requirement lowered by lines PoB doesn't read: Str 489 -> 157"
    assert notes[1].startswith("Ignore Strength")
    rows = inner.req_override_rows(build)
    assert rows and rows[0]["label"] == "Attribute requirements lowered" and "489 -> 157" in rows[0]["value"]
    facts = inner.with_req_override_facts({"stats": {"Str": 160.0, "ReqStr": 489.0}, "warnings": []}, build)
    assert facts["stats"]["ReqStr"] == 157.0 and facts[inner.REQ_NOTES_FACT] == notes
    assert "_req_overrides" not in facts["stats"]
    # PoB's number moved since the override was computed: PoB's stands (objective.with_req_overrides)
    moved = inner.with_req_override_facts({"stats": {"Str": 160.0, "ReqStr": 500.0}}, build)
    assert moved["stats"]["ReqStr"] == 500.0
    none = SimpleNamespace(req_overrides={}, req_override_notes=[])
    assert inner.req_override_notes(none) == [] and inner.req_override_rows(none) == []
    assert inner.with_req_override_facts({"stats": {"ReqStr": 1.0}}, none)["stats"] == {"ReqStr": 1.0}


def test_the_attribute_check_carries_the_note():
    from builder.data import GameData

    data = GameData()
    from builder.request.constraints import compile_request
    from builder.request.schema import BuildRequest

    compiled = compile_request(BuildRequest(main_skill="Boneshatter"), data)
    facts = {"stats": {"Str": 160.0, "Dex": 0.0, "Int": 0.0, "ReqStr": 157.0, "ReqDex": 0.0, "ReqInt": 0.0},
             "warnings": [], "reqOverrideNotes": ["requirement lowered by lines PoB doesn't read: Str 489 -> 157"]}
    found = None
    for check in compiled.checks:
        try:
            result = check(facts)
        except Exception:  # noqa: BLE001 (the other checks need fields this fake doesn't carry)
            continue
        if result.label == "Attribute requirements":
            found = result
    assert found is not None and found.ok and "489 -> 157" in found.note
    plain = dict(facts, reqOverrideNotes=[])
    assert next(r for c in compiled.checks for r in [_try(c, plain)] if r and r.label == "Attribute requirements").note == ""


def _try(check, facts):
    try:
        return check(facts)
    except Exception:  # noqa: BLE001
        return None
