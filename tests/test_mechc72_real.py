"""MECHC72 (real PoB): Gem Studded's tie (engine/bridge.lua's MostNumerous conditions in the initEnv wrapper)."""
import pytest


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_gem_studded_gives_every_tied_colour(engine):
    """COV64 via the manager (27 Nov 19:55): "For each colour of Socketed Support Gem that is most numerous, gain: ...";
    PoB's elseif chain gave a Red / Blue tie Red alone. The colour lines (on a ring: PoB parses each on its MostNumerous
    condition) now both apply on a tie: Blue's 30% less cost with one Red and one Blue support."""
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("setAssumptions", mods=[], fields=[])
    lines = ["Blue: Skills have 30% less cost", "Red: Hits against you have no Critical Damage Bonus"]
    ring = chr(10).join(["Rarity: Rare", "Test Ring", "Ruby Ring", "Item Level: 82", "Implicits: 0", *lines])
    build.call("equip", slot="Ring 1", raw=ring, fields=[])
    main = next(g for g in build.groups() if g["main"])
    for g in build.groups():
        if g["index"] != main["index"]:
            build.call("setGroup", index=g["index"], enabled=False)
    skill = [dict(x, level=20) for x in main["gems"] if not x["support"]][:1]

    plain = chr(10).join(["Rarity: Rare", "Test Ring", "Ruby Ring", "Item Level: 82", "Implicits: 0"])

    def ratio(*supports: str) -> float:
        """ManaCost with the colour lines over without (the supports' own cost changes cancel)."""
        gems = skill + [{"name": n, "support": True, "level": 1, "quality": 0, "enabled": True} for n in supports]
        build.call("setGroup", index=main["index"], gems=gems)
        out = []
        for raw in (ring, plain):
            build.call("equip", slot="Ring 1", raw=raw, fields=[])
            out.append(float(build.call("stats", fields=["ManaCost"]).get("ManaCost") or 0))
        assert out[1] > 0
        return out[0] / out[1]

    red = ratio("Heft")  # Red the most numerous: no Blue line
    tie = ratio("Heft", "Brittle Armour")  # Red and Blue tied: both lines (PoB alone: Red only)
    blue = ratio("Brittle Armour")  # Blue alone
    print("PROBE Gem Studded ManaCost with / without the lines: red", red, "tie", tie, "blue", blue)
    assert red == pytest.approx(1.0, abs=0.02) and blue == pytest.approx(0.7, abs=0.03)
    assert tie == pytest.approx(0.7, abs=0.03)
