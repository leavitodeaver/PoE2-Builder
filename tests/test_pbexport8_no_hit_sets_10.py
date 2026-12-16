"""PBEXPORT8 (GEM10's 'FOR conditions.py owner'; a possible OVERCOUNT checked): every PLAYER stat set of the live 1.0 overlay
that carries display_statset_no_hit_damage and sits beside other sets (so the set choice could score it) is reviewed:
blocked (conditions.NO_HIT_STAT_SETS, under engine/data10_patch.lua's label renames), handled as a plain part
(models.NO_HIT_PLAIN), a no-damage set, or a set PoB scores as the game deals it (probes POE2T29500 / 29501, game
27404403). A new overlay that adds a carrier fails here until someone looks at it. Pure (reads the data files only)."""
import re

import pytest

from builder.pob import data10
from builder.search import conditions, models

# The labels engine/data10_patch.lua's LABELS_10 gives back to the 0.5 names (the names the code reads)
RENAMED = {("GasArrowPlayer", "Gas Cloud"): "Poison Cloud", ("ToxicGrenadePlayer", "Gas Cloud"): "Poison Cloud",
           ("GasShotSkeletonSniperMinion", "Gas Cloud"): "Poison Cloud"}
# Sets PoB scores as the game deals them, with the probe that showed it (POE2T29500, level 20, a bare Normal bow):
# Tornado / Vines: the Impact's own hit (identical TotalDPS) + the set's DoT = the whole skill (MECH79's choice kept);
# Poison Burst: the Arrow's hit (17.01, identical) + the burst's Poison 14.63 = the game's pair (GEM74's POE2T12326
# on 0.5, the same in 1.0). Buff: base_deal_no_damage or no damage stat (0 DPS: Herald of Ice, Midnight Zenith).
REVIEWED_CHOICE = {("TornadoShotPlayer", "Tornado"), ("BlazingVortexPlayer", "Tornado"), ("VineArrowPlayer", "Vines"),
                   ("PoisonBurstArrowPlayer", "Poison Burst"), ("HeraldOfIcePlayer", "Buff"),
                   ("MidnightStarPlayer", "Buff")}
# Blocked by a commit on another lane's branch that isn't on main yet (16 Dec): GEM10's ba8cf597b (gem-10) adds
# NO_HIT_STAT_SETS["Stealth"] = {"Ethereal Knives"} (GEM10's POE2T28002: PoB scores the Stealth set as hits, OVER x2).
# Drop the row once it is on main.
PENDING = {("EtherealKnivesPlayer", "Stealth"): "GEM10 ba8cf597b"}
# Minions' own skills: never the player's main group's set choice (sniper_gas_arrow_model owns the Skeletal Sniper's)
MINION_SKILLS = {"GasShotSkeletonSniperMinion"}


def _carriers(folder):
    out = []
    for path in sorted(folder.glob("*.lua")):
        text = path.read_text(encoding="utf-8", errors="replace")
        parts = re.split(r'^skills\["([^"]+)"\] = \{', text, flags=re.M)
        for i in range(1, len(parts), 2):
            sid, body = parts[i], parts[i + 1]
            name = re.search(r'^\tname = "([^"]*)"', body, re.M)
            sets = re.split(r'^\t\t\[\d+\] = \{\n\t\t\tlabel = "([^"]*)"', body, flags=re.M)
            labels = sets[1::2]
            for label, sbody in zip(sets[1::2], sets[2::2]):
                head = sbody.split("\n\t\t\tlevels = {", 1)[0]
                if "display_statset_no_hit_damage" in head and len(labels) > 1:
                    out.append((sid, name.group(1) if name else "", label))
    return out


def test_every_multi_set_no_hit_carrier_in_the_overlay_is_reviewed():
    folder = data10.overlay_dir()
    if folder is None or not (folder / "Data" / "Skills").is_dir():
        pytest.skip("no 1.0 overlay installed")
    carriers = _carriers(folder / "Data" / "Skills")
    assert carriers, "the sweep found nothing: the overlay's file layout changed"
    unreviewed = []
    for sid, name, label in carriers:
        label = RENAMED.get((sid, label), label)
        if sid in MINION_SKILLS or (sid, label) in REVIEWED_CHOICE:
            continue
        if name in conditions.NO_HIT_STAT_SETS.get(label, set()):
            continue
        if models.NO_HIT_PLAIN.get(name) == label:
            continue
        if (sid, label) in PENDING:  # (blocked on another lane's branch, not on main yet: the manager's train)
            continue
        unreviewed.append((sid, name, label))
    assert not unreviewed, f"new display_statset_no_hit_damage sets to review (probe how PoB scores them): {unreviewed}"


def test_the_renames_this_test_assumes_are_the_patch_files():
    from pathlib import Path
    patch = (Path(__file__).resolve().parents[1] / "engine" / "data10_patch.lua").read_text(encoding="utf-8")
    for (sid, new), old in RENAMED.items():
        assert re.search(r'%s = \{[^}]*\["%s"\] = "%s"' % (sid, re.escape(new), re.escape(old)), patch), sid
