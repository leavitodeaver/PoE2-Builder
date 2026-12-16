"""ITEMS20: The Unborn Lich's two ordinary Abyss staff desecrated lines (live trade, 16 Dec: 10 of 10 fetched listings
carry two beside the pair) are offered: pool_uniques.extra_pool lists the bone-route lord rows a Ravenous Staff rolls,
and the trial keeps the best two that gain, written "{desecrated}" so PoB's magnitudes line raises them. Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import pool_uniques
from builder.search.context import ItemOption
from builder.search.pool_uniques import EXTRA_10, LICH, extra_pool, plain_raw, trial

# the groups of the extra lines the 10 fetched listings carry (scratch/items19/tradepools2.json)
LIVE_GROUPS = {"DamageGainedAsChaos", "SpellChanceToFireTwoAdditionalProjectiles", "ArchonDuration",
               "SpellLifeCostPercent", "MaximumPuppeteerStacks", "SpellDamagePer100Mana", "ArchonDelayRecovery",
               "AbyssStaffMoreSpellDamageForSpellsCostingLife"}


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.delenv("POE2_POOL_UNIQUES", raising=False)


def lich_raw() -> str:
    from builder.data import GameData
    from builder.search import items10

    return items10.unique_10(next(u for u in GameData().uniques if u["name"] == LICH))["raw"]


def test_the_extra_pool_is_the_staffs_lord_rows(rules10, monkeypatch):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    ctx = Context(make_payload(BuildRequest()))
    rows = extra_pool(ctx, LICH)
    groups = {name.split(": ", 1)[1] for name, _ in rows}
    assert LIVE_GROUPS <= groups, LIVE_GROUPS - groups
    assert len(rows) == 14 and all(name.startswith("Abyss ") for name, _ in rows)
    assert {name.split(":")[0] for name, _ in rows} == {"Abyss Amanamu", "Abyss Kurgal", "Abyss Ulaman"}
    assert all(line.startswith("{desecrated}") for _, lines in rows for line in lines)
    assert extra_pool(ctx, "Grip of Kulemak") == ()
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert extra_pool(SimpleNamespace(), LICH) == ()


STAFF = {"name": "Ravenous Staff", "type": "Staff", "tags": {"staff": True, "twohand": True, "default": True}}


def row(mid, group, kind, line, key=("staff", "default"), val=(1, 0)):
    return {"id": mid, "group": group, "type": kind, "1": line, "weightKey": list(key), "weightVal": list(val),
            "modTags": [], "level": 65}


ROWS = [
    row("AbyssModStaffAmanamuPrefixDamageAsChaos", "DamageGainedAsChaos", "Prefix",
        "Gain (30-45)% of Damage as Extra Chaos Damage"),
    row("AbyssModStaffKurgalSuffixPuppetMasterStacks", "MaximumPuppeteerStacks", "Suffix",
        "+(3-5) maximum stacks of Puppet Master"),
    row("AbyssModStaffUlamanSuffixChanceForSpellsToFireTwoAdditionalProjectiles",
        "SpellChanceToFireTwoAdditionalProjectiles", "Suffix", "(25-35)% chance for Spell Skills to fire 2 additional "
        "Projectiles"),
    # a wand row (no staff weight) and a staff row of no lord (a unique's): never offered
    row("AbyssModWandAmanamuPrefixSpellDamageWithSpellsThatCostLife", "X", "Prefix", "wand line", key=("wand",),
        val=(1,)),
    row("UniqueSomethingStaff", "Y", "Prefix", "unique line"),
]


class FakeGear:
    """Scores the staff by its lines: the Curse pair 4, Extra Chaos 3, projectiles 1, Puppet Master -1."""

    def __init__(self, options):
        self.ctx = SimpleNamespace(data=SimpleNamespace(uniques=[{"name": LICH, "raw": lich_raw()}],
                                                        mods={"Desecrated": ROWS}),
                                   bases_by_name={"Ravenous Staff": STAFF})
        self.build = SimpleNamespace(score=50.0)
        self._options, self.lam = options, 0.0

    def options(self, slot):
        return self._options

    def left_for(self, slot):
        return 1000.0

    def adjusted(self, score, option):
        return score

    def deltas(self, slot, raws):
        worth = {"to Chaos Resistance": 4.0, "Extra Chaos": 3.0, "additional Projectiles": 1.0, "Puppet": -1.0}
        return [(50.0 + sum(v for line in r.splitlines() for k, v in worth.items() if k in line), {}) for r in raws]


def test_the_trial_adds_the_two_best_abyss_lines_beside_one_pair(rules10, monkeypatch):
    monkeypatch.setattr("builder.search.rares.pool_tags", lambda base: {"staff", "twohand", "default"})
    plain = ItemOption(LICH, "Ravenous Staff", "Staff", None, plain_raw(LICH, lich_raw()), True, 3.0, "high", 65)
    held = ItemOption("Some Staff", "Ravenous Staff", "Staff", None, "Some Staff\nRavenous Staff", True, 1.0, "high", 65)
    gear = FakeGear([held, plain])
    names = [name for name, _ in extra_pool(gear.ctx, LICH)]
    assert names == ["Abyss Amanamu: DamageGainedAsChaos", "Abyss Kurgal: MaximumPuppeteerStacks",
                     "Abyss Ulaman: SpellChanceToFireTwoAdditionalProjectiles"]
    out = trial(gear, "Weapon 1", held, deadline=float("inf"))
    assert out.name == LICH
    # the pair, then the best two Abyss lines that gain (Puppet Master loses: not taken)
    assert out.variants == ("Chaos Damage and Curse", "Abyss Amanamu: DamageGainedAsChaos",
                            "Abyss Ulaman: SpellChanceToFireTwoAdditionalProjectiles")
    lines = out.raw.splitlines()
    assert "{desecrated}Gain (30-45)% of Damage as Extra Chaos Damage" in lines
    assert sum("{desecrated}" in line for line in lines) == 4 and EXTRA_10[LICH][1] == 2
    assert out.confidence == "estimate (LOW)"


def test_no_extra_line_when_none_gains(rules10, monkeypatch):
    monkeypatch.setattr("builder.search.rares.pool_tags", lambda base: {"staff", "twohand", "default"})
    plain = ItemOption(LICH, "Ravenous Staff", "Staff", None, plain_raw(LICH, lich_raw()), True, 3.0, "high", 65)
    held = ItemOption("Some Staff", "Ravenous Staff", "Staff", None, "Some Staff\nRavenous Staff", True, 1.0, "high", 65)
    gear = FakeGear([held, plain])
    gear.ctx.data.mods = {"Desecrated": [ROWS[1]]}  # (Puppet Master only: it loses)
    out = trial(gear, "Weapon 1", held, deadline=float("inf"))
    assert out.variants == ("Chaos Damage and Curse",)
