"""The six 1.0 nodes on existing ascendancies (R10 NEWD2; RESEARCH103 R103-4, poe2db's datamined cards; 1.0.0 lines
747, 754-756, 784-786): virtual nodes the tool applies (builder/preview/new_nodes.py), a point each."""

from __future__ import annotations

import faulthandler
from types import SimpleNamespace

import pytest

from builder.data import GameData
from builder.preview import new_nodes as nn
from builder.request.schema import BuildRequest, Choices


class _Build:
    def __init__(self, ascendancy="Infernalist", passives=("Loyal Hellhound",), taken=(), fire=0.0, chaos=0.0):
        self.class_ascendancy = ascendancy
        self.new_nodes = list(taken)
        self._facts = {"ascendClassName": ascendancy, "passives": [{"name": p} for p in passives]}
        self._config = {"input": {"enemyFireResist": fire, "enemyChaosResist": chaos}}

    def call(self, method, **_):
        return {"facts": self._facts, "getConfig": self._config}[method]


def test_points_and_gating(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    build = _Build(taken=("Loyal Pack", "Order of the Keepers"))
    assert nn.taken(build, "Infernalist") == ["Loyal Pack"] and nn.points(build, "Infernalist") == 1
    assert nn.points(build, "Witch") == 0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert nn.points(build, "Infernalist") == 0  # (1.0 content only)


def test_the_hound_command_is_pressed_only_when_it_beats_the_main():
    presses, gain = nn.hound_presses(3, 2000.0, 1000.0)
    assert presses == pytest.approx(3 / 10) and gain == pytest.approx(1000.0)  # (A80-15: one shared timer; MECHR60: its cap)
    assert nn.hound_presses(3, 2000.0, 3000.0)[0] == 0  # (the main deals more in the press's second)
    assert nn.hound_presses(0, 2000.0, 0.0) == (0.0, 0.0)


def test_the_model_reads_the_builds_hounds_and_keeper(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    main, stats = SimpleNamespace(name="Fireball"), {"TotalDPS": 500.0}
    boom = (1632 + 2447) / 2 * 0.5  # (50% Fire resistance)
    mods, notes, added = nn.new_nodes_model(_Build(fire=50), main, stats)
    assert added == pytest.approx(boom / nn.HOUND_REVIVE)  # (Loyal Hellhound alone: one hound; RECHECK2: 8 s, the 1.0 Reviving keyword)
    assert any(m.get("playerTime") for m in mods)
    assert any("Loyal Pack" in n["basis"] for n in notes if "not taken" == n["value"])
    _, _, added3 = nn.new_nodes_model(_Build(fire=50, taken=("Loyal Pack",)), main, stats)
    assert added3 == pytest.approx(3 * boom / 10)  # (RECHECK2B A80-15, MECHR60: one timer, back 8 s after the last press)
    assert nn.new_nodes_model(_Build(passives=()), main, stats)[2] == 0  # (no Loyal Hellhound: no hound)
    witch = _Build(ascendancy="Blood Mage", passives=())
    assert nn.new_nodes_model(_Build(ascendancy="Titan"), main, stats) == ([], [], 0.0)
    assert nn.new_nodes_model(witch, main, stats)[2] == 0
    chayula = _Build(ascendancy="Acolyte of Chayula", passives=(), taken=("Shared Teachings",), chaos=0)
    _, notes, added = nn.new_nodes_model(chayula, main, stats)
    assert added == 0 and any(n["label"].startswith("Shared Teachings") and n["value"] == 0 for n in notes)
    chayula.new_nodes.append("Order of the Keepers")
    _, notes, added = nn.new_nodes_model(chayula, main, stats)
    assert added == pytest.approx((531 + 797) / 2 / 8.0)  # (one use a Keeper revival: 8 s, the 1.0 Reviving keyword, RECHECK2)
    assert any(n["label"].startswith("Order of the Keepers") and n["value"] == 0 for n in notes)  # (a GAP row)


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_an_infernalist_takes_loyal_pack_for_a_point_on_real_pob(engine, monkeypatch):
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons
    from builder.search.tree import ASCENDANCY_POINTS

    monkeypatch.delenv("POE2_RULES", raising=False)
    request = BuildRequest(main_skill="Fireball", class_name="Witch", ascendancies=["Infernalist"],
                           require=Choices(passives=["Loyal Hellhound"]))
    ctx = Context(make_payload(request))
    skeleton = enumerate_skeletons(ctx, ["Fireball"])[0][0]
    search = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.tree.ascendancy_round()
    facts = search.build.call("facts", fields=[])
    assert "Loyal Hellhound" in {p["name"] for p in facts["passives"]}
    spent = search.build.call("summary").get("ascendancyAllocated", 0)
    assert spent + nn.points(search.build, "Infernalist") <= ASCENDANCY_POINTS
    assert search.tree.ascendancy_points() == ASCENDANCY_POINTS - nn.points(search.build, "Infernalist")
    assert any("Infernal Hound: Command" in n.get("label", "") for n in search.assumptions.active)
    # forced: Loyal Pack held, its point left free by PoB's round
    search.build.new_nodes = ["Loyal Pack"]
    search.tree._ascendancy_round()
    assert search.build.call("summary").get("ascendancyAllocated", 0) <= ASCENDANCY_POINTS - 1


def test_herald_of_chayula_is_a_decay_source(monkeypatch):
    """NEWD3 job (4): Herald of Chayula's Decay per non-Herald Attack Hit (108 at L20: RECHECK2B A80-14), at the main skill's hits a second, a
    source for models.decay_on_target (build.decay_sources); a spell main or no node: none."""
    from builder.search import models

    monkeypatch.delenv("POE2_RULES", raising=False)
    # (RECHECK2B A80-14) the 1.0 files' resolved Decay a hit by level: 4 at L1, 58 at L15, 108 at L20 (the default)
    assert models.decay_from_hits("Herald of Chayula", 3.0) == pytest.approx(324.0)
    assert models.decay_from_hits("Herald of Chayula", 1.0, 1) == pytest.approx(4.0)
    assert models.decay_from_hits("Herald of Chayula", 1.0, 15) == pytest.approx(58.0)
    assert models.decay_from_hits("Herald of Chayula", 1.0, 20) == pytest.approx(108.0)
    # PoB's tree-granted level: the highest whose requirement the character meets (L20 from 90; 64 -> L15; unknown -> 20)
    assert models.granted_level_10(95) == 20 and models.granted_level_10(90) == 20 and models.granted_level_10(89) == 19
    assert models.granted_level_10(64) == 15 and models.granted_level_10(1) == 1 and models.granted_level_10(0) == 20
    assert models.decay_from_hits("Contagion", 3.0) == 0.0  # (a per-second source, not a per-hit one)
    stats = {"TotalDPS": 500.0, "Speed": 2.0, "HitChance": 90.0}
    build = _Build(ascendancy="Acolyte of Chayula", passives=(), taken=("Herald of the Dreamer",))
    _, notes, added = nn.new_nodes_model(build, SimpleNamespace(name="Quarterstaff Strike", attack=True), stats)
    assert build.decay_sources == [("Herald of Chayula", pytest.approx(108 * 2.0 * 0.9), 1.0)]
    # (R10 NEWD4, GGG tree 73854d1 node 34817: Dreamer's Wrath explodes on the Decayed boss, each Decay consumed once
    # at the 1.0 data's 1 Chaos (RECHECK2; poe2db L20: 13, a row); the fake has no groups: the Herald's own Decay only, 0% Chaos resistance)
    assert added == pytest.approx(nn.WRATH_PER_DECAY * 108 * 2.0 * 0.9)
    assert any(n["label"].startswith("Herald of Chayula: Decay") for n in notes)
    decay_row = next(n for n in notes if n["label"].startswith("Herald of Chayula: Decay"))
    assert "UNDERCOUNT" in decay_row["basis"] and "other attacks" in decay_row["basis"]  # (AUDIT70: side attacks)
    wrath = next(n for n in notes if n["label"].startswith("Herald of Chayula: Dreamer's Wrath"))
    assert "poe2db's L20 13 a Decay" in wrath["basis"] and "without Herald 0" in wrath["play"]
    resisted = _Build(ascendancy="Acolyte of Chayula", passives=(), taken=("Herald of the Dreamer",), chaos=50.0)
    assert nn.new_nodes_model(resisted, SimpleNamespace(name="Quarterstaff Strike", attack=True), stats)[2] == \
        pytest.approx(nn.WRATH_PER_DECAY * 108 * 1.8 * 0.5)
    # a level-64 character's granted Herald is level 15: 58 a hit
    low = _Build(ascendancy="Acolyte of Chayula", passives=(), taken=("Herald of the Dreamer",))
    low.ctx = SimpleNamespace(level=64)
    nn.new_nodes_model(low, SimpleNamespace(name="Quarterstaff Strike", attack=True), stats)
    assert low.decay_sources == [("Herald of Chayula", pytest.approx(58 * 1.8), 1.0)]
    share, _ = models.decay_on_target(build.decay_sources, 0.0)
    assert share == 1.0  # (the existing reader takes it: held all fight with no remover)
    nn.new_nodes_model(build, SimpleNamespace(name="Fireball", attack=False), stats)
    assert build.decay_sources == []
    nn.new_nodes_model(_Build(ascendancy="Titan"), SimpleNamespace(name="Fireball"), stats)


def test_the_hounds_burn_is_lost_while_no_hound_is_alive():
    """AUDIT69's OVERCOUNT (A67-71 (c)): the burn is off while every hound is dead (staggered presses); the press rate is
    the best of never / one hound kept alive / every revival."""
    assert nn.hound_burn_off(1, 1) == pytest.approx(1.0)  # (one hound pressed each revival: never alive)
    assert nn.hound_burn_off(3, 2) == 0.0  # (two of three pressed each cycle: one alive)
    # (RECHECK2B A80-15, MECHR60's cap) all three: two pressed 1 s apart (back at 9 s), the last held until then: none alive
    # for its own 8/3 s of 11.67 s
    assert nn.hound_burn_off(3, 3) == pytest.approx((8 / 3) / (9 + 8 / 3))
    # one hound, a 1,000 explosion, the main 0: pressing each revival loses a 200 DPS burn: 133 - 200 < 0: never press
    assert nn.hound_choice(1, 1000.0, 0.0, 200.0) == (0.0, 0.0, 0.0)
    # a weak burn (50): pressing wins (133 - 50)
    rate, off, net = nn.hound_choice(1, 1000.0, 0.0, 50.0)
    assert rate == pytest.approx(1 / nn.HOUND_REVIVE) and off == pytest.approx(1.0) and net == pytest.approx(1000 / nn.HOUND_REVIVE - 50)
    # three hounds, a strong burn: keep one alive (2 deaths a 1 + 8 = 9 s cycle, no burn lost)
    rate, off, net = nn.hound_choice(3, 1000.0, 0.0, 500.0)
    assert rate == pytest.approx(2 / 9) and off == 0.0 and net == pytest.approx(2000 / 9)
    # a middling burn: the last one held (257.1 - 100 x 0.23 = 234.3 beats 222.2 and all at once, 300 - 100 x 0.8)
    rate, off, net = nn.hound_choice(3, 1000.0, 0.0, 100.0)
    assert rate == pytest.approx(3 / (9 + 8 / 3)) and off == pytest.approx((8 / 3) / (9 + 8 / 3))
    # a weak burn: all three one after another, back 8 s after the last (300 - 20 x 0.8 = 284 beats 252.6)
    rate, off, net = nn.hound_choice(3, 1000.0, 0.0, 20.0)
    assert rate == pytest.approx(3 / 10) and off == pytest.approx(0.8) and net == pytest.approx(284.0)


def test_reviving_minions_share_one_timer():
    """RECHECK2B (AUDIT80 A80-15): the 1.0 KeywordPopups 'Reviving': the 1st death starts the timer at 8 s, the 2nd adds
    4 s, the 3rd 2.67 s; every minion dead in it revives when it ends. MECHR60: the timer never stands above 8 s (the
    popup's "capped at the maximum 8 seconds"; 0.2.0e line 120: "still capped to a max of 7.5 seconds")."""
    assert nn.revive_timer(0) == 0.0
    assert nn.revive_timer(1) == pytest.approx(8.0)
    assert nn.revive_timer(2) == pytest.approx(9.0)  # (pressed 1 s apart: 7 s left + 4, capped at 8)
    assert nn.revive_timer(3) == pytest.approx(10.0)
    assert nn.revive_timer(3, cast=0.0) == pytest.approx(8.0)  # (all at the same moment)
    assert nn.revive_timer(2, cast=6.0) == pytest.approx(6 + 2 + 4)  # (late in the timer the whole addition counts)
    assert nn.revive_timer(6) == pytest.approx(5 + 8)  # (1 s apart every addition down to 8/6 fills it up again)
    # 0.3 presses a second for three: between the per-hound 8 s (0.375) and the uncapped timer (0.205)
    assert nn.hound_presses(3, 2000.0, 0.0)[0] == pytest.approx(0.3)


def test_pressed_buttons_reads_the_build_now(monkeypatch):
    """AUDIT69 A67-71's last-pass NIT: pressed_buttons works the presses out now (command_plan), so a fresh candidate's
    first pass counts them; no last-pass state needed."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    asked = []

    class Fresh(_Build):
        def call(self, method, **kwargs):
            if method == "stats":
                asked.append(tuple(kwargs.get("fields") or ()))
                return {"TotalDPS": 100.0, "IgniteDPS": 0.0}
            return super().call(method, **kwargs)

    monkeypatch.setattr(nn, "hound_burn", lambda build, stats: (0.0, "test: no burn"))
    build = Fresh(fire=0)
    assert not hasattr(build, "new_nodes_buttons")  # (no pass has run)
    assert nn.pressed_buttons(build) == ["Command: Instability"]
    # (AUDIT70's NIT) it asks for every field command_plan reads, IgniteDPS (the hound's burn) included
    assert asked and set(nn.COMMAND_FIELDS) <= set(asked[0]) and "IgniteDPS" in asked[0]
    keeper = Fresh(ascendancy="Acolyte of Chayula", passives=(), taken=("Shared Teachings", "Order of the Keepers"))
    assert nn.pressed_buttons(keeper) == ["Dreamer's Path"]
    assert nn.pressed_buttons(Fresh(ascendancy="Titan")) == []


def test_dreamers_wrath_needs_attack_hits_on_the_boss(monkeypatch):
    """(R10 NEWD5, AUDIT75 A67-120) The Herald explodes off non-Herald ATTACK hits (Monk3 card, node 34817): a spell
    main with Contagion's Decay on the boss scores no Dreamer's Wrath; an attack main consumes the whole supply."""
    from builder.preview import soul

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(soul, "decay_sources",
                        lambda build: ([*build.decay_sources, ("Contagion", 47.0, 0.5)], []))
    stats = {"TotalDPS": 500.0, "Speed": 2.0, "HitChance": 90.0}
    spell = _Build(ascendancy="Acolyte of Chayula", passives=(), taken=("Herald of the Dreamer",))
    _, notes, added = nn.new_nodes_model(spell, SimpleNamespace(name="Contagion", attack=False), stats)
    assert added == 0.0
    wrath = next(n for n in notes if n["label"].startswith("Herald of Chayula: Dreamer's Wrath"))
    assert wrath["value"] == "0 DPS" and "lands none" in wrath["basis"] and wrath["play"] == ""
    # Soul Extraction (a Spell main): no attack hits, so no explosion reads the Decay it consumes (one pool)
    _, _, soul_added = nn.new_nodes_model(spell, SimpleNamespace(name="Soul Extraction", attack=False), stats)
    assert soul_added == 0.0
    attack = _Build(ascendancy="Acolyte of Chayula", passives=(), taken=("Herald of the Dreamer",))
    _, notes, added = nn.new_nodes_model(attack, SimpleNamespace(name="Quarterstaff Strike", attack=True), stats)
    assert added == pytest.approx(nn.WRATH_PER_DECAY * (108 * 2.0 * 0.9 + 47.0 * 0.5))
    wrath = next(n for n in notes if n["label"].startswith("Herald of Chayula: Dreamer's Wrath"))
    assert "Contagion 23.5/s" in wrath["basis"] and "A67-120" in wrath["basis"]


def test_dominate_curses_the_boss_from_gem_level_18(monkeypatch):
    """RECHECK5B (item 3; 1.0 files 27312575 DominatePlayer): the curse's level cap is 0 (none, the curse gems' reading)
    from gem level 18, granted at character level 78+ (PoB's rule); -47 / -48 / -49% Chaos Resistance, 50% less on a
    Unique, up 9 / 10.5; cast only when the main hit's Chaos share pays for its 0.7 s casts. Was 'never the boss'."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert [nn.dominate_level(c) for c in (77, 78, 84, 90, 100)] == [0, 18, 19, 20, 20]
    assert nn.dominate_level(0) == 20  # (A80-19: granted_level's shared rule, an unread level reads 20)
    off, cost, gain, how = nn.dominate_curse(90, 1.0, 0.0)
    assert off == pytest.approx(49 * 0.5 * 9 / 10.5) and cost == pytest.approx(0.7 / 10.5)
    assert gain == pytest.approx(off / 100) and "gem level 20" in how
    assert nn.dominate_curse(77, 1.0, 0.0)[0] == 0.0  # (gem level 17: capped at 78, the boss is 82)

    class Blood(_Build):
        def __init__(self, chaos_hit, level, curses=None):
            super().__init__(ascendancy="Blood Mage", passives=(), taken=("Dominion of Blood",))
            self._curses = curses or {"curses": [], "slotNames": [], "slotsUsed": 0, "curseLimit": 1}
            self.ctx = SimpleNamespace(level=level)
            self._stats = {"ChaosHitAverage": chaos_hit, "PhysicalHitAverage": 100.0 - chaos_hit}

        def call(self, method, **kw):
            if method == "cursesInflicted":
                return self._curses
            return self._stats if method == "stats" else super().call(method, **kw)

    main, stats = SimpleNamespace(name="Contagion"), {"TotalDPS": 500.0}
    mods, notes, _ = nn.new_nodes_model(Blood(100.0, 90), main, stats)
    curse = next(m for m in mods if m.get("name") == "ChaosResist")
    assert curse["value"] == pytest.approx(-off) and any(m.get("playerTime") == "Dominate casts" for m in mods)
    row = next(n for n in notes if n["label"].startswith("Dominate: its Curse"))
    assert "LOW" in row["confidence"] and "UNVERIFIED" in row["confidence"]
    mods, notes, _ = nn.new_nodes_model(Blood(0.0, 90), main, stats)  # (no Chaos: not worth its casts)
    assert mods == [] and next(n for n in notes if n["label"].startswith("Dominate: its Curse"))["value"] == 0
    assert nn.new_nodes_model(Blood(100.0, 70), main, stats)[0] == []  # (gem level under 18)
    # (AUDIT80 A80-18, an OVERCOUNT) a build whose curse already fills the boss's one slot gets no Dominate (a row);
    # once PoB applies Dominate itself (the 1.0 overlay), the raw mod isn't added again
    full = {"curses": [{"name": "Despair"}], "slotNames": ["Despair"], "slotsUsed": 1, "curseLimit": 1}
    mods, notes, _ = nn.new_nodes_model(Blood(100.0, 90, full), main, stats)
    row = next(n for n in notes if n["label"].startswith("Dominate: its Curse"))
    assert mods == [] and row["value"] == 0 and "Despair" in row["basis"] and "curse slot" in row["basis"]
    two = {"curses": [{"name": "Despair"}], "slotNames": ["Despair"], "slotsUsed": 1, "curseLimit": 2}
    assert any(m.get("name") == "ChaosResist" for m in nn.new_nodes_model(Blood(100.0, 90, two), main, stats)[0])
    pob = {"curses": [{"name": "Dominate"}], "slotNames": ["Dominate"], "slotsUsed": 1, "curseLimit": 1}
    mods, notes, _ = nn.new_nodes_model(Blood(100.0, 90, pob), main, stats)
    assert mods == [] and "PoB already applies" in next(
        n for n in notes if n["label"].startswith("Dominate: its Curse"))["basis"]
