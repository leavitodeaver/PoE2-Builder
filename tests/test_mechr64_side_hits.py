"""MECHR64 row 5: models of the 1.0 tree that read a hit rate from the wrong skills (the main skill alone, or one too many)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import covenant, duplicity, knight, new_nodes
from builder.search import conditions, models, r10_models10
from tests.test_mechr63_decay_hits import CYCLONE, MAIN, MAIN_SKILL, RATES, TYPES, Build, _row, _tables  # noqa: F401


def test_the_passives_decay_leaves_out_dreamers_wrath(monkeypatch):
    """THE USER's build at rest (POE2T37131): the passive's Decay row counted Dreamer's Wrath, an Attack in the Herald's own
    group, at PoB's 1.22 hits a second; it is pressed about once a fight, and the gem's reader leaves the group out."""
    monkeypatch.setitem(TYPES, "Dreamer's Wrath", ("Attack",))
    herald = {"index": 2, "enabled": True, "gems": [{"name": models.HERALD_OF_CHAYULA, "level": 19}],
              "skills": [{"name": models.HERALD_OF_CHAYULA}, {"name": "Dreamer's Wrath"}]}
    b = Build([MAIN, CYCLONE, herald], {**RATES, (2, 2, ()): _row("Dreamer's Wrath", 1.22)}, {"Cyclone": 0.25}, node=True)
    _mods, notes, _added = new_nodes.new_nodes_model(b, MAIN_SKILL, {})
    want = 2.4 * models.decay_from_hits(models.HERALD_OF_CHAYULA, 1.0, 19)  # (the main 0.4, Cyclone and its Eruption 1 each)
    assert b.decay_sources == [(models.HERALD_OF_CHAYULA, pytest.approx(want), 1.0)]
    assert "Dreamer's Wrath (group 2)" not in next(n["basis"] for n in notes if "Decay on the boss" in n["label"])


def test_the_chariot_gains_glory_at_most_once_each_half_second():
    """An OVERCOUNT: KeywordPopups Glory, "each Skill can only generate Glory once every 0.5 seconds per monster". A gain is
    10 Glory (the boss's 20 Power, 50% less from a Unique)."""
    slow, fast = (knight.chariot_rate(h, 0.0, 0.0, 0.5, 20.0) for h in (1.0, 6.0))
    assert slow[1] == pytest.approx(10.0) and fast[1] == pytest.approx(20.0)  # (2 gains a second; was 60 Glory)
    assert fast[0] == pytest.approx(20.0 / (100 + 20.0 * 0.5))  # (0.18 charges a second; was 0.46)
    assert knight.chariot_rate(3.0, 1.5, 0.0, 0.5, 20.0)[1] == pytest.approx(16.5)  # (every 2nd of 3 hits a second + 1.5)
    # the build's other Attacks: one a second at random beside a main that never hits, or beside a slow one
    assert knight.chariot_rate(0.0, 0.0, 0.0, 0.5, 20.0, side=1.0)[1] == pytest.approx(10.0 / 1.5)
    assert knight.chariot_rate(0.5, 0.0, 0.0, 0.5, 20.0, side=1.0)[1] == pytest.approx(10.0 * 1.5 / 1.5)


def test_the_chariot_reads_the_builds_other_attacks_but_not_its_own():
    row = {"index": 3, "types": ["Physical"], "how": ""}
    b = SimpleNamespace(side_rows=[{**row, "name": "Cyclone", "hits": 1.5}, {**row, "name": "Spark", "hits": 9.0},
                                   {**row, "name": knight.CHARIOT_NAME, "hits": 2.0}],
                        call=lambda method, **kw: {"skills": [{"name": n, "attack": n != "Spark", "disabled": False}
                                                              for n in ("Cyclone", "Spark", knight.CHARIOT_NAME)]},
                        groups=lambda: [])
    assert knight.chariot_side_hits(b, "Boneshatter") == [("Cyclone", 1.5)]  # (Spark is no Attack)
    assert knight.chariot_side_hits(SimpleNamespace(), "Boneshatter") == []


def test_bleeding_per_hit_recently_counts_every_skills_hits(monkeypatch):
    line = "5% increased Magnitude of Bleeding for each time you have Hit an Enemy Recently, up to 50%"
    monkeypatch.setattr(conditions, "glory_rows", lambda build, main: [{"name": "Cyclone", "hits": 1.0}])
    stats, main = {"Speed": 1.0, "HitChance": 50.0}, SimpleNamespace(name="Boneshatter")
    alone = r10_models10.bleed_per_hit_model(None, main, stats, [line])[0][0]["value"]
    both = r10_models10.bleed_per_hit_model(object(), main, stats, [line])[0][0]["value"]
    assert (alone, both) == (pytest.approx(10.0), pytest.approx(30.0))


def test_darkness_counts_every_skills_impales_on_the_engulfed_boss(monkeypatch):
    monkeypatch.setattr(duplicity, "engulf_uptime", lambda *a: (0.5, "test"))
    stats = {"Speed": 2.0, "HitChance": 100, "LedgerImpaleChance": 50}
    assert duplicity.darkness_gain(stats, "Viper Strike", 0.1, 0.0)[0] == pytest.approx(0.5)
    assert duplicity.darkness_gain(stats, "Viper Strike", 0.1, 0.0, 3.0)[0] == pytest.approx(2.0)
    assert duplicity.side_impales(object()) == 0.0


def test_every_spell_you_cast_spends_beidats_tribute(monkeypatch):
    """An OVERCOUNT: BeidatBuff, "Spells remove a stack when Cast". 6 minions sacrificed every 30 s, the main Spell cast twice a
    second: 6 + 5 + ... + 1 stacks at 2% over 60 casts. With a side Spell cast as often, the main finds half of them."""
    types = {"Spark": ["Spell"], "Comet": ["Spell"], "Arctic Armour": ["Spell", "Persistent"], "Cyclone": ["Attack"],
             "Covenant of Beidat": ["Spell"], "Arc": ["Spell"]}
    monkeypatch.setattr(conditions, "all_gems", lambda ctx: {n: {"skillTypes": t} for n, t in types.items()})
    monkeypatch.setattr(models, "press_use_rate", lambda row, choice=None: (row["uses"], "", False))
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    groups = [{"index": i, "gems": [{"name": n}]} for i, n in enumerate(types, 1)]
    rows = {2: {"index": 2, "uses": 2.0}, 6: {"index": 6, "uses": 3.0, "triggered": True}}
    asked = []

    def call(method, **kw):
        asked.append(kw["indices"])
        return {"rates": [rows[i] for i in kw["indices"]]}

    b = SimpleNamespace(ctx=None, groups=lambda: groups, call=call)
    side, how = covenant.side_spell_casts(b, SimpleNamespace(name="Spark", group=1))
    assert asked == [[2, 6]] and side == 2.0 and how == "Comet 2.00"  # (Arc is Triggered: not cast by you)
    assert covenant.side_spell_casts(object(), None) == (0.0, "")
    minions = [("Skeletal Warrior", 6, 7.5, 0.0)]
    alone, both = (covenant.beidat_sacrifice(30.0, minions, 30.0, r)[0] for r in (2.0, 2.0 + side))
    assert alone == pytest.approx(2.0 * 21 / 60) and both == pytest.approx(alone / 2)


def test_a_ticked_queens_procession_is_not_counted_twice(monkeypatch):
    """An OVERCOUNT (POE2T37144: ticking it added 94 DPS): the model prices the swarm for the seconds you sprint, so PoB's
    own nonstop entry comes out of Full DPS, even where sprinting doesn't beat the main skill and the model counts 0."""
    from builder.search import assumptions

    monkeypatch.setattr(models, "POB_DATA_05", False)
    name = models.QUEENS_PROCESSION

    class Fake:
        ctx, stats, objective = SimpleNamespace(level=90), {"FullDPS": 1000.0, "TotalDPS": 1000.0}, None

        def __init__(self, ticked):
            self.ticked = ticked

        def groups(self):
            return [{"index": 4, "enabled": True, "fullDPS": self.ticked, "skills": [{"name": name}], "gems": []}]

        def call(self, method, **kw):
            if method == "useRates":
                return {"rates": [{"name": name, "TotalDPS": 94.12, "speed": 2.0, "cooldown": 0.33}]}
            return {"SkillDPS": [{"name": name, "dps": 94.12, "count": 1}] if self.ticked else [], "StunThreshold": 1000.0}

    for ticked, want in ((True, {name: pytest.approx(94.12)}), (False, {})):
        cuts = {}
        me = SimpleNamespace(build=Fake(ticked), grant_mods=[], cut_entries=cuts.update)
        rows = assumptions.Assumptions.queens_procession_built(me, [{"group": 4, "name": name}], [])
        assert rows and cuts == want
