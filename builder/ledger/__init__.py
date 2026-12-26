"""The correction ledger (PLAN.md §6): what Path of Building gets wrong or leaves out, as data.

Entries live in ledger/entries/*.yaml. A `pob_gap` entry translates a line PoB ignores into
modifier text PoB does calculate:

    id: tree-cast-speed-per-spell
    title: Cast Speed per different Spell cast recently
    kind: pob_gap
    match: '^(\\d+)% increased Cast Speed for each different Spell'   # regex on the ignored line
    replace: ['{1}% increased Cast Speed']                            # {n} = the match's groups
    confidence: community_confirmed      # verified_by_you | datamined | community_confirmed | reported | theory
    sources: ["..."]
    status: proposed                     # proposed | approved | rejected | retired

Numbers in `replace` may be arithmetic on groups g1, g2, ..., e.g. '{g1*3}', and are rounded to whole numbers
(PoB's parser reads whole percentages). A unique's rolled range like '(15-30)' is computed at both ends and
stays a range. Only proposed and approved entries apply; every number they touch is shown with an asterisk
and the entry's confidence.

Corrections that only hold together with something else use conditions:
    flag:Witchbane                 # this passive switches on condition "Witchbane"
    if:Witchbane 36% more Damage   # this line only counts while "Witchbane" is on
    share:JaggedGround 10% more Damage  # this line counts at the share of the fight "JaggedGround" holds
A condition is switched on by a passive's `flag:` line or by a `condition` entry naming the skills
that provide it (`skills`: regex on active skill and support gem names; `skill_text`: regex on
active skills' gem descriptions). A condition the fight decides only in part (the boss stands in the build's
Jagged Ground some of the time) is a share, not on / off: a `share:` line counts its full value x that share
(bridge applyLedger: value / 100 x Multiplier:LedgerShare<Name>, which assumptions.ledger_conditions sets to the share
in whole percent; COV11). Conditional lines apply to passives only, not to uniques.

A modifier no PoB line can carry (COV25: "Remnants you create have 25% reduced effect", which PoB's ModParser reads
only as "increased", and "-25% increased" doesn't match its "(%d+)") is written as a raw PoB modifier:
    mod:RemnantEffect INC -{1}     # PoB's modifier RemnantEffect, type INC, value -25 (BASE / INC / MORE / FLAG)
It applies on items and passives alike (no condition). On an item it is carried as "LedgerMod:<Name> <TYPE> <value>"
(item_lines); the bridge's parser hook (engine/bridge.lua, "Raw ledger modifiers") makes either form the modifier.
Its value is a plain number (a rolled range isn't read: the line stays unapplied and the audit shows it).

Lines that feed a custom model (builder/search/models.py) rather than standing for a modifier of
their own name it with `model:` and use
    mult:ArchonDuration 15         # this passive adds 15 to the model input "ArchonDuration"
alongside `flag:` for the model's on/off inputs. The model reads the same lines on items itself.

A `pob_wrong` entry is for a unique line PoB does calculate, but wrongly: the line is replaced in
the item's text by the entry's single replacement line. With an empty `replace` the item line is
left alone unless the entry says `item_off: true` (then it's switched off, PoB's `{disabled}`); say
that only when a model reads the item line itself, or the line is lost with nothing counting it
(`wrong()`; on the tree an empty replace always drops PoB's parse).

A `gem_stat` entry is for a skill's stat PoB never reads: `skill` names the skill, `match` is a regex
on the stat id, and `replace` lines (written with a magnitude of 1) are scaled by the stat's value at
the gem's level × `factor`; `applies_to: build` gives them to the whole build (a buff), `skill` (the
default) to that skill only. An empty `replace` records that the stat changes nothing calculated.

A `parsed_unused` entry is for a line PoB parses whole and whose modifier names a calculation (or the audit's
wildcard reading) does read, yet which moves none of the tool's numbers in the case that matters: PoB reads it only in
a branch the tool's builds never reach, or for display only, or the tool's own model of that mechanic doesn't read it
(COV27; AUDIT33 A33-1: Shavronne's Satchel's "Life Recovery from Flasks also applies to Energy Shield", which PoB's
calcFlaskRecovery applies only to flasks whose effect isn't removed at full Life, and the tool's flask model counts Life
and Mana only). It adds nothing to PoB: the audit reports the line as not applied ("none"), with `owner` (the lane whose
model would count it) as its route and `why` as the evidence. A model entry for the line takes over once one exists.
(Also used for a line PoB reads nowhere, to name its owner: the audit lists such a line as a no-op either way.)
`direction: overcount` (COV28) marks a downside nothing counts (Fireflower's self-damage on Ignite): the audit routes it
as an OVERCOUNT, not an undercount.

`gap lists` come from PoB itself (bridge `auditUnsupported`, saved by the data dump as gaps.json):
every passive and unique line its parser doesn't understand.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from builder import ROOT

ENTRY_DIR = ROOT / "ledger" / "entries"
ACTIVE = {"proposed", "approved"}
TEMPLATE = re.compile(r"\{([^{}]+)\}")
RANGE = re.compile(r"^\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)$")
SYNTAX = re.compile(r"^(flag|if|mult|share):(\w+)\s*(.*)$")
ROLLED = re.compile(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)")  # a roll range inside a line
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
RAW_MOD = re.compile(r"^mod:([\w:]+)\s+(BASE|INC|MORE|FLAG|OVERRIDE)\s+(-?\d+(?:\.\d+)?)$")  # a raw PoB modifier (COV25;
# OVERRIDE: PARSE11, The Leviathan's "You have no Lightning Resistance" as PoB's own "chaos resistance is zero" form)


@lru_cache(maxsize=4096)
def rolled_ends(line: str) -> tuple[str, str] | None:
    """The line with every rolled range at its low end and at its high end; None without a range. (PERF193: kept, since a line is held
    against every entry in turn: ~900 of them, each rewrote it twice.)"""
    if not ROLLED.search(line):
        return None
    return ROLLED.sub(lambda m: m.group(1), line), ROLLED.sub(lambda m: m.group(2), line)


# (PERF193) libyaml's reader where PyYAML was built with it: the same documents ~10 times sooner (2.2 s of every search engine's
# set-up; tests/test_perf193.py holds the two readers equal over every entry file)
YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def merge_ends(low: str, high: str) -> str:
    """Two replacement lines that differ only in their numbers, as one line with "(low-high)" ranges."""
    lows, highs = NUMBER.findall(low), NUMBER.findall(high)
    if NUMBER.split(low) != NUMBER.split(high) or len(lows) != len(highs):
        return low
    numbers = iter(f"({a}-{b})" if a != b else a for a, b in zip(lows, highs))
    return NUMBER.sub(lambda _: next(numbers), low)


@dataclass(frozen=True)
class Entry:
    id: str
    title: str
    kind: str
    pattern: re.Pattern | None
    replace: tuple[str, ...]
    confidence: str
    status: str
    sources: tuple[str, ...] = ()
    notes: str = ""
    raw: dict = field(default_factory=dict, compare=False, hash=False)

    def translate(self, line: str) -> list[str] | None:
        if self.pattern is None:
            return None
        match = self.pattern.search(line)
        if not match:
            return self._translate_rolled(line)
        groups: dict[str, tuple[float, float]] = {}
        for i, g in enumerate(match.groups(), start=1):
            if g and _number(g):
                groups[str(i)] = (float(g), float(g))
            elif g and (r := RANGE.match(g)):
                groups[str(i)] = (float(r.group(1)), float(r.group(2)))

        def fill(m: re.Match) -> str:
            expression = m.group(1).strip()
            if expression in groups:  # {1}: the first group as matched
                expression = f"g{expression}"
            if not re.fullmatch(r"[\dg.+\-*/() ]+", expression):
                return m.group(0)
            values = []
            for end in (0, 1):  # {g1*2}: arithmetic on groups g1, g2, ..., at both ends of a rolled range
                arithmetic = re.sub(r"\bg(\d+)\b", lambda g: repr(groups.get(g.group(1), (float("nan"),) * 2)[end]),
                                    expression)
                values.append(eval(arithmetic, {"__builtins__": {}}))  # arithmetic only, checked above
            if self.raw.get("exact"):  # (MISSING13, U243) the number as it is, two decimals: PoB's own form takes them
                low, high = (f"{v:.2f}".rstrip("0").rstrip(".") for v in values)
            else:
                low, high = (int(round(v)) for v in values)
            return str(low) if low == high else f"({low}-{high})"

        return [TEMPLATE.sub(fill, template) for template in self.replace]

    def _translate_rolled(self, line: str) -> list[str] | None:
        """A rolled range the pattern's plain-number groups can't match ("(10-18)% chance ..." against a plain-number group): the
        line at the range's low and high ends, the replacements merged number by number into ranges (COV5)."""
        both = rolled_ends(line)
        if both is None:
            return None
        ends = [self.translate(both[0]), None]
        ends[1] = self.translate(both[1]) if ends[0] is not None else None
        if ends[0] is None or ends[1] is None or len(ends[0]) != len(ends[1]):
            return None
        return [merge_ends(low, high) for low, high in zip(*ends)]

    def matches(self, line: str) -> bool:
        """The pattern finds the line, or the line at both ends of its rolled ranges."""
        if self.pattern is None:
            return False
        if self.pattern.search(line):
            return True
        both = rolled_ends(line)
        return both is not None and all(self.pattern.search(end) for end in both)

    @property
    def conditional(self) -> bool:
        return any(SYNTAX.match(line) for line in self.replace)

    @property
    def on_items(self) -> bool:
        """Whether its lines can be applied on items: unconditional ones, and since COV17 `share:` ones (item_lines)."""
        return all(not (m := SYNTAX.match(line)) or m.group(1) == "share" for line in self.replace)

    @property
    def on_tree(self) -> bool:
        """(TREAD4) Whether it may translate a passive tree line: not when it says `items_only: true`, an item line whose
        words a 1.0 tree line shares in part (Waveshaper's first half, "Increases and Reductions to Mana Regeneration
        Rate also", is also the first half of a 1.0 notable's line that ends "apply to amount of Mana Recovered by
        Flasks": PoB splits both at the same place, so the text alone can't tell them apart)."""
        return not self.raw.get("items_only")


ITEM_MOD = "LedgerMod:"  # a `mod:` line's form in an item's text (COV25); the bridge's parser hook makes it the modifier
ITEM_SHARE = "LedgerShare:"  # a `share:` line's stand-in in an item's text; the bridge (installLedgerShare) applies it


# (PBEXPORT10, the manager 18 Dec 06:01) Where each item stand-in came from, for the PoB code handed to the user
# (builder/pob/codes.user_xml): a stand-in that REPLACED a real line in place (wrong(): a `pob_wrong` entry's `share:`
# replacement, e.g. The Lethal Draw's) maps to that line, carried here as it was before the replacement; a stand-in ADDED
# beside the line it translates (item_lines: a `pob_gap` entry's lines; the real line stays in the item) is in
# STANDINS_ADDED. Keyed by the stand-in's text without its {tags}. Filled as the corrections run, in this process.
STANDINS_REPLACED: dict[str, str | None] = {}  # None: two different lines gave this stand-in (ambiguous: kept as is)
STANDINS_ADDED: set[str] = set()


def _item_form(line: str) -> str:
    return (ITEM_SHARE + m.group(2) + " " + m.group(3) if (m := SYNTAX.match(line))
            else ITEM_MOD + line[len("mod:"):] if RAW_MOD.match(line) else line)


def item_lines(lines: list[str]) -> list[str]:
    """A translation's lines as an item's text carries them (COV17): a `share:Name <line>` line as
    "LedgerShare:Name <line>", which PoB can't parse; the bridge (installLedgerShare) parses <line> and counts it at
    Multiplier:LedgerShareName / 100, as applyLedger does on passives. Other lines as they are. Only for entries that
    are `on_items` (flag:, if: and mult: lines have no item form). A `mod:` line (a raw PoB modifier, COV25) as
    "LedgerMod:<Name> <TYPE> <value>". Every caller adds these BESIDE the line they translate (STANDINS_ADDED)."""
    out = [_item_form(line) for line in lines]
    STANDINS_ADDED.update(line for line in out if line.startswith((ITEM_SHARE, ITEM_MOD)))
    return out


_NUMBER_TOKEN = re.compile(r"\(-?\d+(?:\.\d+)?--?\d+(?:\.\d+)?\)|-?\d+(?:\.\d+)?")
_STANDIN = re.compile(r"^LedgerShare:(\w+) (.*)$")


@lru_cache(maxsize=1)
def _share_candidates() -> dict[str, list[tuple[Entry, str]]]:
    """(PBEXPORT10, the manager 18 Dec 06:18) For each `pob_wrong` share entry's condition name: the entry and every game
    text it matches (every mod table's lines and every unique's lines in the game data: the lines a stand-in of it can
    have replaced; scratch/pbexport10/share_sweep2.py: The Lethal Draw's, Indigon's two, the Alloy "while missing Runic
    Ward" affixes)."""
    from builder.data import GameData

    data = GameData()
    texts: set[str] = set()
    for rows in (getattr(data, "mods", None) or {}).values():
        for row in rows:
            texts.update(v for k, v in row.items() if k.isdigit() and isinstance(v, str))
    for unique in getattr(data, "uniques", None) or []:
        texts.update(re.sub(r"^(?:\{[^}]*\})*", "", line).strip() for line in (unique.get("raw") or "").split("\n"))
    out: dict[str, list[tuple[Entry, str]]] = {}
    for entry in entries():
        first = (entry.replace or [""])[0] if entry.kind == "pob_wrong" else ""
        if not (m := SYNTAX.match(str(first))) or m.group(1) != "share":
            continue
        out.setdefault(m.group(2), []).extend((entry, text) for text in sorted(texts) if text and entry.matches(text))
    return out


def replaced_line(standin: str) -> str | None:
    """(PBEXPORT10) The real line a LedgerShare stand-in replaced in place, or None (added beside its line, ambiguous,
    or not a stand-in of a `pob_wrong` share entry). First the line carried at the replacement in this process
    (STANDINS_REPLACED); else (the manager 18 Dec 06:18: the item may have been corrected in a pool worker) re-derived
    from the ledger: each game text the entry matches, with the stand-in's numbers put in its number slots in order,
    counts only if the entry turns it back into exactly this stand-in; one such line, or None (never a guess)."""
    if standin in STANDINS_REPLACED:
        return STANDINS_REPLACED[standin]
    if not (m := _STANDIN.match(standin)):
        return None
    numbers = _NUMBER_TOKEN.findall(m.group(2))
    found = set()
    for entry, text in _share_candidates().get(m.group(1), []):
        slots = list(_NUMBER_TOKEN.finditer(text))
        if len(slots) != len(numbers):
            continue
        pieces, at = [], 0
        for slot, number in zip(slots, numbers):
            pieces += [text[at:slot.start()], number]
            at = slot.end()
        line = "".join(pieces) + text[at:]
        lines = entry.translate(line)
        if lines and _item_form(lines[0]) == standin:
            found.add(line)
    return found.pop() if len(found) == 1 else None


def added_beside(standin: str, item_lines_: list[str]) -> bool:
    """(PBEXPORT10) Whether this stand-in was added BESIDE a line the item still has (the real line stays: the stand-in
    is left out of the user's code): known in this process (STANDINS_ADDED, never replaced in place), or one of the
    item's own lines (tags stripped) is a `pob_gap` line whose item form gives it, wherever the item was corrected."""
    if standin in STANDINS_ADDED and standin not in STANDINS_REPLACED:
        return True
    for line in item_lines_:
        if not line or line.startswith("Ledger"):
            continue
        if (translated := translate(line)) and translated[0].on_items and standin in map(_item_form, translated[1]):
            return True
    return False


def added_standin(standin: str) -> bool:
    """(PBEXPORT10) added_beside() on what this process saw alone (no item lines)."""
    return added_beside(standin, [])


def _number(text: str) -> bool:
    try:
        float(text)
        return True
    except ValueError:
        return False


@lru_cache(maxsize=1)
def entries(directory: Path = ENTRY_DIR) -> tuple[Entry, ...]:
    found = []
    for path in sorted(directory.glob("*.yaml")):
        documents = yaml.load_all(path.read_text(encoding="utf-8"), Loader=YAML_LOADER)  # noqa: S506 (a safe loader)
        for data in documents:
            for item in data if isinstance(data, list) else [data]:
                if not item or item.get("status", "proposed") not in ACTIVE:
                    continue
                pattern = re.compile(item["match"], re.I) if item.get("match") else None
                found.append(Entry(item["id"], item.get("title", item["id"]), item.get("kind", "pob_gap"), pattern,
                                   tuple(item.get("replace") or ()), item.get("confidence", "theory"),
                                   item.get("status", "proposed"), tuple(item.get("sources") or ()),
                                   item.get("notes", ""), item))
    return tuple(found)


def translate(line: str, tree: bool = False) -> tuple[Entry, list[str]] | None:
    """The first active gap entry that covers this ignored line, with its replacement lines. `tree`: a passive tree line
    (entries that say `items_only` are skipped: Entry.on_tree)."""
    for entry in entries():
        if entry.kind == "pob_gap" and (not tree or entry.on_tree):
            lines = entry.translate(line)
            if lines is not None:
                return entry, lines
    return None


def wrong(line: str, item: str | None = None) -> tuple[Entry, str | None] | None:
    """A `pob_wrong` entry for an item line PoB parses but calculates wrongly, with the one line that replaces it.

    An entry's `not_on` (COV30) names uniques it doesn't apply to: the same text is right there (Choir of the Storm's
    "Grants Skill: Level N Lightning Bolt" is the triggered bolt PoB grants; a Voltaic Staff's is not). `item` is the
    unique's name where the caller knows it (context.corrected_raw); rares and bases (items.corrected_item) pass None.

    A `share:Name <line>` replacement (COV31: The Lethal Draw) comes back in its item form, "LedgerShare:Name <line>",
    which the bridge's installLedgerShare counts at the condition's share.

    An entry with no replacement switches the item line off (None as the line: PoB's `{disabled}`; the line still
    reaches the models through bridge.sourceLines) ONLY if it says `item_off: true`, which it may say only when a model
    reads the ITEM line (COV7 for the Arcane Surge on Critical Hit affix, whose uptime model reads item lines). Without
    it an empty replace leaves items alone (None from here), since its model may read tree lines only: switching the
    item line off would zero it with nothing counting it, an undercount (COV8, the manager's ruling after train 13:
    COVB7's flask-used entries, whose flask_used_model reads tree lines only)."""
    for entry in entries():
        if entry.kind == "pob_wrong" and not (item and item in (entry.raw.get("not_on") or ())):
            lines = entry.translate(line)
            if lines is None or (not lines and not entry.raw.get("item_off")):
                continue
            if lines and lines[0].startswith("share:"):  # (COV31) its item form, LedgerShare:Name <line> (item_lines)
                standin = _item_form(lines[0])
                # (PBEXPORT10) carried for the user's PoB code: the line this stand-in replaces in place
                original = re.sub(r"^(?:\{[^}]*\})*", "", line).strip()
                seen = STANDINS_REPLACED.get(standin, original)
                STANDINS_REPLACED[standin] = original if seen == original else None
                return entry, standin
            if len(lines) > 1 and entry.raw.get("all_lines"):
                # (COV83; POBA4 rank 550 / POBA4C rank 851: Iron Grip / Iron Will, one game line = two PoB lines) an
                # entry that says `all_lines: true` replaces the line with EVERY replacement line, newline-joined (the
                # item text's line break: callers that put it into raw text get two lines; context.corrected_raw
                # gives each its variant tags). Without it, only the first (as before).
                return entry, "\n".join(lines)
            return entry, (lines[0] if lines else None)
    return None


def bonded_wrong(line: str) -> tuple[Entry, list[str]] | None:
    """(POBA4) A `bonded_wrong` entry for a socketed rune's BONDED line PoB parses into the wrong scope, with all its
    replacement lines: items.corrected_item adds them beside the Bonded line as Bonded stand-ins (LedgerBonded), so they
    must cancel PoB's own parse themselves (PoB rebuilds the rune lines from the rune names: one Bonded line can't be
    switched off). Only the Bonded rune path reads this kind: not affixes, uniques or the tree (whose same text is
    right there, e.g. "+20 to Armour" on a helmet affix is the local stat), nor the coverage audit's pob_wrong rows."""
    for entry in entries():
        if entry.kind == "bonded_wrong":
            lines = entry.translate(line)
            if lines:
                return entry, lines
    return None


def checked_parse(line: str, source: str | None = None) -> Entry | None:
    """A `parse_checked` entry: a line the audit's misparse check flags, whose PoB parse was read by hand and is right
    (the entry's notes say why: PoB's own number convention, a scaling line elsewhere on the item, a flag a calculation
    handles). Nothing is applied; the audit counts the line as checked."""
    for entry in entries():
        if entry.kind == "parse_checked" and entry.pattern is not None and entry.pattern.search(line)                 and (not entry.raw.get("only_sources") or source in entry.raw["only_sources"]):
            return entry
    return None


def parsed_unused(line: str) -> Entry | None:
    """A `parsed_unused` entry: a line PoB parses and reads somewhere, but that moves none of the tool's numbers where it
    matters (COV27; see the module notes). Nothing is applied; the audit reports the line as not counted, routed to the
    entry's `owner`."""
    for entry in entries():
        if entry.kind == "parsed_unused" and entry.matches(line):
            return entry
    return None


@lru_cache(maxsize=None)
def model_entry(line: str) -> Entry | None:
    """The entry that feeds this line to a custom model, if any (wherever the line is).

    Memoised (PERF14: 27-35 % of a 2b75c / 2b75d search's worker time, from Build._rescore_model_items' item
    what-ifs): the answer depends only on the line and on entries(), which is itself cached for the process and never
    cleared (no cache_clear and no patching of entries / ENTRY_DIR anywhere in builder, tools or tests; COV26), so a
    cached answer can't go stale. Must stay on the function itself: models.py imports it by name."""
    for entry in entries():
        if entry.raw.get("model") and not entry.raw.get("play_row") and entry.matches(line):
            return entry
    return None


@lru_cache(maxsize=None)
def play_row_entry(line: str) -> Entry | None:
    """The entry naming the play row that reads this line (`play_row: true`; COV45, the manager's 19 Nov ask from
    MECHC42, confirmed 16:00): the effect is part-time (only while dodge rolling, only while sprinting), so a model reads
    it for the play guide's "without it / with it" rows and leaves it out of the headline, by the user's 9 Nov uptime
    rule ("if something isn't active at least 7% of the time, it's basically worthless": an effect up under ~7% of the
    fight can be left out). The audit closes its row as modelled; model_entry leaves it out, so the search doesn't re-score
    items for a line that can't move their score (models.item_read_by_models).
    IF A MODEL EVER PUTS ONE OF THESE LINES INTO THE HEADLINE, ITS ENTRY'S `play_row` FLAG MUST GO (it then is a plain
    model-read line, and items carrying it must be re-scored)."""
    for entry in entries():
        if entry.raw.get("model") and entry.raw.get("play_row") and entry.matches(line):
            return entry
    return None


def gem_stat_entries() -> list[Entry]:
    """`gem_stat` entries: a gem stat PoB never reads (regex `match` on the stat id), translated into
    modifier lines scaled by the stat's value (builder/search/models.py gem_stat_model)."""
    return [e for e in entries() if e.kind == "gem_stat"]


def conditions() -> list[dict]:
    """`condition` entries: which skills switch a ledger condition on."""
    return [e.raw for e in entries() if e.kind == "condition"]


def readable(line: str) -> str:
    """A correction line as the result shows it."""
    m = SYNTAX.match(line)
    if not m:
        return line
    kind, name, rest = m.groups()
    if kind == "mult":
        return f"{rest} to the model input {name}"
    if kind == "share":
        return f"{rest} (x the share of the fight with {name})"
    return f"enables {name}" if kind == "flag" else f"{rest} (with {name})"


def gap_list(data_dir: Path) -> dict:
    path = data_dir / "gaps.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"passives": [], "uniques": []}
