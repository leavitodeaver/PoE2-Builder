"""R10 MECH149 (MECH-A), real PoB."""
import pytest

from tests.test_mech93 import engine  # noqa: F401 (the module fixture)


def test_creeping_chills_grim_pillars_crystals_read_the_gems_own_count(engine, monkeypatch):  # noqa: F811
    """AUDIT66's sweep item 4: Creeping Chill's crystals a Grim Pillars cast = models.grim_pillars_made (MECHBB1's one
    count): 1.0's count at 20% quality is 5 + 2 = 7, not the table's flat 5. (E0: the live 1.0.1 data gives the 7 itself,
    and grim_pillars_made leaves it; 0.5's data gave 8 + 2 = 10, which it took to 7: test_r10_mechbb1.)"""
    from builder.request.schema import BuildRequest
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Grim Pillars"))
    skeleton = enumerate_skeletons(Context(payload), ["Grim Pillars"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    main = build.main_group()
    old = [{"name": g["name"], "level": g["level"], "quality": 20 if g["name"] == "Grim Pillars" else g["quality"]}
           for g in main["gems"] if g["name"] != "Creeping Chill"]
    build.set_group(index=main["index"], gems=[*old, {"name": "Creeping Chill", "level": 1, "quality": 0}])
    amulet = chr(10).join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                           "Gain a Power Charge every 2 seconds", "+4 to Maximum Power Charges"])
    build.call("equip", slot="Amulet", raw=amulet, fields=[])
    seen = []
    real = models.grim_pillars_made

    def spy(made):
        seen.append((made, real(made)))
        return seen[-1][1]

    monkeypatch.setattr(models, "grim_pillars_made", spy)
    search.conditions.evidence()
    print("PROBE grim pillars crystals", seen)
    assert seen, "the crystal count never read the gem"
    read, made = seen[-1]
    assert read == pytest.approx(7.0)  # (5 + quality 20 x 0.1)
    assert real(10.0) == pytest.approx(7.0)  # (0.5's count, still taken to 1.0's)
    assert made == pytest.approx(7.0)  # (1.0: 5 + the quality's 2)


def test_crystalline_shards_impales_reach_the_impale_reader(engine):  # noqa: F811
    """GEM74's hook (GEM70's crystal_impale_sources, defined but never called): a Frost Wall group with Crystalline
    Shards now gives the Impale reader its explosions' Impales (was 0, an UNDERCOUNT)."""
    from builder.request.schema import BuildRequest
    from builder.search.assumptions import impale
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Frost Wall", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Frost Wall"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    build.call("setGroup", gems=[{"name": "Frost Wall"}, {"name": "Crystalline Shards"}], main=True, fullDPS=True)
    main = next((s for s in search.assumptions.skills() if s.name == "Frost Wall"), None) \
        if hasattr(search.assumptions, "skills") else None
    own, other, _, notes = impale(build, main, [], search.assumptions.crystal_breakers)
    print("PROBE crystal impale", own, other, notes)
    # (the reader now sees the crystals' Impales: 0.13/s on POE2T14203; with no Attack hits to Extract them they are
    # worth 0, CLAUDE.md's "no source, 0": the hook is the source, the extraction the build's)
    import re
    basis = " ".join(n.get("basis", "") for n in notes)
    found = re.search(r"Ice Crystal explosions \(Crystalline Shards\) Impales ([0-9.]+)/s", basis)
    assert found and float(found.group(1)) > 0


def test_minion_pact_with_only_a_cold_living_lightning_gets_no_minion(engine):  # noqa: F811
    """COV80's bt3 (1.0): Minion Pact II on Frost Darts with Living Lightning II as the only minion source: PoB counts
    the +35% (Living Lightning's limit in MinionPresenceCount), but a cold skill makes no Living Lightning minion."""
    from builder.request.schema import BuildRequest
    from builder.search import assumptions as assumptions_mod, models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Frost Darts", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Frost Darts"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    build.call("setGroup", gems=[{"name": "Frost Darts"}, {"name": "Minion Pact II"}, {"name": "Living Lightning II"}],
               main=True, fullDPS=True)
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    names = [s.name for s in found]
    # (the skeleton's own Frost Darts group stays beside the new one: the main is the copy Minion Pact supports)
    main = next(s for s in found if s.name == "Frost Darts"
                and models.number(s.support_stats.get(models.MINION_PACT_STAT)) > 0)
    print("PROBE pact skills", names, main.group, main.support_stats.get(models.MINION_PACT_STAT))
    assert models.LIVING_LIGHTNING in names
    assert not any(s.summon for s in found if s.name != models.LIVING_LIGHTNING)
    supply = sum(models.number(n.get("minions_per_second")) for n in assumptions_mod.living_lightning(build)[1])
    stats = build.call("stats", fields=["Speed"])
    mods, notes = models.minion_pact_model(found, main, stats, supply)
    print("PROBE pact", supply, mods, notes)
    assert supply == 0 and mods and mods[0]["value"] == pytest.approx(100 * (1 / 1.35 - 1), rel=1e-3)
