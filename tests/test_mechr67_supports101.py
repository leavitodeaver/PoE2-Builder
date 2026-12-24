"""(R10 MECHR67) Patch 1.0.1's two new Supports, Toxic Residue and Scattered Fragments (builder/search/r10_patch101). No PoB."""

from types import SimpleNamespace

import pytest

from builder.search import bosses, conditions, live_stats, models, r10_patch101 as p


@pytest.fixture(autouse=True)
def rules10(monkeypatch):
    from builder import rules10 as rules

    monkeypatch.setattr(rules, "on", lambda: True)
    monkeypatch.setattr(live_stats, "_folder", lambda: None)  # (no export: the typed numbers, 1.0.1's own)


def gem(name):
    return {"name": name, "enabled": True}


BOW = {"index": 1, "enabled": True, "skills": [{"name": "Lightning Arrow"}], "gems": [gem("Lightning Arrow")]}
ROW = {"name": "Lightning Arrow", "projectile": True, "speed": 2.0}


class Build:
    """A bow main in group 1, a Gas Arrow with Toxic Residue in group 2 used 0.2 times a second (4 s clouds, Limit 6)."""

    def __init__(self, groups=None, main=ROW, chance=20.0, scale=1.0, duration=4.0):
        self._groups = groups or [BOW, {"index": 2, "enabled": True, "skills": [{"name": "Gas Arrow"}],
                                        "gems": [gem("Gas Arrow"), gem(p.TOXIC_RESIDUE)]}]
        self.main, self.left, self.duration = main, {"chance": chance, "scale": scale}, duration

    def groups(self):
        return self._groups

    def main_group(self):
        return self._groups[0]

    def call(self, what, **kw):
        if what == "useRates":
            if kw["indices"] == [1]:
                return {"rates": [dict(self.main)]}
            return {"rates": [{"name": "Gas Arrow", "speed": 1.0, "duration": self.duration if kw.get("statSets") else 0.0,
                               "instanceLimit": 6 if kw.get("statSets") else 0}]}
        if what == "setRates":
            return {"sets": [{"label": "Arrow", "index": 1}, {"label": "Poison Cloud", "index": 2, "AreaOfEffectRadius": 18}]}
        assert what == "poisonChanceLeftOut" and kw["leaveOut"] == "Assumption:ToxicResidue"
        return dict(self.left)


MAIN = models.Skill("Lightning Arrow", 1)


@pytest.fixture
def still(monkeypatch):
    """The boss stays in the cloud `share` of its life; the maker is used `uses` times a second."""
    def set_(share=1.0, uses=0.2, fit=1.0):
        monkeypatch.setattr(bosses, "stay_share", lambda stats, radius, seconds, *a, **k: (share, f"a {radius:g} m area"))
        monkeypatch.setattr(models, "press_choices", lambda build: None)
        monkeypatch.setattr(conditions, "skill_use_rate", lambda rate, choices, *a, **k: (uses, "chosen"))
        monkeypatch.setattr(models, "press_fit_of", lambda rate, choices: fit)
        monkeypatch.setattr(models, "at_main_share", lambda stats, *a, **k: stats)
    return set_


def by_name(mods):
    return {(m["name"], m["type"]): m["value"] for m in mods}


# --- Toxic Residue ---
def test_the_clouds_uptime_gives_the_coated_share(still):
    still()
    mods, notes = p.toxic_residue(Build(), MAIN, {"Speed": 2.0})
    got = by_name(mods)
    assert got["PoisonChance", "BASE"] == pytest.approx(64.0)  # 0.2 uses x 4 s = 80% of the fight: 20% -> 20 + 80 x 0.8 = 84%
    assert got["AilmentMagnitude", "MORE"] == pytest.approx(15 * 80 / 84, abs=0.01)  # 80 of each 84 Poisons are a coated hit's
    assert notes[0]["value"] == "80% of its hits" and "20% to 84%" in notes[0]["basis"] and "Gas Arrow" in notes[0]["play"]


def test_the_boss_walking_out_and_unpaid_uses_lower_it(still):
    still(share=0.5)
    assert by_name(p.toxic_residue(Build(), MAIN, {})[0])["PoisonChance", "BASE"] == pytest.approx(80 * 0.4)
    still(fit=0.5)  # (half its asked uses paid for)
    assert by_name(p.toxic_residue(Build(), MAIN, {})[0])["PoisonChance", "BASE"] == pytest.approx(80 * 0.4)
    still(uses=0.0)  # (never used: no cloud, nothing)
    mods, notes = p.toxic_residue(Build(), MAIN, {})
    assert mods == [] and notes[0]["value"] == "0% of its hits"


def test_the_builds_own_increased_poison_chance_doesnt_scale_it_twice(still):
    still()
    mods, notes = p.toxic_residue(Build(scale=1.6), MAIN, {})
    assert by_name(mods)["PoisonChance", "BASE"] == pytest.approx(40.0) and "84%" in notes[0]["basis"]  # (40 x 1.6 = 64)
    mods, _ = p.toxic_residue(Build(chance=100.0), MAIN, {})  # (already Poisons on every hit: only the coated 15%)
    assert by_name(mods) == {("AilmentMagnitude", "MORE"): pytest.approx(12.0)}


def test_only_with_the_support_a_projectile_and_1_0(still, monkeypatch):
    still()
    bare = [BOW, {"index": 2, "enabled": True, "skills": [{"name": "Gas Arrow"}], "gems": [gem("Gas Arrow")]}]
    assert p.toxic_residue(Build(bare), MAIN, {}) == ([], [])
    off = [BOW, {**Build().groups()[1], "enabled": False}]
    assert p.toxic_residue(Build(off), MAIN, {}) == ([], [])
    mods, notes = p.toxic_residue(Build(main={"name": "Rolling Slam"}), models.Skill("Rolling Slam", 1), {})
    assert mods == [] and notes[0]["value"] == 0 and "fires no projectile" in notes[0]["basis"]
    assert p.toxic_residue(Build(), MAIN, {}, {p.TOXIC_RESIDUE_ENTRY}) == ([], [])
    from builder import rules10 as rules
    monkeypatch.setattr(rules, "on", lambda: False)
    assert p.toxic_residue(Build(), MAIN, {}) == ([], [])


def test_the_limit_shortens_a_cloud_used_often():
    assert p.cloud_share(0.2, 4.0, 6) == pytest.approx(0.8) and p.cloud_share(3.0, 4.0, 6) == 1.0
    assert p.cloud_share(0.5, 8.0, 1, each=2.0) == pytest.approx(0.5)  # (a new pair every 2 s, one kept 1 s)
    assert p.cloud_share(0.0, 4.0, 6) == 0.0 and p.cloud_share(0.1, 4.0, 0) == pytest.approx(0.4)


# --- Scattered Fragments ---
WITH = {"enabled": True, "gems": [gem("Haemocrystals"), gem(p.SCATTERED)]}
WITHOUT = {"enabled": True, "gems": [gem("Haemocrystals")]}


def test_scattered_fragments_land_out_to_nine_metres():
    assert p.scattered_land(WITH) == (0.1, 9.0) and p.scattered_land(WITHOUT) is None
    assert p.land_share(2.0, (0.1, 9.0)) == pytest.approx(1.9 / 8.9)
    # one chunk, reached within 2 m: 1.9 / 8.9 instead of (4 - 0.01) / (6.25 - 0.01)
    assert p.scattered_scale(WITH, 1, 2.0, (0.1, 2.5), True) == pytest.approx((1.9 / 8.9) / (3.99 / 6.24))
    assert p.scattered_scale(WITHOUT, 1, 2.0, (0.1, 2.5), True) == 1.0
    # more of them thrown together: a better chance that one lands near the boss, never a gain on it
    assert p.scattered_scale(WITH, 1, 2.0, (0.1, 2.5)) < p.scattered_scale(WITH, 8, 2.0, (0.1, 2.5)) < 1.0
    assert p.scattered_note(WITHOUT, 1.0) == "" and "0.1-9 m" in p.scattered_note(WITH, 0.4)


def test_fragments_made_on_the_boss(monkeypatch):
    monkeypatch.setattr(bosses, "hit_radius", lambda stats: (0.5, "r"))
    build = SimpleNamespace(ctx=None)
    assert p.made_at_the_boss(build, WITHOUT, {"areaRadius": 18}, 5.0, (0.1, 2.5), 1.8) == (1.0, "")
    scale, how = p.made_at_the_boss(build, WITH, {"areaRadius": 18}, 5.0, (0.1, 2.5), 9.9)
    assert scale == pytest.approx(p.scattered_scale(WITH, 5, 2.3, (0.1, 2.5))) and p.SCATTERED in how
    assert p.made_at_the_boss(build, WITH, {}, 1.0, (0.1, 3.0), 1.8)[0] == pytest.approx((2.2 / 8.9) / (2.2 / 2.9))


def test_a_far_escape_shot_can_gain_from_the_longer_throw():
    near = models.fragment_reach(7, 2.0, 0.0)
    assert models.fragment_reach(7, 2.0, 0.0, land=(0.1, 9.0)) < near  # (beside the boss: spread wide, fewer land on it)
    assert models.fragment_reach(7, 2.0, 7.0) == 0.0 < models.fragment_reach(7, 2.0, 7.0, land=(0.1, 9.0))  # (7 m off)
    assert models.fragment_area_share(1.2) == models.fragment_area_share(1.2, land=models.FRAGMENT_LAND)


def test_gouges_chunks_and_haemocrystals_take_it(monkeypatch):
    from builder.search import assumptions, r10_gemr1

    monkeypatch.setattr(bosses, "hit_radius", lambda stats: (0.5, "r"))
    monkeypatch.setattr(models, "at_main_share", lambda stats, *a, **k: stats)
    monkeypatch.setattr(models, "hits_per_second", lambda stats: 2.0)

    def dps(*supports):
        group = {"index": 1, "enabled": True, "gems": [gem(r10_gemr1.GOUGE), *map(gem, supports)],
                 "skills": [{"name": "Boneshatter"}, {"name": "Flesh Chunks", "id": r10_gemr1.GOUGE_ID}]}
        build = SimpleNamespace(main_group=lambda: group, call=lambda what, **kw: {"rates": [
            {"TotalDPS": 100.0, "speed": 1.0, "cooldown": 0.2, "areaRadius": 15}]})
        return r10_gemr1.gouge(build, {"BleedChancePerHit": 100.0})
    plain, wide = dps(), dps(p.SCATTERED)
    assert wide[0] == pytest.approx(plain[0] * p.scattered_scale(WITH, 1, 2.0, (0.1, 2.5), True))
    assert p.SCATTERED in wide[1][0]["basis"] and p.SCATTERED not in plain[1][0]["basis"]

    monkeypatch.setattr(assumptions, "full_dps_entry", lambda build, name: 1000.0)

    def crystals(group):
        build = SimpleNamespace(main_group=lambda: group, call=lambda what, **kw: {
            "stats": {"Speed": 2.0, "HitChance": 100.0, "BleedDuration": 5.0}, "getConfig": {"input": {}},
            "sourceLines": {"lines": []}}[what])
        return assumptions.haemocrystals_crystals(build, {})
    plain, wide = crystals(WITHOUT), crystals(WITH)
    assert 0 < wide[0] == pytest.approx(plain[0] * p.scattered_scale(WITH, 4, 2.5, (0.0, 2.5), True))
    assert p.SCATTERED in wide[1][0]["basis"] and wide[1][0]["value"] == f"+{wide[0]:,.1f} DPS"
