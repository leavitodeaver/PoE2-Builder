"""(MECHD34) real PoB: a Spark build against the Arbiter of Ash with "Remove Ignite on you when you use a Mana Flask" on
an amulet: the boss's Ignite on you is cut at the Mana Flask's uses (the row names it), the Ignite damage falls."""
from tests.test_pobafix3_doubt_engine import engine  # noqa: F401

LINE = "Remove Ignite on you when you use a Mana Flask"
AMULET = chr(10).join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0", LINE])
FLASK = chr(10).join(["Rarity: NORMAL", "Ultimate Mana Flask"])


def test_the_mana_flask_cuts_the_bosss_ignite(engine):  # noqa: F811
    from builder.request.schema import BuildRequest, Choices
    from builder.search import assumptions as assumptions_mod
    from builder.search.context import Context, ItemOption, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"], boss="Arbiter of Ash",
                                        require=Choices(skills=["Mana Tempest"])))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    print("PROBE equipped flasks", {k: getattr(v, "name", None) for k, v in build.equipped.items() if "Flask" in k})
    if build.equipped.get("Flask 2") is None:
        build.equip("Flask 2", ItemOption(name="Ultimate Mana Flask", base="Ultimate Mana Flask", type="Flask",
                                          sub_type="Mana", raw=FLASK, unique=False, price=0.0, confidence="found",
                                          level=1))
    search.assumptions.apply()
    before = next(n for n in search.assumptions.active if n["label"] == "The boss Ignites you*")
    ignite_before = build.added_stats().get("BossIgnitePerSecond", 0)
    build.call("equip", slot="Amulet", raw=AMULET, fields=[])
    search.assumptions.apply()
    after = next(n for n in search.assumptions.active if n["label"] == "The boss Ignites you*")
    ignite_after = build.added_stats().get("BossIgnitePerSecond", 0)
    uses = assumptions_mod.mana_flask_uses(build)
    print("PROBE uses", uses, "| before", before["value"], ignite_before, "| after", after["value"], ignite_after,
          "|", after["basis"][:400])
    assert uses > 0
    assert "removed by your next Mana Flask use" in after["basis"]
    assert 0 < ignite_after < ignite_before


def test_the_mana_flask_cuts_the_bosss_chill(engine):  # noqa: F811
    """(CLAIMS row 405, Deep Chalice) the same against Olroth's Cold hits: the Chill row names the removal."""
    from builder.request.schema import BuildRequest, Choices
    from builder.search.context import Context, ItemOption, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"],
                                        boss="Olroth, Origin of the Fall", require=Choices(skills=["Mana Tempest"])))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    if build.equipped.get("Flask 2") is None:
        build.equip("Flask 2", ItemOption(name="Ultimate Mana Flask", base="Ultimate Mana Flask", type="Flask",
                                          sub_type="Mana", raw=FLASK, unique=False, price=0.0, confidence="found",
                                          level=1))
    build.call("equip", slot="Amulet", raw=AMULET.replace("Ignite", "Chill"), fields=[])
    search.assumptions.apply()
    rows = [n for n in search.assumptions.active if n["label"] == "The boss Chills you*"]
    print("PROBE chill", [(n["value"], n["basis"][-260:]) for n in rows])
    assert rows and "removed by your next Mana Flask use" in rows[0]["basis"]
