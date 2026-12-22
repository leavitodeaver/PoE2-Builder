"""(SEARCHD13; the manager 9 Dec 14:20, COV80's bt5) Spell / Attack required with no named main: the free-main screen
screens only mains carrying it, so the requirement holds from the first setup (pure: no PoB)."""
from __future__ import annotations

from builder.search import screen_rank


class _Req:
    def __init__(self, main=None, mechanics=()):
        self.main_skill = main
        self.require = type("Choices", (), {"mechanics": list(mechanics)})()


CTX = type("Ctx", (), {"gems": {"Spark": {"tags": ["spell", "lightning"], "skillTypes": ["Spell"]},
                                "Siege Cascade": {"tags": ["attack", "crossbow"], "skillTypes": ["Attack"]},
                                "Skeletal Warrior": {"tags": ["minion"], "skillTypes": ["Persistent"]}}})()


def test_main_kinds_wanted(monkeypatch):
    assert screen_rank.main_kinds_wanted(_Req(mechanics=["Spell"])) == ["spell"]
    assert screen_rank.main_kinds_wanted(_Req(mechanics=["attack", "cold"])) == ["attack"]
    assert screen_rank.main_kinds_wanted(_Req(main="Spark", mechanics=["spell"])) == []  # a named main decides
    assert screen_rank.main_kinds_wanted(_Req(mechanics=["cold", "minion"])) == []  # a side skill may carry these
    monkeypatch.setenv(screen_rank.MAIN_KIND_SWITCH, "0")
    assert screen_rank.main_kinds_wanted(_Req(mechanics=["spell"])) == []


def test_kind_filter():
    skills = ["Spark", "Siege Cascade", "Skeletal Warrior"]
    assert screen_rank.kind_filter(CTX, skills, ["spell"]) == ["Spark"]
    assert screen_rank.kind_filter(CTX, skills, ["attack"]) == ["Siege Cascade"]
    assert screen_rank.kind_filter(CTX, skills, ["spell", "attack"]) == skills  # no one skill has both: unchanged


def test_run_screens_only_spell_mains_for_a_spell_request(monkeypatch):
    """COV80's bt5 shape (Blood Mage, spells required, no main): every screened setup's main carries Spell; with the
    switch off, attacks are screened too."""
    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    monkeypatch.setenv("POE2_SCREEN_TWO_PASS", "0")
    request = {"schema_version": 1, "name": "bt5", "level": 90, "main_skill": None, "ascendancies": ["Blood Mage"],
               "require": {"mechanics": ["spell"]},
               "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}

    def screened() -> tuple[list[dict], object]:
        run = run_module.Run(BuildRequest(**request), seconds=60.0, workers=1)
        seen: list[dict] = []

        class Pool:
            def run_tasks(self, tasks, should_cancel=None, on_progress=None, on_result=None):
                for _, args in tasks:
                    seen.extend(args["skeletons"])
                return [[] for _ in tasks]

        run.skeletons(Pool())
        return seen, run

    on, run = screened()
    assert on and all(screen_rank.carries(run.ctx, s["main_skill"], "spell") for s in on)
    assert any(n.startswith("Spell required: the central skill") for n in run.notes)
    monkeypatch.setenv(screen_rank.MAIN_KIND_SWITCH, "0")
    off, _ = screened()
    assert any(not screen_rank.carries(run.ctx, s["main_skill"], "spell") for s in off) and len(off) > len(on)
