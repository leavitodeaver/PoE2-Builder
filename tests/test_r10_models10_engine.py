"""R10 MODEL10 through a real PoB engine: the totem reading's TotemLife and the crit-only Armour Break's CritChance are
PoB's real fields. Boots one PoB engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

LINE = "50% reduced Slowing Potency of Debuffs on You while you have a Totem"


@pytest.fixture(scope="module")
def engine():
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


def _build(engine, main: str):
    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    return search.build


def test_totem_slowing_potency_on_a_real_totem_main_and_not_on_a_plain_main(engine):
    from builder.search import assumptions, conditions

    totem = _build(engine, "Shockwave Totem")
    texts, how = assumptions.charm_slow_texts(totem, [LINE])
    print("PROBE MODEL10 totem", texts, how, flush=True)
    assert texts == ["50% reduced Slowing Potency of Debuffs on You"]
    plain = _build(engine, "Boneshatter")
    texts, how = assumptions.charm_slow_texts(plain, [LINE])
    print("PROBE MODEL10 plain", texts, how, flush=True)
    assert texts == [] and "UNDERCOUNT" in how
    stats = plain.call("stats", fields=["CritChance"])
    crit = float(stats.get("CritChance") or 0)
    scale, why = conditions.break_amount_scale(["Critical Hits Break 25% increased Armour"], stats)
    print("PROBE MODEL10 crit break", crit, scale, why, flush=True)
    assert crit > 0 and scale == pytest.approx(1 + 0.25 * min(crit, 100) / 100)


def test_the_bridge_publishes_impales_an_extracting_hit_takes(engine):
    from builder.search import models, r10_models10

    build = _build(engine, "Boneshatter")
    fields = ["LedgerImpaleExtract", "LedgerImpaleExtractEach"]
    before = build.call("stats", fields=fields)
    mods = r10_models10.impale_extra_mods(["15% Surpassing chance to extract an additional Impale",
                                           "25% Surpassing chance to extract an additional Impale"])
    build.call("setAssumptions", mods=mods, fields=[])
    after = build.call("stats", fields=fields)
    print("PROBE MODEL10 impale", before, after, flush=True)
    assert float(before["LedgerImpaleExtractEach"]) == pytest.approx(1.0)
    assert float(after["LedgerImpaleExtractEach"]) == pytest.approx(1.4)
    assert models.impale_parts({**after, "AverageHit": 1, "TotalDPS": 1})["extract"] == pytest.approx(
        1.4 * float(after["LedgerImpaleExtract"]))


def test_mana_flask_removals_read_the_real_builds_flask_uses(engine):
    from builder.search import assumptions, passive_models

    build = _build(engine, "Boneshatter")
    lines = ["Remove Ignite on you when you use a Mana Flask", "Remove Shock on you when you use a Mana Flask"]
    uses = passive_models.flask_uses(build)
    got = assumptions.ignite_removals(lambda: (0.0, ""), [], lines, lambda: passive_models.flask_uses(build))
    print("PROBE MODEL10 flask removals", uses, got, flush=True)
    mana = uses.get("Mana", (0.0, ""))[0]
    assert "Ignite" not in (got or {}) and got["Shock"][0] == pytest.approx(mana)  # (Ignite: MECHD34's reader)
    assert got["Shock"][1].startswith("your next Mana Flask")
