"""POBAFIX3 on real PoB (rank 940): The Black Doubt sacrifices only the Mana left after the build's skills
(recovery.BLACK_DOUBT's note), and the floors read its Life off (objective.NEGATED_BOX_LINES' note); the headline DPS
doesn't move. Prints the floors before / after."""
from __future__ import annotations

import faulthandler

import pytest

DOUBT = "\n".join(["Rarity: UNIQUE", "The Black Doubt", "Hexer's Robe", "Implicits: 0", "80% increased Energy Shield",
                   "+20 to Intelligence", "+15% to Cold Resistance", "Damage over Time bypasses your Energy Shield",
                   "While not on Full Life, Sacrifice 10% of maximum Mana per Second to Recover that much Life"])
CAP_FIELDS = ("ManaSacrificeCapped", "LifeSacrificeCapped")


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_the_black_doubt_on_real_pob(engine):
    from builder.request.schema import BuildRequest
    from builder.search import objective as objective_mod
    from builder.search.context import Context, ItemOption, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark", floors={"recovery": 1.0}))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.equip("Body Armour", ItemOption(name="The Black Doubt", base="Hexer's Robe", type="Body Armour",
                                          sub_type=None, raw=DOUBT, unique=True, price=0.0, confidence="found", level=1))
    for _ in range(3):
        search.settle()
    texts = [line["text"] for line in build.call("sourceLines")["lines"]]
    assert any("Sacrifice 10% of maximum Mana" in t for t in texts)
    full_box = build.call("getConfig")["input"].get("conditionFullLife")
    live = dict(build.stats)
    headline = build.objective.dps(live)
    print("LIVE conditionFullLife", full_box, "share", search.conditions.uptimes.get("conditionFullLife"),
          "caps", {f: live.get(f) for f in CAP_FIELDS}, "DPS", round(headline, 1))

    # the state that holds the sacrifice: off Full Life
    build.set_config({"conditionFullLife": False})
    search.assumptions.apply()
    off = dict(build.stats)
    raw = build.call("stats", fields=["Mana", "ManaRegenRecovery", "ManaDegen", "LifeRegenRecovery", "LifeRecovery",
                                      "ManaPerSecondCost"])
    print("OFF PoB", raw, "caps", {f: off.get(f) for f in CAP_FIELDS})
    uncapped = {**off, **{f: 0.0 for f in CAP_FIELDS}}
    before, after = objective_mod.sustain(uncapped), objective_mod.sustain(off)
    print("OFF Mana sustain before (PoB's uncapped drain)", before, "after (skills paid first)", after)
    print("OFF recovery floor before", objective_mod.with_boss_recovery(dict(uncapped))["BossRecoveryPercent"],
          "after", objective_mod.with_boss_recovery(dict(off))["BossRecoveryPercent"])
    drain = 0.10 * float(raw["Mana"])
    assert float(raw["ManaDegen"]) == pytest.approx(drain, rel=0.02)  # PoB's drain: 10% of maximum Mana
    assert float(off.get("ManaSacrificeCapped") or 0.0) >= 0.0
    if float(off.get("ManaSacrificeCapped") or 0.0) > 0:
        assert float(off["LifeSacrificeCapped"]) < 0 and after[0] >= before[0]

    # back on: no sacrifice in PoB, none here, the headline unchanged
    build.set_config({"conditionFullLife": full_box})
    search.assumptions.apply()
    back = dict(build.stats)
    if full_box:
        assert float(back.get("ManaSacrificeCapped") or 0.0) == 0.0
    assert build.objective.dps(back) == pytest.approx(headline, rel=1e-6)

    # the floors: each at its worst, the Black Doubt's Life not counted (old: the whole state with the larger weight)
    search.weigh_uptimes()
    deltas = build.objective.floor_deltas
    new = {label: round(amount, 4) for label, amount, _ in build.objective.deficits(back)}
    states = [build.objective._deficits(back)] + [
        build.objective._deficits({**back, **{k: objective_mod.number(back.get(k)) + d for k, d in s.items()}})
        for s in deltas]
    old = {label: round(amount, 4) for label, amount, _ in max(states, key=build.objective._weight)}
    print("FLOORS states", len(deltas), "old", old, "new", new)
    for label, amount in old.items():
        assert new.get(label, 0.0) >= amount - 1e-9  # each floor at least as short as the old whole-state reading
