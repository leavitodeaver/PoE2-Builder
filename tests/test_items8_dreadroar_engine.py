"""ITEMS8 (real PoB): Dreadroar on Boneshatter + Infernal Cry: the Rage lost at each Warcry gives PoB more Empowered
Attacks (ExtraEmpoweredAttacks BASE through the bridge's useRates warcryEmpowers), and the note says the Rage held fell."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, ItemOption, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

DREAD = ("Rarity: Unique\nDreadroar\nBloodstone Amulet\nImplicits: 1\n+35 to maximum Life\n"
         "Adds 10 to 20 Physical Damage to Attacks\n35% increased Armour\n+70 to maximum Life\n"
         "35% increased Stun Buildup\nLose all Rage when you use a Warcry to empower 1 additional Attack per 15 Rage Lost\n")
# (ITEMS10, TRAINFIX_12DEC (5)) the Mana line lets this bare level-90 build pay for its attacks: under R10 MODEL17's
# Mana cost cap (assumptions.main_time_share x main_use_cut, on TRAIN179) it paid for 25.5% of Boneshatter's uses, so
# its melee hits (0.11/s, not 0.41/s) built 3.7 Rage a Warcry and Dreadroar's floor(Rage / 15) read 0: the cap working,
# not Dreadroar (probes POE2T24112-24116, scratch/items10/probe_dread.py)
RING = "Rarity: Rare\nProbe Band\nIron Ring\nGain 5 Rage on Melee Hit\n500% increased Mana Regeneration Rate\n"


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_dreadroar_empowers_per_rage_lost(engine):
    payload = make_payload(BuildRequest(main_skill="Boneshatter", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = build.set_group(gems=[{"name": "Infernal Cry", "level": 20, "quality": 0}])
    search.settle()
    plain = build.call("useRates", indices=[group["index"]])["rates"][0]["warcryEmpowers"]
    for slot, raw, name, base, kind in (("Ring 1", RING, "Probe Band", "Iron Ring", "Ring"),
                                        ("Amulet", DREAD, "Dreadroar", "Bloodstone Amulet", "Amulet")):
        build.call("equip", slot=slot, raw=raw, fields=[])
        build.equipped[slot] = ItemOption(name, base, kind, None, raw, False, None, "found", 42)
    build.refresh()
    search.settle()
    search.resolve()  # (build.dreadroar is a round behind: one more resolve reads it)
    got = getattr(build, "dreadroar", None)
    print("DREAD", got)
    note = next(n for n in search.assumptions.active if str(n.get("label", "")).startswith("Dreadroar"))
    print("NOTE", note)
    row = build.call("useRates", indices=[group["index"]])["rates"][0]
    print("ROW", row.get("name"), row.get("warcryEmpowers"), row.get("warcryPowerPer"))
    assert got is not None and got[1] > 0 and got[0] > 0
    extra = note["value"]
    assert extra == int(got[0] // 15)
    # PoB's own count for Infernal Cry (one per warcryPowerPer of the boss's Power) plus the extra
    assert extra >= 1 and row["warcryEmpowers"] == pytest.approx(plain + extra)
