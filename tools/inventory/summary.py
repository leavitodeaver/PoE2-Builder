"""Counts for the inventory's summary, from everything.tsv (INVENTORY1).

    python tools/inventory/summary.py <PoB dump folder> <out dir>

Writes into <out dir>:
  numbers.md       states per kind, the three columns, where the old check's thrown-out groups landed
  overcounts.tsv   every wording whose row says we may count too much, most carriers first
  open.tsv         every stat of the player's own side that isn't counted or only partly, by topic, most carriers first
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from builder.ledger import coverage  # noqa: E402

csv.field_size_limit(10**8)
STATES = ["COUNTED", "PARTLY", "CARRIED", "NOT COUNTED", "NOT OFFERED", "NOT OBTAINABLE NOW"]
GROUPS = [  # plain name, kinds
    ("Skills you use (active, spirit, meta, from items)", {"active skill", "spirit gem", "meta gem", "item or passive skill", "player skill without a gem"}),
    ("Support gems, lineage ones too", {"support gem", "lineage support"}),
    ("Gem quality", {"quality"}),
    ("Alternate quality (Gemling)", {"alternate quality"}),
    ("Skills of your minions", {"minion skill"}),
    ("Item bases and their built-in lines", {"base item", "base item implicit", "base implicit modifier", "flask or charm base", "flask or charm base implicit"}),
    ("Uniques' lines", {"unique"}),
    ("Special modifiers (uniques, implicits and others)", {"unique or implicit modifier", "other modifier"}),
    ("Rolls on rare gear", {"item modifier"}),
    ("Rolls on jewels, flasks and charms", {"jewel modifier", "flask or charm modifier"}),
    ("Essence, desecrated, corruption, influence, Genesis, coin, expedition", {"essence modifier", "desecrated modifier", "corruption modifier", "influence modifier", "Genesis Tree modifier", "coin modifier (Prospero)", "expedition modifier"}),
    ("Runes, soul cores, idols, eyes", {"socketable (Rune)", "socketable (SoulCore)", "socketable (Idol)", "socketable (AbyssalEye)", "socketable (CongealedMist)"}),
    ("Passive tree and ascendancies", {"small passive", "notable", "keystone", "ascendancy passive", "passive choice", "jewel socket"}),
    ("Timeless jewel passives", {"Timeless jewel passive"}),
    ("Quest rewards", {"quest reward"}),
    ("Buffs and debuffs in the game's list", {"buff or debuff"}),
    ("Keywords", {"keyword"}),
    ("Boss presets and bosses", {"boss preset", "boss in the game"}),
    ("The bosses' own skills", {"boss skill"}),
    ("Monster modifiers", {"monster modifier"}),
    ("Maps: modifiers, tablets, atlas, content, ground, shrines, chests", {"map modifier", "tablet modifier", "atlas passive", "atlas modifier", "map fragment modifier", "map item", "map item implicit", "map content", "ground effect", "shrine", "chest modifier", "strongbox modifier", "Genesis Tree or other passive"}),
    ("Trials (Sekhemas, Chaos)", {"relic modifier (Sekhemas)", "Trial of Chaos modifier", "Trial of the Sekhemas effect"}),
]
PLAYER = set().union(*(k for n, k in GROUPS[:15]))
INNER = re.compile(r"^(?:quality_display|dummy_display|display_(?!skill|minion)|is_|skill_is|can_|should_|play_|no_)|animation|_visual|_art_|art_variation|aim(?:ing)?_|_aim|placement|_angle|_acceleration|_height|turn_rate|targeting|show_|_is_gem|console|hide_|_offset|_vfx|collision|_spacing|pathing|_statset|usable_|_epk|attack_in_place|_range_indicator|skill_cannot_|cannot_be_used|_ui_|tooltip|override_turn|travel_|_delay_|spread_|ballistic|_variation", re.I)
TOPICS = [
    ("inner switches (aim, look, placement, what the game's own script needs)", INNER),
    ("finding items, gold, experience, looks", re.compile(r"rarity|quantity|gold|experience|light_radius|character size|actor_scale|drop|fishing|Item Quality|Sprint", re.I)),
    ("charges, Rage, infusions and other stacks", re.compile(r"charge(?!d)|\brage|_rage|infusion|combo|glory|volatility|valour|tailwind|_stack|stacks of|seal", re.I)),
    ("Stealth, Darkness, traps, Paralysis (the new Assassin)", re.compile(r"stealth|darkness|nightguard|shadowcloak|darkguard|trap|paralys|neurotoxin|readied|shade", re.I)),
    ("curses, marks, exposure, Withered and other debuffs", re.compile(r"curse|\bmark|_mark|exposure|wither|hinder|maim|blind|weakness|intimidat|daze|hobble|debuff|taunt", re.I)),
    ("ailments, bleeding, poison, Impale", re.compile(r"ignite|shock|chill|bleed|poison|ailment|corrupted.blood|incision|electrocut|impale|flammab|brittle|burning", re.I)),
    ("Stun, Freeze, Pin and armour break", re.compile(r"stun|freeze|frozen|\bpin|_pin|knock|immobil|break|broken|slow", re.I)),
    ("minions, companions and totems", re.compile(r"minion|companion|totem|skeleton|zombie|spectre|golem|beast|summon|offering|raven|spider|wolf|ballista|allies|ally", re.I)),
    ("triggers and Energy", re.compile(r"trigger|energy_g|energy gained|_energy_|invocation|cast_on|cast_when|cooldown", re.I)),
    ("your recovery (Life, Mana, flasks, charms, leech)", re.compile(r"recover|regenerat|leech|flask|charm|recoup|on_kill|gain_x_life|remnant|per_target", re.I)),
    ("your defences", re.compile(r"resist|armour|evasion|energy.shield|\bward|_ward|block|deflect|parry|parried|guard|damage.taken|taken|dodge|avoid|immun|threshold|life|jade|physical_damage_reduction", re.I)),
    ("costs, Mana, Spirit and reservation", re.compile(r"mana|cost|spirit|reserv|requirement", re.I)),
    ("crits", re.compile(r"crit", re.I)),
    ("reach: area, projectiles, strikes, duration", re.compile(r"area|radius|projectile|pierce|chain|fork|split|strike_range|melee_range|duration|_ms\b|_ms_|distance|number_of|wall|aftershock|limit", re.I)),
    ("speed", re.compile(r"speed|velocity|frequency|interval", re.I)),
    ("damage", re.compile(r"damage|dps|hit|penetrat|convert|gain_as", re.I)),
]
OVER = re.compile(r"OVERCOUNT|\bCONDITION:|WRONG-SCOPE|only notes that this can happen|\bVALUE:")


def topic(r: dict) -> str:
    if r["stat"] and not r["line"] and INNER.search(r["stat"]):
        return TOPICS[0][0]
    text = r["stat"] + " " + r["line"]
    return next((n for n, p in TOPICS[1:] if p.search(text)), "everything else")


def main(dump: Path, out: Path) -> None:
    with open(out / "everything.tsv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))
    md = []

    def table(head: list, body: list) -> None:
        md.append("| " + " | ".join(map(str, head)) + " |")
        md.append("|" + "---|" * len(head))
        md.extend("| " + " | ".join(f"{x:,}" if isinstance(x, int) else str(x) for x in b) + " |" for b in body)
        md.append("")

    grouped = {k: n for n, ks in GROUPS for k in ks}
    by, distinct, ctx = defaultdict(Counter), defaultdict(lambda: defaultdict(set)), defaultdict(lambda: defaultdict(Counter))
    for r in rows:
        g = grouped.get(r["kind"], "Leftovers of Path of Exile 1 in the files" if r["kind"].startswith("PoE1") else r["kind"])
        by[g][r["state"]] += 1
        distinct[g][r["state"]].add(r["stat"] or r["line"] or r["name"])
        if r["obtain"] != "no":
            for c in ("boss", "boss_adds", "mapping"):
                ctx[g][c][r[c]] += 1
    order = [n for n, _ in GROUPS] + [g for g in by if g not in {n for n, _ in GROUPS}]
    md.append("## Rows (a skill's, item's or passive's own stat is one row)\n")
    table(["Kind", *STATES, "all"], [[g, *(by[g][s] for s in STATES), sum(by[g].values())] for g in order]
          + [["ALL", *(sum(by[g][s] for g in order) for s in STATES), len(rows)]])
    md.append("## Different stats (the same stat on many things counts once a state)\n")
    table(["Kind", *STATES], [[g, *(len(distinct[g][s]) for s in STATES)] for g in order]
          + [["ALL", *(len(set().union(*(distinct[g][s] for g in order))) for s in STATES)]])
    md.append("## A boss alone, a boss with adds, mapping (what a player can get now; counted / partly / carried / not)\n")
    short = ["COUNTED", "PARTLY", "CARRIED", "NOT COUNTED"]
    table(["Kind", "boss alone", "boss with adds", "mapping"],
          [[g, *(" / ".join(f"{ctx[g][c][s]:,}" for s in short) for c in ("boss", "boss_adds", "mapping"))] for g in order if ctx[g]["boss"]])
    side = Counter()
    for r in rows:
        if r["kind"] in PLAYER and r["obtain"] != "no":
            side[r["state"]] += 1
    md.append(f"Your own side (skills, gear, passives) that a player can get now: {dict(side)}\n")
    pr = Counter((r["state"], r["proof"]) for r in rows if r["state"] in ("COUNTED", "PARTLY") and r["kind"] in PLAYER)
    md.append(f"How it is known, your own side: { {' / '.join(k): v for k, v in pr.most_common()} }\n")

    # --- where the old check's groups landed ---
    tmpl = coverage.template
    mine_t, mine_g = defaultdict(Counter), {}
    for r in rows:
        if r["line"]:
            mine_t[tmpl(r["line"])][r["state"]] += 1
            for x in r["line"].split(" | "):
                mine_t[tmpl(x)][r["state"]] += 0 if x == r["line"] else 1
        if r["part"] and r["stat"]:
            mine_g[r["part"].split(":")[0], r["stat"]] = r["state"]
    land = defaultdict(Counter)
    for x in json.loads((dump / "coverage-report.json").read_text(encoding="utf-8"))["records"]:
        if x["category"] == "gem-stat":
            st = mine_g.get((x["group"], x["line"]))
        else:
            c = mine_t.get(tmpl(x["line"]))
            st = c.most_common(1)[0][0] if c else None
        st = st or "not matched to a row"
        if x["mechanic"] == "flavour":
            land["called flavour by the old check"][st] += 1
        if x["status"] == "ledger" and re.search(r"no effect", str(x["reason"]) + str(x["entry"]), re.I):
            land["called covered, with 'no effect' as the reason"][st] += 1
        land["old check: " + x["status"]][st] += 1
    md.append("## Where the old check's groups landed\n")
    cols = [*STATES, "not matched to a row"]
    table(["Old group", *cols], [[g, *(c[s] for s in cols)] for g, c in sorted(land.items())])

    # --- overcounts, and what is open on the player's side ---
    over, open_ = defaultdict(list), defaultdict(list)
    for r in rows:
        if r["obtain"] == "no" or r["kind"] not in PLAYER:
            continue
        if r["state"] in ("PARTLY", "CARRIED") and OVER.search(r["missing"]):
            over[tmpl(r["line"]) if r["line"] else r["stat"]].append(r)
        if r["state"] in ("PARTLY", "NOT COUNTED"):
            open_[r["stat"] or tmpl(r["line"])].append(r)
    with open(out / "overcounts.tsv", "w", encoding="utf-8", newline="\n") as f:
        f.write("carriers\tline or stat\texamples\twhat is wrong\tevidence\n")
        for k, rs in sorted(over.items(), key=lambda x: -len(x[1])):
            f.write("\t".join([str(len(rs)), (rs[0]["line"] or rs[0]["stat"])[:160], ", ".join(dict.fromkeys(r["name"] for r in rs[:60]))[:120], rs[0]["missing"][:260], rs[0]["evidence"][:160]]) + "\n")
    tops = defaultdict(lambda: [Counter(), 0, []])
    with open(out / "open.tsv", "w", encoding="utf-8", newline="\n") as f:
        f.write("topic\tcarriers\tstate\tstat\tline\texamples\tmissing\n")
        for k, rs in sorted(open_.items(), key=lambda x: (topic(x[1][0]), -len(x[1]))):
            t, st = topic(rs[0]), "NOT COUNTED" if any(r["state"] == "NOT COUNTED" for r in rs) else "PARTLY"
            unproven = st == "PARTLY" and all(r["proof"] == "none" for r in rs)
            tops[t][0]["NOT PROVEN" if unproven else st] += 1
            tops[t][1] += len(rs)
            tops[t][2].append((len(rs), rs[0]["line"] or rs[0]["stat"], st))
            f.write("\t".join([t, str(len(rs)), "NOT PROVEN" if unproven else st, rs[0]["stat"], rs[0]["line"][:160], ", ".join(dict.fromkeys(r["name"] for r in rs[:60]))[:120], rs[0]["missing"][:200]]) + "\n")
    md.append("## Your own side, still open, by topic (different stats)\n")
    table(["Topic", "not counted", "partly", "a model is said to read it, not proven", "rows"],
          [[t, c["NOT COUNTED"], c["PARTLY"], c["NOT PROVEN"], n] for t, (c, n, _) in sorted(tops.items(), key=lambda x: -x[1][1])]
          + [["ALL", *(sum(c[s] for c, _, _ in tops.values()) for s in ("NOT COUNTED", "PARTLY", "NOT PROVEN")), sum(n for _, n, _ in tops.values())]])
    md.append(f"Wordings that may count too much: {len(over)} (overcounts.tsv)\n")
    (out / "numbers.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:3]))
