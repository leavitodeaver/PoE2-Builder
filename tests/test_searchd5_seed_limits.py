"""SEARCHD5 (the manager, 29 Nov: real player imports read as breaking game limits, so the search threw them away;
POE2T6129 / 6130). A pasted character as the game runs it:
- weapon-set passives come in pairs that cost one normal point (PoB Build.lua 1029): example 15 (19 on each set) isn't 19
  over, and its passives aren't trimmed;
- a gem whose attribute requirement the character doesn't meet can't be used: example 19's Sniper's Mark (157 Dex on a
  62-Dex Oracle) is switched off, not read as the whole build breaking the Dex limit;
- Persistent skills over the Spirit aren't all on in the game (the exports carry no toggle state; RESEARCH53): the search
  switches off the ones that don't fit, by score, never the main skill's group;
- no more skill groups on than the build's skill slots (the ones that add least, by score, are switched off);
- a skill the build can't pay for is switched off (example 7's The Stars Answer, 10,000 Mana), but not where the pool pays
  no cost (example 15's Pyromantic Pact)."""

from __future__ import annotations

import faulthandler
from pathlib import Path

import pytest

from builder.request.schema import BuildRequest
from builder.search.context import make_payload

CODES = Path(__file__).parent / "fixtures" / "codes"
NO_FLOORS = {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}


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


def seeded(engine, fixture: str, level: int, class_name: str, ascendancy: str):
    from builder.search.inner import Search, seed_task

    code = (CODES / fixture).read_text().strip()
    payload = make_payload(BuildRequest(level=level, class_name=class_name, ascendancies=[ascendancy], main_skill=None,
                                        seed_code=code, floors=NO_FLOORS))
    found = seed_task(engine, None, payload)
    search = Search(engine, None, payload, found["skeleton"], 0)
    search.setup_seed(quests=False)
    stats = search.build.call("stats", fields=["Spirit", "SpiritUnreserved", "Dex", "ReqDex", "Int", "ReqInt"])
    deficits = [d[0] for d in search.build.objective.deficits(search.build.stats)]
    slots = search.build.call("stats", fields=["LedgerGemGroupsPoB", "LedgerSkillSlots"])
    print(fixture, found["notes"], search.seed_notes, stats, deficits, slots)
    # no more skill groups on than the build has skill slots, as PoB counts them (POE2T6137 / 6139 delivered 10 of 9;
    # SEARCHD6: the bridge's one count, LedgerGemGroupsPoB, the objective's too)
    assert slots["LedgerGemGroupsPoB"] <= slots["LedgerSkillSlots"]
    return found, search, stats, deficits


def test_weapon_set_pairs_cost_one_point_and_a_legal_tree_is_not_trimmed(engine, monkeypatch):
    from builder.pob import codes

    from builder import rules10

    monkeypatch.setenv("POE2_OLD_CODES", "0")  # (U278: else this old code's passives are joined anew and 38 make room: another build)
    engine.call("loadXml", xml=codes.decode((CODES / "example15_comet_three_meta_groups.txt").read_text().strip()))
    budget = engine.call("pointBudget")
    if rules10.on():
        # (TRAIN171, the manager 06:15; TREE1 f5007b28d, 1.0.0 line 1514: every jewel radius 30% smaller) From Nothing's
        # Small radius no longer reaches Brain Storm, Chakra of Elements, Brain Freeze and Tempered Mind, which PoB then
        # leaves unallocated: 119 against 122 (POE2T16457-16460). TREE1 to confirm.
        # (GGG6: 98 + the 24 quest points, 1.0's as 0.5's, engine/bridge.lua BRIDGE_QUEST.pointRewards)
        assert budget["used"] == 119 and budget["passives"] == 122
    else:
        assert budget["used"] - budget["passives"] == 1  # (142 nodes, 19 pairs: 123 against 122; one extra point)
    found, search, _, deficits = seeded(engine, "example15_comet_three_meta_groups.txt", 99, "Witch", "Infernalist")
    assert not any("over a level" in n for n in search.seed_notes)
    # (the one point over is the request's own extra passive point: default 1 since TRAIN 159, SEARCH47)
    assert not any("passive point(s) beyond" in n for n in found["notes"])
    assert "Int requirement" not in deficits and "Passive points over the level's budget" not in deficits
    # Pyromantic Pact pays no Mana: its The Stars Answer isn't switched off for its cost (TRAIN171: 0.5 only; under 1.0
    # the Pact is reworked and its no-Mana line reads nothing, MECHC103 a18840306 line 753, so the cost is the build's)
    assert rules10.on() or not any("can't pay its cost" in n for n in search.seed_notes)
    assert "Spirit" not in deficits


def test_an_unusable_gem_and_the_spirit_over_are_switched_off_not_read_as_a_broken_build(engine):
    _, search, stats, deficits = seeded(engine, "example19_entangle_oracle_spirit_over.txt", 99, "Druid", "Oracle")
    assert any("switched off Sniper's Mark (it needs 157 Dex" in n for n in search.seed_notes)
    assert stats["ReqDex"] <= stats["Dex"] and stats["SpiritUnreserved"] >= 0
    assert "Dex requirement" not in deficits and "Spirit" not in deficits
    assert any("Spirit than the build has" in n for n in search.seed_notes)
    main = search.build.main_group()
    assert main is not None and main["enabled"]


def test_a_skill_the_build_cant_pay_for_is_switched_off(engine):
    _, search, stats, deficits = seeded(engine, "example07_comet_cast_on_critical.txt", 98, "Sorceress", "Chronomancer")
    assert any("switched off The Stars Answer: the build can't pay its cost" in n for n in search.seed_notes)
    assert "Skill costs: not enough Mana" not in deficits and "Spirit" not in deficits
    assert stats["SpiritUnreserved"] >= 0
