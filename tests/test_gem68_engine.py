"""GEM68: Molten Fissure Aftershocks read from real PoB (Assumptions.molten_aftershock): Volcanic Fissure as the main
skill, Earthquake pressed beside it at a chosen rate, each press Aftershocking the Fissures under the boss."""

from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest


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


def test_volcanic_fissure_with_a_pressed_earthquake_adds_aftershocks(engine):
    from builder.search import models
    from builder.search.assumptions import Assumptions
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Volcanic Fissure", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Volcanic Fissure"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    build = search.build
    main = Assumptions(build).main_skill()
    assert main == "Volcanic Fissure", main
    texts = [e["text"] for e in build.call("sourceLines")["lines"]]
    mods, notes = Assumptions(build).molten_aftershock(main, texts)
    print("no other Slam:", notes)
    assert mods == [] and notes and notes[0]["value"] == "0"
    build.call("setGroup", gems=[{"name": "Earthquake"}], main=False, fullDPS=False, fields=["Speed"])
    setattr(build.objective, models.PRESS_CHOICES, {"Earthquake": 1.0})
    mods, notes = Assumptions(build).molten_aftershock(main, texts)
    print("Earthquake pressed 1/s:", notes)
    added = models.added_total(mods)
    hit = build.call("stats", fields=["AverageDamage"])["AverageDamage"]
    assert added > 0 and notes[0]["entry"] == models.MOLTEN_ENTRY
    # 1 slam a second x the Fissures under the boss (at most the Limit, 8 casts, each with Volcanic Fissure's 2 native
    # branches under a melee boss: GEM71, R94-3's headline counts a cast's Fissure + branches as one Limit entry) x one
    # Fissure hit
    assert added <= 8.0 * 3.0 * hit * 1.0001


def test_gelid_palms_ice_bursts_count_at_the_unarmed_hits_rate(engine):
    """Gelid Palm: PoB works out the Ice Burst's hit but scores it 0 (Persistent, as Crackling Palm's bolts). Killing
    Palm unarmed with Hollow Palm Technique hits with Unarmed Melee damage, so the bursts count at min(its hits a
    second, 10) x the Ice Burst's average damage (assumptions.gelid_palm)."""
    from builder.search import assumptions
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Killing Palm", ascendancies=["Invoker"]))
    skeleton = enumerate_skeletons(Context(payload), ["Killing Palm"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    assert assumptions.gelid_palm(build) == (0.0, [])  # (no Gelid Palm)
    for slot in ("Weapon 1", "Weapon 2"):
        build.call("equip", slot=slot, fields=[])
    build.call("allocate", add=[64601], remove=[], attribute=1, fields=[])  # Hollow Palm Technique
    build.call("addSkillGroup", text="Gelid Palm 20/0 1")
    stats = build.call("stats", fields=["Speed", "HitChance", "LedgerUnarmedMelee"])
    assert stats["LedgerUnarmedMelee"] == 1
    dps, notes = assumptions.gelid_palm(build)
    rate = min(stats["Speed"] * stats["HitChance"] / 100, 10.0)
    print("GELID", dps, rate, notes)
    assert dps > 0 and "bursts/s" in notes[0]["basis"]


def test_cataclysm_allocated_on_the_tree_makes_the_fissures_aftershock_by_themselves(engine):
    """MECHR67: the 1.0 notable Cataclysm (node 54603), with no other Slam in the build."""
    from builder.search import models
    from builder.search.assumptions import Assumptions
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Volcanic Fissure", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Volcanic Fissure"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    build = search.build

    def read():
        texts = [e["text"] for e in build.call("sourceLines")["lines"]]
        mods, notes = Assumptions(build).molten_aftershock("Volcanic Fissure", texts)
        return texts, (models.added_total(mods) if mods else 0.0), notes[0]
    texts, before, _ = read()
    assert before == 0 and not models.cataclysm_every(texts)
    build.call("allocate", add=[54603])
    texts, after, note = read()
    print("Cataclysm:", note)
    if not models.cataclysm_every(texts):
        pytest.skip("the tree in force has no Cataclysm notable (the 0.5 tree)")
    hit = build.call("stats", fields=["AverageDamage"])["AverageDamage"]
    speed = build.call("stats", fields=["Speed"])["Speed"]
    assert 0 < after <= speed * 3 * 3 * hit * 1.0001  # (12 s: at most 3 each; a use lays at most 3 with its extras)
