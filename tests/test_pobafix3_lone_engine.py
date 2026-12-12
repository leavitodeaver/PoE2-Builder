"""POBAFIX3 on real PoB (POBA4C rank 960, RESEARCH105 R105-9): with "Your Aura Buffs do not affect Allies", PoB's
minion regeneration drops its own "Allies in your Presence" ExtraAura parse, and models.minion_regen adds nothing on
top (before: "of your Maximum Life" read N% x (your Life - the minion's) and "of their Maximum Life" N% of its Life)."""
from __future__ import annotations

from tests.test_gem41 import engine  # noqa: F401

YOUR = "Allies in your Presence Regenerate 2% of your Maximum Life per second"
THEIR = "Allies in your Presence Regenerate 3% of their Maximum Life per second"
LONE = "Your Aura Buffs do not affect Allies"


def _amulet(*lines: str) -> str:
    return "\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0", *lines])


def test_lone_warrior_keeps_the_ally_regeneration_off_minions(engine):
    from builder.request.schema import BuildRequest
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Raise Zombie 20/0 1")
    group = next(g for g in build.groups() if any(s["name"] == "Raise Zombie" for s in g["skills"]))

    def read(*lines: str) -> tuple[float, float]:
        build.call("equip", slot="Amulet", raw=_amulet(*lines), fields=[])
        rate = build.call("useRates", indices=[group["index"]])["rates"][0]
        return rate["minionLife"], rate["minionLifeRegen"]

    life, bare = read()
    _, with_line = read(YOUR)
    _, lone = read(YOUR, LONE)
    own = models.number(build.call("stats", fields=["Life"])["Life"])
    print("LONE WARRIOR minion regen: bare", bare, "with the ally line", with_line, "with Lone Warrior", lone,
          "minion Life", life, "your Life", own)
    assert with_line > bare  # PoB gives the line as the minion's own 2%
    assert lone == bare  # ...and drops it under the flag
    texts = [YOUR, THEIR, LONE]
    assert models.minion_regen(lone, life, own, texts)[0] == lone  # ours adds nothing on top
    assert models.minion_regen(with_line, life, own, [YOUR, THEIR])[0] > with_line  # (without the flag: as before)
