"""MECHR65 for TRAIN191 on real PoB (boots an engine): Attack Speed changes nothing about a skill whose text says "This Skill's Attack
Speed cannot be modified" (AUDIT109 A67-553 and A67-557; POE2T37180 before: a main Perfect Draw 1,955 / 2,905 / 3,883 DPS at
+0 / 50 / 100%; POE2T37266 after: 1,223.1 at all three)."""
from __future__ import annotations

import pytest
from test_mechr62_engine import dps, engine, rest  # noqa: F401  (the engine fixture)

from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

MODS = ("+300 to Dexterity\n+300 to Intelligence\n+300 to Strength\n+3000 to maximum Mana\n2000% increased Mana Regeneration Rate\n"
        "20000 Life Regeneration per second\n")
# (TRAIN193) Perfect Draw's own line, "Increases to Attack Speed apply to Critical Damage Bonus" (MISSING3 U19), makes its Critical
# Hits stronger with Attack Speed: without Critical Hits, Attack Speed must still change nothing
NO_CRITS = {"Perfect Draw": "Never deal Critical Hits\n"}


@pytest.mark.parametrize("skill, stat_set, own", [("Perfect Draw", 2, 1.5), ("Supercharged Slam", None, 0.85), ("Stampede", None, None)])
def test_attack_speed_changes_nothing(engine, skill, stat_set, own):  # noqa: F811
    payload = make_payload(BuildRequest(main_skill=skill))
    search = Search(engine, None, payload, enumerate_skeletons(Context(payload), [skill])[0][0].as_dict(), 0, full=True)
    search.setup(quests=False)
    build = search.build
    clean, got = build.snapshot(), []
    for more in ("", "100% increased Attack Speed"):
        build.restore(clean)
        build.call("setConfig", vars={"customMods": MODS + NO_CRITS.get(skill, "") + more}, fields=[])
        group = build.groups()[0]["index"]
        if stat_set:
            build.call("setGroup", index=group, mainActiveSkill=1, statSet=stat_set)
        rest(search)
        rate = build.call("useRates", indices=[group], actives=[1])["rates"][0]["castRate"]
        action = build.call("stats", fields=["ActionSpeedMod"])["ActionSpeedMod"]
        got.append((dps(search), rate, action))
    print(skill, got)
    assert got[0][0] > 0 and got[1][0] == pytest.approx(got[0][0], rel=0.002)
    if own:  # (its own attack time, slower only by a Slow on you)
        assert got[1][1] == pytest.approx(min(got[1][2], 1.0) / own, rel=1e-3)
