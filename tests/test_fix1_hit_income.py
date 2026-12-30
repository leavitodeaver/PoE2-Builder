"""FIX1, U337: the Mana and Life that a main skill's own hits bring are cut to the pace its costs pay for ONCE; and a map
monster's Ignites on you come as often as the packs hit you."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models, objective, packs, recovery
from builder.search.assumptions import MANA_CAP_TAG, Assumptions


class Pob(SimpleNamespace):
    """Path of Building's figures for a main skill whose hits follow the installed cut, as its hitRate does."""

    def __init__(self, base: dict, moves: dict):
        super().__init__(cut=1.0, base=base, moves=moves, ctx=None)

    @property
    def stats(self):
        return {**self.base, **{k: v * self.cut for k, v in self.moves.items()}}

    def call(self, method, **kw):
        if method == "setAssumptions":
            line = next((m for m in kw.get("mods") or [] if m.get("tag") == MANA_CAP_TAG), None)
            self.cut = 1 + line["value"] / 100 if line else 1.0
        if method == "noFlaskDps":
            return {k: self.stats.get(k, 0.0) for k in ("FullDPS", "CombinedDPS")}
        if method in ("stats", "setAssumptions"):
            return dict(self.stats) if method == "stats" else {"stats": self.stats}
        return {"lines": [], "skills": [], "input": {}}


def cap(pob, mods):
    """(the pace the cap pays, its mods) with `mods` installed."""
    pob.call("setAssumptions", mods=mods)
    owner = SimpleNamespace(build=pob, mods=list(mods))
    out, _ = Assumptions.mana_cap(owner, models.Skill("Spark", group=1, spell=True, triggered=True), {})
    line = next((m for m in out if m.get("tag") == MANA_CAP_TAG), None)
    return (1 + line["value"] / 100 if line else 1.0), out


def test_gain_on_hit_pays_the_same_pace_from_any_held_cut():
    """20 Mana come in, the uses cost 100 and their hits bring 40 at the full pace: s x 100 = 20 + s x 40, a third."""
    base = {"ManaRegenRecovery": 20.0, "ManaPerSecondCost": 100.0, "Mana": 0.0, "Life": 1000.0}
    pob = Pob(base, {"ManaOnHitRate": 40.0})
    first, mods = cap(pob, [])
    assert first == pytest.approx(1 / 3, abs=1e-4)  # (the cut is written to five digits)
    second, mods = cap(pob, mods)  # (before: the 13.3 a second of the held cut taken for the full pace's, 0.23)
    third, _ = cap(pob, mods)
    assert second == pytest.approx(1 / 3, abs=1e-4) and third == pytest.approx(1 / 3, abs=1e-4)
    paid = 100.0 * third
    assert paid == pytest.approx(20.0 + pob.stats["ManaOnHitRate"], abs=0.01)  # (what it spends is what it gets)


LEECH = {"Mana": 1000.0, "MaxManaLeechRate": 200.0, "ManaRecoveryRateMod": 1.5, "ManaLeechInstanceRate": 20.0}


def test_leech_rises_to_the_full_pace_and_stops_at_its_maximum():
    held = {**LEECH, "ManaLeechInstantRate": 10.0, "ManaLeechInstances": 4.0, "ManaOnHitRate": 6.0}
    held["ManaLeechRate"] = 10.0 + 4.0 * 20.0 * 1.5
    full = recovery.at_full_pace(held, 0.5)
    assert full["ManaLeechRate"] == pytest.approx(20.0 + 8.0 * 20.0 * 1.5) and full["ManaOnHitRate"] == 12.0
    assert recovery.at_full_pace(held, 0.25)["ManaLeechRate"] == pytest.approx(40.0 + 200.0 * 1.5)  # (its maximum)
    odd = {**held, "ManaLeechRate": 55.0}  # (not the sum: another rule made it)
    assert recovery.at_full_pace(odd, 0.5)["ManaLeechRate"] == pytest.approx(110.0)
    for cut in (0.0, 1.0):
        assert recovery.at_full_pace(held, cut) == held


def test_the_boss_resists_the_leech_of_the_full_pace(monkeypatch):
    monkeypatch.setattr(assumptions, "enemy_level", lambda build: 80)
    held = {**LEECH, "ManaLeechInstantRate": 0.0, "ManaLeechInstances": 0.5, "ManaLeechDuration": 0.5,
            "ManaLeechRate": 0.5 * 20.0 * 1.5}
    resist = recovery.leech_resistance(80)
    now = recovery.leech_resisted(held, resist)["Mana"]
    stats = {**held, "ManaLeechResisted": -now, "ManaRegenRecovery": 9.0}
    build = SimpleNamespace(call=lambda name, **kw: {"lines": []} if name == "sourceLines" else held)
    full = assumptions.full_pace_income(build, stats, 0.8)
    whole = recovery.at_full_pace(held, 0.8)
    assert full["ManaLeechRate"] == pytest.approx(held["ManaLeechRate"] / 0.8) and full["ManaRegenRecovery"] == 9.0
    assert full["ManaLeechResisted"] == pytest.approx(-recovery.leech_resisted(whole, resist)["Mana"])
    assert assumptions.full_pace_income(build, {"ManaRegenRecovery": 9.0}, 0.8) == {"ManaRegenRecovery": 9.0}


MAP = {"sharedMindOverMatter": 32, "Life": 1874, "Mana": 767, "EnergyShield": 0, "AilmentThreshold": 900,
       "SelfIgniteDuration": 100, "enemySkillTime": 0.7, recovery.MAPPING_KEY: 80.0,
       **{f"{t}TakenHit": 1500 for t in objective.RECOVERY_DAMAGE_TYPES}}


def test_a_maps_ignites_come_as_often_as_the_packs_hit():
    on_you = {"ignite": 90.0, "ignited": 0.8}  # (survival's reading: the packs, four hits a second)
    packed = {**MAP, packs.APPLIED: {"x": 1}}
    got = assumptions.headline_ignites(MAP, packed, on_you, 5.0, False, [], {})
    assert got == {recovery.MAPPING_PRESET: (95.0, 0.8)}
    # no clear read (or the packs off): the one-monster profile, as before
    one = assumptions.headline_ignites(MAP, MAP, on_you, 5.0, False, [], {})
    assert set(one) == {recovery.MAPPING_PRESET} and one[recovery.MAPPING_PRESET] != (95.0, 0.8)
    # and against a boss each preset keeps its own headline hits
    boss = {k: v for k, v in MAP.items() if k != recovery.MAPPING_KEY}
    assert recovery.MAPPING_PRESET not in assumptions.headline_ignites(boss, boss, on_you, 5.0, False, [], {})
