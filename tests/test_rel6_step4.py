"""(REL6, RELEASE_DAY step 6 step 4) The fixed trade samples re-fitted on Conquerors of Wraeclast (16 Dec 2026): the
jewel version floors and The Adorned's rolls under 1.0, 0.5's kept for 0.5 requests. Pure: no game data, no PoB."""

from __future__ import annotations

from builder.search import jewels


def test_1_0_uses_the_conquerors_floors(monkeypatch) -> None:
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert jewels.version_floors()["Voices"][2] == 158.0
    assert jewels.adorned_rolls() == {100: 4.0, 127: 150.0}
    # every 1.0 floor says where it came from; the unlisted 3 / 4 socket copies say they kept the old floor
    assert set(jewels.VERSION_FLOOR_NOTES_10["Voices"]) == set(jewels.VERSION_FLOORS_10["Voices"])
    assert all("no listing on this league: price unknown" in jewels.VERSION_FLOOR_NOTES_10["Voices"][n] for n in (3, 4))


def test_0_5_keeps_the_forbidden_rites_floors(monkeypatch) -> None:
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert jewels.version_floors()["Voices"] == {2: 1418.0, 3: 13900.0, 4: 115000.0}
    assert jewels.adorned_rolls() == {100: 20.0, 130: 60.0}


def test_a_floor_never_falls_with_more_sockets() -> None:
    for floors in (jewels.VERSION_FLOORS, jewels.VERSION_FLOORS_10):
        prices = [floors["Voices"][n] for n in sorted(floors["Voices"])]
        assert prices == sorted(prices)


def test_influence_samples_follow_the_rules(monkeypatch) -> None:
    """(REL6) The influence-rune cross-check samples: 1.0 reads Conquerors' (16 Dec; counts of listings carrying the rune
    AND the stat), 0.5 keeps Forbidden Rites' (19 Nov). Only runes whose every sampled mod has LIQUID+ listings count as
    supplied by the market; the headline price stays the craft route either way."""
    from types import SimpleNamespace

    from builder.search import influence

    monkeypatch.setenv("POE2_RULES", "1.0")
    assert set(influence.market_samples()) == set(influence.MARKET_SAMPLES)
    assert all(len(influence.MARKET_SAMPLES_10[r]) == len(influence.MARKET_SAMPLES[r]) for r in influence.MARKET_SAMPLES)
    assert [r for r in influence.MARKET_SAMPLES_10 if influence.supplied(r)] == ["Kolr's Hunt", "Katla's Gloom"]
    affix = SimpleNamespace(influence="decay", lines=("Ignite",))
    price, steps = influence.market_price("Katla's Gloom", 0.05, [affix])
    assert price == 1.0 and "16 Dec, Conquerors of Wraeclast" in steps[0]
    assert influence.market_price("Thrud's Might", 0.05, [affix]) == (None, [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert influence.supplied("Vorana's Carnage") and not influence.supplied("Thrud's Might")
    assert "19 Nov" in influence.market_price("Katla's Gloom", 0.05, [affix])[1][0]
