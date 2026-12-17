"""GEMR18 (AUDIT100 A67-389, the HOLD on cca1eaf2e): Liberator's Chariot as the main skill is gated by its 100 Glory
(models.GLORY_MAIN_ONLY), paid by the build's other Attack hits, and the Knight's side Chariot isn't added on top."""
from types import SimpleNamespace

from builder.preview import knight
from builder.search import models

CHARIOT = models.Skill(name="Liberator's Chariot", group=1, attack=True)
OTHER = models.Skill(name="Boneshatter", group=1, attack=True)
PHYS = {"Speed": 1.0, "HitChance": 100, "PhysicalHitAverage": 1000, "_texts": []}


def row(name, hits, index, **kw):
    return {"name": name, "index": index, "hits": hits, "how": f"{name} {hits:.2f} hits/s", **kw}


def plan(main, stats):
    return models.glory_plan(["Liberator's Chariot"], stats, main, [], [])


def test_chariot_main_needs_glory_from_the_other_attack_hits():
    """The overlay's MountedChargePlayer: 100 Glory a use, 100% of Monster Power an Attack hit, 50% less from a Unique:
    10 a hit on the boss. Its own hits are left out (self_main), so no other Attack source: 0 uses, not at will."""
    assert models.glory_row("Liberator's Chariot", CHARIOT) == (100, {"attack hit": 10.0})
    alone, _ = plan(CHARIOT, PHYS)
    assert alone.get("Liberator's Chariot", (0.0, 0.0))[0] == 0.0
    fed, how = plan(CHARIOT, {**PHYS, models.GLORY_ROWS: [row("Sunder", 1.0, 2, types=["Physical"], attack=True)]})
    uses = fed["Liberator's Chariot"][0]
    assert 0 < uses <= 0.1 + 1e-9  # (at most 1 hit/s x 10 Glory / 100 a use, less the 0.5 s rule's lost gains)
    assert "Sunder" in how


def test_chariot_not_a_glory_skill_as_a_side_skill():
    """A side Chariot is the Knight's (knight.chariot_spend): glory_plan doesn't plan it a second time."""
    assert models.glory_row("Liberator's Chariot", OTHER) is None
    side, _ = plan(OTHER, {**PHYS, models.GLORY_ROWS: [row("Sunder", 1.0, 2, types=["Physical"], attack=True)]})
    assert "Liberator's Chariot" not in side
    assert "Liberator's Chariot" not in models.GLORY_SKILLS


def test_knight_side_chariot_skipped_when_the_chariot_is_the_main(monkeypatch):
    """One Chariot, main OR side: chariot_spend returns no side charges when the Chariot is the main."""
    monkeypatch.setattr(knight, "is_knight", lambda build: True)
    monkeypatch.setattr(knight, "allocation", lambda build: {"nodes": ["Glorious Entrance"]})
    monkeypatch.setattr(knight, "_tags", lambda build, name: {"attack"})
    stats = {"Speed": 2.0, "HitChance": 100}
    build = SimpleNamespace()
    main = knight.chariot_spend(build, "Liberator's Chariot", stats, texts=[])
    assert main["uses"] == 0.0 and main.get("main")
    side = knight.chariot_spend(build, "Boneshatter", stats, texts=[])
    assert side["uses"] > 0
