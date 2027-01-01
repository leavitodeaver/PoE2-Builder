"""MECHB74: the default boss's gate without a pause (AUDIT42 A42-1), the King's maze refill labelled (A42-2)."""
from dataclasses import replace

import pytest

from builder.search import bosses, models


def test_the_default_boss_keeps_its_gate_and_bars_but_gives_no_pause_at_it():
    """A42-1 (THE USER's 12 Nov rule: the default boss takes each stat at its worst for the player): the worst case keeps
    the Arbiter of Ash's 55% gate, its burst-past-the-gate loss and its 1.45 bars, but its transition is 0 s, so nothing
    refills at it; the Arbiter of Ash himself keeps his ~9 s."""
    worst, ash = bosses.gates(bosses.WORST), bosses.gates("Arbiter of Ash")
    assert worst[0].seconds == 0.0 and ash[0].seconds == 9.0
    assert worst[0].share == ash[0].share and worst[0].bar == pytest.approx(1 / 1.45)
    assert bosses.gate_overshoot(worst[0], 5.0) == pytest.approx(bosses.OVERSHOOT_BAR / 1.45)
    assert bosses.transitions(bosses.WORST)[0][0] == 0.0 and "A42-1" in bosses.transitions(bosses.WORST)[0][1]
    # the phases' pace: no refill at a 0 s gate, so the same as the no-refill row
    phases = [(0.52, worst[0].seconds), (0.69, None)]
    assert models.phase_pace(370.5, 2092.1, 1175.0, 1.659, phases, 370.5)[0] == pytest.approx(
        models.phase_pace(370.5, 2092.1, 1175.0, 1.659, [(0.52, None), (0.69, None)], 370.5)[0])
    assert models.phase_pace(370.5, 2092.1, 1175.0, 1.659, [(0.52, 9.0), (0.69, None)], 370.5)[0] > \
        models.phase_pace(370.5, 2092.1, 1175.0, 1.659, phases, 370.5)[0]


def test_the_kings_maze_refill_is_labelled_an_upper_side():
    """A42-2 (patch 0.5.3: the King's followers in the maze "aim to kill you as you try to escape"): the 38 s maze keeps
    its regeneration refill, labelled LOW-MEDIUM and an upper side, the no-refill reading its row."""
    king = bosses.gates("The King in the Mists")[0]
    assert king.seconds == 38.0
    assert "0.5.3" in king.confidence and "upper side" in king.confidence and "no-refill" in king.confidence
    assert "few kills, mostly running" in king.confidence and "R70-13" in king.confidence  # (MECHB75)


def test_archon_on_revive_holds_per_minion_with_its_recovery():
    """R70-4: a minion revived every P s holds the 5 s Archon on one revive in ceil((5 + 20) / P), at most its time
    alive; the share is of its time alive."""
    assert models.archon_on_revive_share(5, 30, 28) == pytest.approx(5 / 28)  # (every revive: 30 s >= 25 s)
    assert models.archon_on_revive_share(5, 10, 8) == pytest.approx(5 / (3 * 8))  # (every third revive)
    assert models.archon_on_revive_share(5, 3, 1) == pytest.approx(1 / (7 * 1))  # (dies before the 5 s are up)
    assert models.archon_on_revive_share(5, 10, 0) == 0.0 and models.archon_on_revive_share(0, 10, 8) == 0.0


def test_lord_of_the_squall_gives_spell_minions_archon_at_their_revives_and_attackers_nothing(monkeypatch):
    """R70-4: only the build's own minion deaths make them revive (none: 0, noted); an Elemental Spell minion gets 25%
    more Damage at its Archon share, a non-Elemental Spell minion loses its damage at that share, an attacker nothing."""
    monkeypatch.setattr(models, "PACT_FULL", False)  # (U437: a Pact Kills none now; here it is the killer, as before)
    text = ["Grant Elemental Archon to your Minions for 5 seconds when they Revive"]
    spells = {"spell": True, "elemental": True}
    mage = models.Skill("Skeletal Storm Mage", group=2, summon={"limit": 2, "duration": 0, "persistent": True,
                                                                "undead": True, "spellTypes": spells})
    cleric = models.Skill("Skeletal Cleric", group=4, summon={"limit": 1, "duration": 0, "persistent": True,
                                                              "undead": True, "spellTypes": {"spell": True}})
    warrior = models.Skill("Skeletal Warrior", group=3, summon={"limit": 3, "duration": 0, "persistent": True,
                                                                "undead": True, "spellTypes": {"spell": False}})
    main = models.Skill("Spark", group=1, spell=True)
    stats = {"Speed": 2.0, "Life": 2000, "_minion_lives": {"Skeletal Storm Mage": 1500, "Skeletal Cleric": 1500,
                                                         "Skeletal Warrior": 1500}}
    assert models.lord_squall_model(["+10 to Strength"], [mage, main], main, stats) == ([], [])
    mods, notes = models.lord_squall_model(text, [mage, warrior, main], main, stats)
    assert mods == [] and notes[0]["value"] == "0.0% of their time alive"
    pact = replace(main, support_stats={models.MINION_PACT_STAT: 100})  # (Minion Pact: the main skill kills them)
    skills = [mage, cleric, warrior, pact]
    deaths, _ = models.minion_deaths(skills, pact, {**stats, "_skills": skills})
    revive = models.shared_wait_at(6, deaths, models.revive_seconds([mage, cleric, warrior])[0])  # (MECHR60: one timer)
    period = 6 / deaths
    share = models.archon_on_revive_share(5, period, period - revive)
    mods, notes = models.lord_squall_model(text, skills, pact, stats)
    assert deaths > 0 and share > 0
    assert mods == [{**models.line("Minions deal 1% more Damage", 25 * share, skill="Skeletal Storm Mage"), "group": 2},
                    {**models.line("Minions deal 1% less Damage", 100 * share, skill="Skeletal Cleric"), "group": 4}]
    assert "Skeletal Warrior: its minions attack" in notes[0]["basis"]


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
    engine = PobEngine()
    yield engine
    engine.close()
    if enabled:
        faulthandler.enable()


def test_the_bridge_tells_spell_minions_from_attackers_and_pob_reads_the_archon_lines(engine):
    """R70-4: activeSkills' summon carries its minion's counted skill's types (a Spell, Elemental): the Storm Mage casts
    Lightning Spells, the Arsonist's Explosive Demise is an Attack since 0.3.0 (R70-4); the model's lines move only
    that minion skill's DPS in PoB."""
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Fireball", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    for name in ("Skeletal Storm Mage", "Skeletal Arsonist"):  # (the gems; activeSkills names their Minion skills)
        build.call("setGroup", gems=[{"name": name, "support": False, "level": 20, "quality": 0, "enabled": True}])
    summons = {s["name"]: s.get("summon") or {} for s in build.call("activeSkills")["skills"]}
    assert summons[models.STORM_MAGE].get("spellTypes") == {"spell": True, "melee": False, "elemental": True}, summons
    assert (summons[models.ARSONIST].get("spellTypes") or {}).get("spell") is False, summons
    index = next(g["index"] for g in build.groups() if any(s["name"] == models.STORM_MAGE for s in g["skills"]))

    def mage_dps():  # (the minion's own DPS, PoB's minion CombinedDPS for the group: bridge.minionTypes)
        return float((build.call("minionTypes", index=index).get("types") or [{}])[0].get("CombinedDPS") or 0)
    before = mage_dps()
    build.call("setAssumptions", mods=[models.line("Minions deal 1% more Damage", 10.0, skill=models.STORM_MAGE)],
               fields=[])
    more = mage_dps()
    build.call("setAssumptions", mods=[models.line("Minions deal 1% less Damage", 50.0, skill=models.STORM_MAGE)],
               fields=[])
    less = mage_dps()
    # (POE2T9152 / 9161: x1.1002 and x0.5012, the minion's ailment parts not exactly linear in its damage)
    assert before > 0 and more == pytest.approx(before * 1.1, rel=5e-3) and less == pytest.approx(before * 0.5, rel=5e-3)


def test_bond_of_the_wolf_gives_companions_onslaught_from_their_share_of_the_add_kills():
    """COV63's gap (8 builds): "Companions have 50% chance to gain Onslaught on Kill": up = 1 - exp(-0.5 x kills x 4 s),
    the kills the preset's adds at the Companions' share of the damage; no adds (the default worst case): 0; a union with
    the Onslaught already counted."""
    import math

    bond = "Companions have 50% chance to gain Onslaught on Kill"
    wolf = [("Wolf", 1.0)]
    mods, notes = models.companion_runes_model([bond], 0.0, "no Mark", 0.0, wolf, 100.0, None, (0.2, 0.5, "test"))
    up = 1 - math.exp(-0.5 * 0.2 * 0.5 * 4)
    assert mods == [models.line("Companions have 1% increased Skill Speed", 20 * up)] and notes[0]["value"] == round(up, 3)
    assert "every add killed by a Companion: up" in notes[0]["basis"]
    mods, notes = models.companion_runes_model([bond], 0.0, "no Mark", 0.0, wolf, 100.0, None, (0.0, 0.0, "no adds"))
    assert mods == [] and "no adds to kill" in notes[0]["basis"]
    half, _ = models.companion_runes_model([bond], 0.0, "no Mark", 0.5, wolf, 100.0, None, (0.2, 0.5, "test"))
    assert half[0]["scale"] == pytest.approx(20 * up * 0.5, rel=1e-4)
    both, _ = models.companion_runes_model([bond, "Companions gain Onslaught for 4 seconds on Hitting your Marked targets"],
                                           0.5, "test", 0.0, wolf, 100.0, None, (0.2, 0.5, "test"))
    assert both[1]["scale"] == pytest.approx(20 * 0.5 * (1 - up), rel=1e-4)  # (the Marked line unions with the kills' Onslaught)
    assert models.companion_runes_model([bond], 0.0, "x", 0.0, [("Wolf", 0.0)], 100.0, None, (0.2, 0.5, "t"))[0] == []


def test_the_guided_meteoric_shrine_drops_one_flat_meteor_on_the_boss_every_2_5_s():
    """R70-5: a meteor's Fire hit by the character level from the game files' effectiveness (~25,236 at 90, 41,129 at
    100), not scaled by the player's modifiers, at the boss's Fire resistance, one per 2.5 s, as a fixed added source."""
    assert models.meteor_hit(90) == pytest.approx(25_236, rel=2e-4) and models.meteor_hit(100) == pytest.approx(
        41_129, rel=2e-4)
    assert models.meteor_hit(1) * 0.8 == pytest.approx(62, abs=0.5) and models.meteor_hit(1) * 1.2 == pytest.approx(93, abs=0.5)
    mods, notes = models.guided_meteor_model(["Grants effect of Guided Meteoric Shrine"], 90, 30.0)
    dps = models.meteor_hit(90) * 0.7 / 2.5
    assert mods == [models.added_input("GuidedMeteor", dps)] and models.added_total(mods) == pytest.approx(dps, rel=1e-4)
    assert "R70-5" in notes[0]["basis"] and notes[0]["confidence"] == "LOW"
    assert models.guided_meteor_model(["Grants effect of Guided Tempest Shrine"], 90, 30.0) == ([], [])
