"""SEARCHD8: the open main-skill screen's relevance order (builder/search/screen_order.py). No PoB engine."""
from __future__ import annotations

import random
from types import SimpleNamespace

import pytest

from builder.search import screen_order


def fake_ctx(lines=(), mechanics=(), skills=None):
    """A request whose ascendancy has `lines`, and candidate skills {name: skill types}."""
    skills = skills or {"Ice Nova": ["Spell", "Cold", "Nova", "Damage"], "Boneshatter": ["Attack", "Melee", "Slam",
                                                                                      "Damage"],
                        "Spark": ["Spell", "Lightning", "Projectile", "Damage"], "Fireball": ["Spell", "Fire", "Damage"]}
    tree = {"nodes": [{"id": 1, "ascendancy": "Asc", "stats": list(lines)}], "classes": []}
    request = SimpleNamespace(require=SimpleNamespace(passives=[], uniques=[], augments=[], supports=[],
                                                      mechanics=list(mechanics)),
                              owned_uniques=[], weapon_unique=None, owned_items=[], seed_code=None, class_name="Cls")
    return SimpleNamespace(data=SimpleNamespace(tree=tree, uniques=[], augments=[], runes=[]), request=request,
                           gems={n: {"tags": []} for n in skills}, skill_types=lambda n: skills.get(n, []),
                           class_of={"Asc": "Cls"})


def setups():
    return [(name, i) for name in ("Ice Nova", "Boneshatter", "Spark", "Fireball") for i in range(2)]


def test_off_is_the_old_seeded_shuffle(monkeypatch):
    monkeypatch.delenv(screen_order.SWITCH, raising=False)
    old = setups()
    random.Random(0).shuffle(old)
    assert screen_order.order(setups(), lambda s: s[0], fake_ctx(["Cold Spells deal more damage"]), "Asc")[0] == old


def test_on_keeps_every_setup_once_and_draws_relevant_ones_earlier(monkeypatch):
    """Floor share and no repeats: every setup is in the order exactly once; over many seeds, the skill the request's
    lines name ("Cold", "Nova") comes first on average, and one with no relevance still comes first sometimes."""
    monkeypatch.setenv(screen_order.SWITCH, "1")
    ctx = fake_ctx(["Cold Spells deal 30% more damage", "Nova Spells have 20% increased Area of Effect"])
    rel = screen_order.relevance(ctx, ["Ice Nova", "Boneshatter", "Spark", "Fireball"], "Asc")
    assert rel["Ice Nova"] == 1.0 and rel["Boneshatter"] < 0.5  # (a little through KeywordPopups definitions)
    firsts = []
    for seed in range(400):
        order, _ = screen_order.order(setups(), lambda s: s[0], ctx, "Asc", seed=seed)
        assert sorted(order) == sorted(setups())
        firsts.append(order[0][0])
    assert firsts.count("Ice Nova") > firsts.count("Spark") > 0
    assert firsts.count("Boneshatter") > 0  # (the floor share: never dropped)


def test_no_profile_falls_back_to_the_shuffle(monkeypatch):
    monkeypatch.setenv(screen_order.SWITCH, "1")
    old = setups()
    random.Random(3).shuffle(old)
    assert screen_order.order(setups(), lambda s: s[0], fake_ctx([]), "Asc", seed=3)[0] == old


@pytest.mark.parametrize("term,expected", [("RequiresShield", "requires shield"), ("grants_active_skill",
                                                                                   "grants active skill"),
                                           ("AreaSpell", "area spell")])
def test_terms_read_as_words(term, expected):
    assert screen_order.canonical(term) == expected


def test_a_required_mechanic_weighs_in(monkeypatch):
    monkeypatch.setenv(screen_order.SWITCH, "1")
    rel = screen_order.relevance(fake_ctx([], mechanics=["Projectile"]), ["Ice Nova", "Boneshatter", "Spark",
                                                                          "Fireball"], "Asc")
    assert rel["Spark"] == 1.0 and rel["Fireball"] == 0.0


def test_run_orders_the_open_screen_by_relevance_when_switched_on(monkeypatch):
    """Run.skeletons with POE2_SCREEN_RELEVANCE on: the same setups as with it off (none dropped, none twice), a note
    names the most relevant skills, and a Stormweaver request requiring a Cold mechanic draws its Cold spells earlier
    on average than with the switch off."""
    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    open_request = {"schema_version": 1, "name": "open", "level": 99, "main_skill": None, "class_name": "Sorceress",
                    "ascendancies": ["Stormweaver"], "require": {"mechanics": ["Cold"]},
                    "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}

    def handed_out(on: bool) -> tuple[list[dict], list[str]]:
        if on:
            monkeypatch.setenv(screen_order.SWITCH, "1")
        else:
            monkeypatch.delenv(screen_order.SWITCH, raising=False)
        run = run_module.Run(BuildRequest(**open_request), seconds=60.0, workers=1)
        seen: list[dict] = []

        class Pool:
            def run_tasks(self, tasks, should_cancel=None, on_progress=None, on_result=None):
                for _, args in tasks if not seen else []:  # (SEARCHB46: the screen's own call, not its extension)
                    seen.extend(args["skeletons"])
                return [[] for _ in tasks]

        run.skeletons(Pool())
        return seen, run.notes

    off, _ = handed_out(False)
    on, notes = handed_out(True)
    key = lambda s: (s["main_skill"], s.get("weapon"), s.get("sub"), s.get("offhand"), s.get("granted_by"))  # noqa: E731
    assert sorted(map(key, on)) == sorted(map(key, off)) and len(set(map(key, on))) == len(on)
    assert any(n.startswith("The skill screen drew its setups by how much damage") for n in notes)
    ctx = run_module.Run(BuildRequest(**open_request), seconds=60.0, workers=1).ctx
    # (SEARCHD13) over 20 draws, not the run's one: one draw's mean place of ~48 Cold setups among ~577 varies by ~15
    # places, about the order's own pull (~20); on main 1460de3ed's 1.0 setup list the run's one draw fell the wrong way
    # (276 vs 266) while 42 of 50 draws put the Cold setups earlier (44 of 50 under POE2_RULES=0.5)
    cold_skills = {s["main_skill"] for s in off if "Cold" in (ctx.skill_types(s["main_skill"]) or [])}
    assert cold_skills

    def mean_cold(setups: list[dict]) -> float:
        places = [i for i, s in enumerate(setups) if s["main_skill"] in cold_skills]
        return sum(places) / len(places)

    monkeypatch.setenv(screen_order.SWITCH, "1")
    rel = screen_order.relevance(ctx, sorted({s["main_skill"] for s in off}), "Stormweaver")
    drawn, shuffled = [], []
    for seed in range(20):
        drawn.append(mean_cold(screen_order.order(off, lambda s: s["main_skill"], ctx, "Stormweaver", seed=seed, rel=rel,
                                                  weapon_of=lambda s: s.get("weapon"))[0]))
        plain = list(off)
        random.Random(seed).shuffle(plain)
        shuffled.append(mean_cold(plain))
    assert sum(drawn) / len(drawn) < sum(shuffled) / len(shuffled)
