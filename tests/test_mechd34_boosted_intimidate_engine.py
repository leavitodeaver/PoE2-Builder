"""(MECHD34) real PoB: "Boosted Skills have a 50% chance to Intimidate on hit" on a Boneshatter build with no Ancestral
or Runic boost Intimidates nothing (before: every hit rolled it); the evidence pass reads PoB's boost uptimes."""
import pytest

from builder.search import conditions
from tests.test_gem41 import engine  # noqa: F401

LINE = "Boosted Skills have a 50% chance to Intimidate on hit"
AMULET = chr(10).join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0", LINE])


def test_the_boosted_intimidate_line_needs_boosted_uses(engine):  # noqa: F811
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("equip", slot="Amulet", raw=AMULET, fields=[])
    texts = [e["text"] for e in build.call("sourceLines")["lines"]]
    pob = build.call("stats", fields=list(conditions.BOOSTED_FIELDS) + ["Speed", "HitChance"])
    share = conditions.boosted_share(pob, getattr(build, "kalguur_boosted", None), "Boneshatter")
    stats = {**pob, "_main_types": {"Attack", "Melee", "Slam"}, "_boosted_share": share}
    got = conditions._debuff_source(LINE, "conditionEnemyIntimidated", texts, stats)
    plain = conditions._debuff_source("Your Skills have a 50% chance to Intimidate on hit", "conditionEnemyIntimidated",
                                      texts, stats)
    print("PROBE line in sourceLines:", LINE in texts, "| pob", pob, "| share", share, "| got", got, "| every hit", plain)
    assert LINE in texts
    assert share[0] == 0.0 and got == (0.0, share[1])
    assert plain[0] > 0.5  # (what every hit rolling it gave: the overcount removed)
