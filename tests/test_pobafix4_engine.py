"""POBAFIX4 on real PoB: rank 449 ("Lose N% of maximum Life on Kill" in the Life sustain) and rank 647 (crit-only Poison
Magnitude taken off the non-crit Poisons)."""
from __future__ import annotations

import faulthandler

import pytest

LIFE_LOSS = "Lose 2% of maximum Life on Kill"
CRIT_POISON = "35% increased Magnitude of Poison you inflict with Critical Hits"


def _rare(base: str, *lines: str) -> str:
    return "\n".join(["Rarity: RARE", "Test Piece", base, "Implicits: 0", *lines])


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _spark(engine, slot: str, base: str, kind: str, raw: str, main: str = "Spark"):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, ItemOption, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill=main))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.equip(slot, ItemOption(name="Test Piece", base=base, type=kind, sub_type=None, raw=raw, unique=False,
                                 price=0.0, confidence="found", level=1))
    for _ in range(3):
        search.settle()
    return search, build


def test_lose_life_on_kill_reaches_the_life_sustain(engine):
    search, build = _spark(engine, "Amulet", "Crimson Amulet", "Amulet", _rare("Crimson Amulet", LIFE_LOSS))
    raw = build.call("stats", fields=["Life", "LifeOnKill"])
    stats = dict(build.stats)
    kills = getattr(build, "kills", None) or (0.0, 0.0, "")
    print("LIFE ON KILL PoB", raw, "kills", kills, "ours", {k: stats.get(k) for k in ("LifeOnKillRecovery",
                                                                                     "LifeLostOnKill")})
    life = float(raw["Life"])
    assert float(raw["LifeOnKill"]) == pytest.approx(-0.02 * life, abs=1.0)  # PoB's parse: a negative LifeOnKill
    assert float(stats.get("LifeOnKillRecovery") or 0.0) == pytest.approx(0.0, abs=1e-6)
    total = float(kills[1] or 0.0)
    assert float(stats.get("LifeLostOnKill") or 0.0) == pytest.approx(-0.02 * life * total, rel=0.05, abs=1e-6)


def test_crit_poison_magnitude_only_on_crit_poisons(engine):
    from builder.search import pobafix4

    fields = ["PoisonDPS", "PoisonMagnitudeEffect", *pobafix4.CRIT_FIELDS]
    base = ["Adds 100 to 200 Physical Damage to Attacks", "100% chance to Poison on Hit"]
    _, plain_build = _spark(engine, "Amulet", "Gold Amulet", "Amulet", _rare("Gold Amulet", *base), main="Sunder")
    plain = plain_build.call("stats", fields=fields)
    _, lined_build = _spark(engine, "Amulet", "Gold Amulet", "Amulet", _rare("Gold Amulet", *base, CRIT_POISON),
                            main="Sunder")
    lined = lined_build.call("stats", fields=fields)
    share = pobafix4.noncrit_share("Poison", lined)
    print("CRIT POISON plain", plain, "lined", lined, "non-crit share", share)
    assert float(plain.get("PoisonDPS") or 0.0) > 0, plain
    # PoB alone: +35% on every Poison; with ours: +35% x the crit share only
    assert float(lined["PoisonMagnitudeEffect"]) == pytest.approx(
        float(plain["PoisonMagnitudeEffect"]) + 0.35 * (1 - share), abs=0.01)


def test_flat_taken_from_attack_hits_at_the_bosss_mix(engine):
    """Ranks 139 / 456: PoB's "Average" takes "-40 Physical Damage taken from Attack Hits" at 1/2 (-20 a hit); the
    default worst-case pinnacle takes the reduction at the lowest attack share (Zarokh's 28%: -11.2)."""
    line = "-40 Physical Damage taken from Attack Hits"
    # (one engine: read each build before the next is made)
    _, plain_build = _spark(engine, "Amulet", "Gold Amulet", "Amulet", _rare("Gold Amulet", "+10 to Strength"))
    plain = plain_build.call("stats", fields=["PhysicaltakenFlat"])
    _, lined_build = _spark(engine, "Amulet", "Gold Amulet", "Amulet", _rare("Gold Amulet", "+10 to Strength", line))
    lined = lined_build.call("stats", fields=["PhysicaltakenFlat"])
    print("ATTACK FLAT plain", plain, "lined", lined)
    assert float(lined["PhysicaltakenFlat"]) - float(plain.get("PhysicaltakenFlat") or 0.0) == pytest.approx(
        -40 * 0.28, abs=0.5)
