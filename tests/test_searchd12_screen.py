"""SEARCHD12: the open main-skill screen's relevance profile reads "shield" / "movement" only where the line means the
skill's thing (not Energy Shield, not Movement Speed), and the screen's draw follows the run's draw set (seed_base).
No PoB engine."""
from __future__ import annotations

from builder.search import screen_order
from tests.test_searchd8_screen_order import fake_ctx

SKILLS = {"Shield Wall": ["Attack", "RequiresShield", "Damage"], "Ice Nova": ["Spell", "Cold", "Damage"],
          "Flame Dash": ["Spell", "Movement", "Fire"]}


def test_energy_shield_lines_say_nothing_of_a_shield_skill():
    ctx = fake_ctx(["+50 to maximum Energy Shield", "20% faster start of Energy Shield Recharge"], skills=SKILLS)
    assert screen_order.profile(ctx, "Asc", ["requires shield", "spell"])["requires shield"] == 0
    rel = screen_order.relevance(ctx, list(SKILLS), "Asc")  # (Energy Shield's own definition names damage: both)
    assert rel["Shield Wall"] == rel["Ice Nova"]


def test_a_shield_line_still_counts():
    ctx = fake_ctx(["30% increased Block chance while holding a Shield", "+50 to maximum Energy Shield"], skills=SKILLS)
    assert screen_order.profile(ctx, "Asc", ["requires shield"])["requires shield"] == 1.0
    assert screen_order.relevance(ctx, list(SKILLS), "Asc")["Shield Wall"] == 1.0


def test_movement_speed_says_nothing_of_a_travel_skill():
    ctx = fake_ctx(["10% increased Movement Speed"], skills=SKILLS)
    assert screen_order.profile(ctx, "Asc", ["movement"])["movement"] == 0
    ctx = fake_ctx(["Movement Skills cost no Mana"], skills=SKILLS)
    assert screen_order.profile(ctx, "Asc", ["movement"])["movement"] == 1.0


def _screen(monkeypatch, seed_base: int, on: bool) -> list[str]:
    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    if on:
        monkeypatch.setenv(screen_order.SWITCH, "1")
    else:
        monkeypatch.delenv(screen_order.SWITCH, raising=False)
    request = {"schema_version": 1, "name": "open", "level": 99, "main_skill": None, "class_name": "Sorceress",
               "ascendancies": ["Stormweaver"],
               "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}
    run = run_module.Run(BuildRequest(**request), seconds=60.0, workers=1, seed_base=seed_base)
    seen: list[str] = []

    class Pool:
        def run_tasks(self, tasks, should_cancel=None, on_progress=None, on_result=None):
            for _, args in tasks:
                seen.extend(f"{s['main_skill']}|{s.get('weapon')}|{s.get('offhand')}" for s in args["skeletons"])
            return [[] for _ in tasks]

    run.skeletons(Pool())
    return seen


def test_the_screen_draw_follows_the_runs_draw_set(monkeypatch):
    """seed_base 0 (every run but a gate's --seed-base) keeps the old seeded order; another draw set draws another order
    of the same setups, with the switch off and on."""
    for on in (False, True):
        zero, two = _screen(monkeypatch, 0, on), _screen(monkeypatch, 2, on)
        assert sorted(zero) == sorted(two) and zero != two
    off = _screen(monkeypatch, 0, False)
    assert len(off) > 10 and off == _screen(monkeypatch, 0, False)  # (the same draw set: the same order)


# (SEARCHD12, the manager's 01:21 grant) the screen ranks by what the main skill adds: screen_rank


def _derived(name: str, dps: float, fn: str = "added") -> dict:
    return {"kind": "Derived", "name": f"Added{name}", "fn": fn, "value": int(round(dps * 100)), "args": {"fixed": dps}}


class _Objective:
    """value = the main's DPS + the added DPS (stats' LedgerAddedDPS, else added_dps): the boss goal's shape."""
    added_dps = 0.0

    def value(self, stats):
        added = stats["LedgerAddedDPS"] if "LedgerAddedDPS" in stats else self.added_dps
        return stats["main"] + added


def test_main_free_sources_leave_the_ranking_and_the_rest_stay(monkeypatch):
    from builder.search import screen_rank

    monkeypatch.delenv(screen_rank.SWITCH, raising=False)
    mods = [_derived("GuidedMeteor", 5417.27), _derived("Thorns", 300.0), _derived("SomeUnclassified", 50.0),
            {"kind": "Derived", "name": "LedgerSomething", "fn": "uptime", "value": 999}]
    assert abs(screen_rank.main_free_dps(mods) - 5417.27) < 0.01
    stats = {"main": 207.0, "LedgerAddedDPS": 5417.27 + 300.0 + 50.0}
    assert abs(screen_rank.rank_value(_Objective(), stats, mods) - (207.0 + 350.0)) < 0.01
    assert abs(_Objective().value(stats) - (207.0 + 5767.27)) < 0.01  # (the setup's own value is unchanged)
    monkeypatch.setenv(screen_rank.SWITCH, "0")
    assert abs(screen_rank.rank_value(_Objective(), stats, mods) - _Objective().value(stats)) < 0.01


def test_the_rank_reads_added_dps_when_the_stats_lack_the_field():
    from builder.search import screen_rank

    objective = _Objective()
    objective.added_dps = 6000.0
    assert screen_rank.rank_value(objective, {"main": 100.0}, [_derived("GuidedTempest", 5000.0)]) == 1100.0
    assert screen_rank.rank_value(objective, {"main": 100.0}, None) == 6100.0  # (no mods read: the whole value)


def test_the_shortlist_ranks_by_what_the_main_adds(monkeypatch):
    """Two skills: one on a weapon whose fixed shrine damage gives it the higher whole value, one whose main skill adds
    more: the shortlist leads with the second (Run.skeletons reads each entry's "rank")."""
    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    monkeypatch.delenv(screen_order.SWITCH, raising=False)
    request = {"schema_version": 1, "name": "open", "level": 99, "main_skill": None, "class_name": "Sorceress",
               "ascendancies": ["Stormweaver"],
               "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}
    run = run_module.Run(BuildRequest(**request), seconds=60.0, workers=1)
    monkeypatch.setattr(run_module, "SHORTLIST_SKILLS", 1)

    class Pool:
        def run_tasks(self, tasks, should_cancel=None, on_progress=None, on_result=None):
            out = []
            for _, args in tasks:
                chunk = []
                for s in args["skeletons"]:
                    if s["main_skill"] == "Frost Bomb":
                        chunk.append({"skeleton": s, "dps": 91.0, "value": 7084.0, "rank": 1667.0})
                    elif s["main_skill"] == "Ice Nova":
                        chunk.append({"skeleton": s, "dps": 2000.0, "value": 2000.0, "rank": 2000.0})
                    else:
                        chunk.append({"skeleton": s, "dps": 0.0, "value": 0.0, "rank": 0.0})
                out.append(chunk)
            return out

    run.skeletons(Pool())
    assert run.payload["screen_shortlist"] == ["Ice Nova"]


def test_the_main_free_names():
    """The classified main-free sources match by their installed names (dynamic ones by pattern); the ones whose value
    is net of the main's time (Eternal Hunt) or reads the main (Thorns here, as classified) stay in the rank."""
    from builder.search import screen_rank

    free = [n for n in ("GuidedMeteor", "GuidedTempest", "GuidedFreezing", "MeleeReflect", "GaleForce", "Beast3",
                        "BeastCorpses2", "BeastSiphon1", "Bodach", "ZealousExplode", "FenToad", "RunicTempering",
                        "EternalHunt", "MirrorBreaker", "DarkPact", "Thorns", "BeastX", "MoltenAftershock")
            if screen_rank._free("Added" + n)]
    assert free == ["GuidedMeteor", "GuidedTempest", "GuidedFreezing", "MeleeReflect", "GaleForce", "Beast3",
                    "BeastCorpses2", "BeastSiphon1", "Bodach", "ZealousExplode", "FenToad", "RunicTempering"]
