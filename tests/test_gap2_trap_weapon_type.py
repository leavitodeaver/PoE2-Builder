"""GAP2 G2-05: 1.0's Trap weapon (1.0.0 line 84) is a weapon type requests, owned items and required items may name."""
import pytest

from builder.data import WEAPON_TYPES, GameData
from builder.request.owned import read_item


@pytest.fixture(scope="module")
def data() -> GameData:
    try:
        return GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")


def test_trap_is_a_weapon_type_under_1_0_only(data, monkeypatch):
    assert "TrapTool" in WEAPON_TYPES
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr("builder.data.rules._preview", False)
    types = data.weapon_types
    assert {"TrapTool", "Dagger", "One Hand Sword", "Two Hand Sword"} <= set(types)
    assert not {"Claw", "Flail", "One Hand Axe"} & (set(types) - set(data.item_classes))  # stays-out classes add nothing
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "TrapTool" not in data.weapon_types  # 0.5: PoB's dump has no trap base, the rules release none


def test_an_owned_trap_reads_as_a_two_handed_weapon(data, monkeypatch):
    from builder import preview

    monkeypatch.delenv("POE2_RULES", raising=False)
    with_traps = preview.add_bases(GameData(data.dir))  # the preview's two trap bases (hidden, two-handed)
    read = read_item("Rarity: Rare\nDoom Snare\nSpike Trap\n--------\nItem Level: 80\n", with_traps)
    assert not read.error, read.error
    assert read.type == "TrapTool" and read.slots == ["Weapon 1"]
