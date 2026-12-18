"""PoB build codes: URL-safe base64 of zlib-compressed build XML."""

import base64
import re
import zlib
from collections.abc import Callable
from xml.sax.saxutils import escape, unescape


def decode(code: str) -> str:
    """Return the build XML inside a PoB import code."""
    code = code.strip()
    padded = code + "=" * (-len(code) % 4)
    return zlib.decompress(base64.urlsafe_b64decode(padded)).decode("utf-8")


def encode(xml: str) -> str:
    """Return a PoB import code for build XML, in the same form PoB itself produces."""
    return base64.urlsafe_b64encode(zlib.compress(xml.encode("utf-8"), 9)).decode("ascii")


NOTE_GAP = "\n\n"
_NOTES = re.compile(r"<Notes\s*/>|<Notes>(.*?)</Notes>", re.S)


def with_note(xml: str, note: str) -> str:
    """(GGG2) The build XML with `note` at the top of PoB's Notes tab (NotesTab:Save writes its text as the <Notes>
    element's text; NotesTab:Load reads it back), any notes already there kept below it; a note already there is not
    added twice. No <Notes> element: one is added before the root's end. PoB calculates nothing from the notes."""
    found = _NOTES.search(xml)
    old = unescape(found.group(1) or "").strip() if found else ""
    if note in old:
        return xml
    element = f"<Notes>{escape(note + (NOTE_GAP + old if old else ''))}</Notes>"
    if found:
        return xml[:found.start()] + element + xml[found.end():]
    return re.sub(r"</PathOfBuilding2>\s*$", lambda _: element + "\n</PathOfBuilding2>", xml, count=1)

# (PBEXPORT10, the manager 18 Dec 03:51 and 06:01) Item lines only this tool reads: real PoB can't parse them. The PoB
# code handed to the user shows each item's REAL text instead (user_xml); the tool's own code (result["code"]: the reload
# check, rescoring, continuing a search, items-17's itemtext reader) keeps them. The Ledger item-line forms (checked
# 18 Dec: every "^Ledger...:" line pattern in engine/ + builder/ and every "Ledger...:" string the builder writes, on
# pbexport-8 and items-17):
# - "LedgerMod:<Name> <TYPE> <value>" (builder/ledger.item_lines, a `mod:` line) and "LedgerWeaponBase:<Field> <value>"
#   (items-17's anvil row): always ADDED beside the item's real text (no `pob_wrong` entry replaces a line with a `mod:`
#   line, checked: every pob_wrong entry's replacement, 18 Dec): left out;
# - "LedgerBonded:<augment> <line>": always ADDED beside the item's "Rune:" line (ledger/items.corrected_item, its four
#   producers all `added`; PoB rebuilds the rune's own lines from that name): left out;
# - "LedgerShare:<Name> <line>": either REPLACED a real line in place (ledger.wrong, a `pob_wrong` share entry: The
#   Lethal Draw, Indigon, the Runic Ward lines), which is put back from the line carried at the replacement
#   (ledger.replaced_line), or ADDED beside its line (ledger.item_lines; the real line stays): left out. A {custom}-tagged
#   line is added by construction (ledger/items ADDED). One whose origin this process never saw is kept as it is
#   and listed (never dropped on a guess).
_ITEM = re.compile(r"(<Item\b[^>]*>)(.*?)(</Item>)", re.S)
_LINE_TAGS = re.compile(r"^((?:\{[^}]*\})*)(.*)$")
_MOD_RANGE = re.compile(r"\s*<ModRange\b[^>]*/>")
ALWAYS_ADDED = ("LedgerMod:", "LedgerWeaponBase:", "LedgerBonded:")
SHARE = "LedgerShare:"
LEFT_OUT, RESTORED, KEPT = "left out", "restored", "kept"
_XML_QUOTES = {"&apos;": "'", "&quot;": '"'}
_XML_QUOTES_BACK = {"'": "&apos;", '"': "&quot;"}


def _decide(line: str, replaced: Callable[[str], str | None], added: Callable[[str, list[str]], bool],
            others: list[str]) -> tuple[str, str | None]:
    """(what, the line to write) for one item line: ("", line) for a line that isn't a stand-in. `others`: the item's
    lines as plain text (tags stripped, unescaped), for `added` to find the real line a stand-in sits beside."""
    tags, core = _LINE_TAGS.match(line.strip()).groups()
    if core.startswith(ALWAYS_ADDED):
        return LEFT_OUT, None
    if not core.startswith(SHARE):
        return "", line
    # (the item text sits in the XML escaped: PoB writes "Flask's" as "Flask&apos;s"; the ledger keys the plain text)
    plain = unescape(core, _XML_QUOTES)
    # (the manager 18 Dec 06:18) ADDED first: a stand-in whose real line the item still has is never put back (it
    # would show twice), whatever process corrected the item; only then one that replaced its line in place
    if "{custom}" in tags or added(plain, others):
        return LEFT_OUT, None
    if (original := replaced(plain)) is not None:
        return RESTORED, tags.replace("{custom}", "") + escape(original, _XML_QUOTES_BACK)
    return KEPT, line


def user_xml(xml: str, replaced: Callable[[str], str | None] = lambda _: None,
             added: Callable[[str, list[str]], bool] = lambda *_: False) -> tuple[str, list[tuple[str, str, str]]]:
    """The build XML for the user's PoB: each item's stand-ins (the note above) left out, or put back to the real line
    they replaced (`replaced`: ledger.replaced_line; `added`: ledger.added_beside, given the item's own lines). Returns it and the (slot or
    "item <id>", stand-in, what) of each: "left out", "restored" (then "restored: <line>") or "kept". An item that loses
    a line from its implicit block gets "Implicits: N" lowered by as many; an item with any line changed loses its
    <ModRange> children: their ids count the item's mod lines by position, so they would land on the wrong lines; PoB
    writes each ranged line's range inline too ("{range:x}", Item.lua writeModLine) and reads it back from there
    (ItemsTab.lua calls ModRange "legacy"), so no real range is lost. An XML with no stand-in comes back unchanged."""
    slots = {}
    for tag in re.findall(r"<Slot\b[^>]*>", xml):
        name, item_id = re.search(r'\bname="([^"]+)"', tag), re.search(r'\bitemId="(\d+)"', tag)
        if name and item_id:
            slots.setdefault(item_id.group(1), name.group(1))
    changes: list[tuple[str, str, str]] = []

    def one(match: re.Match) -> str:
        head, inner, tail = match.groups()
        cut = inner.find("<")
        text, children = (inner, "") if cut < 0 else (inner[:cut], inner[cut:])
        lines = text.split("\n")
        others = [unescape(_LINE_TAGS.match(line.strip()).group(2), _XML_QUOTES) for line in lines]
        decided = [_decide(line, replaced, added, others) for line in lines]
        if not any(what for what, _ in decided):
            return match.group(0)
        item_id = re.search(r'\bid="(\d+)"', head)
        where = slots.get(item_id.group(1)) if item_id else None
        where = where or (f"item {item_id.group(1)}" if item_id else "item")
        kept, implicits_at, implicit_left, implicit_cut, changed = [], None, 0, 0, False
        for line, (what, out) in zip(lines, decided):
            core = unescape(_LINE_TAGS.match(line.strip()).group(2), _XML_QUOTES)  # (plain text: the note escapes it)
            in_implicits = implicits_at is not None and implicit_left > 0
            if in_implicits:
                implicit_left -= 1
            if what == LEFT_OUT:
                changes.append((where, core, LEFT_OUT))
                implicit_cut += in_implicits
                changed = True
                continue
            if what == RESTORED:
                changes.append((where, core, f"{RESTORED}: {unescape(_LINE_TAGS.match(out).group(2), _XML_QUOTES)}"))
                changed = True
            elif what == KEPT:
                changes.append((where, core, KEPT))
            found = re.match(r"^Implicits:\s*(\d+)\s*$", line.strip())
            if found and implicits_at is None:
                implicits_at, implicit_left = len(kept), int(found.group(1))
            kept.append(out)
        if not changed:
            return match.group(0)
        if implicits_at is not None and implicit_cut:
            line = kept[implicits_at]
            count = int(re.search(r"\d+", line).group(0))
            kept[implicits_at] = re.sub(r"\d+", str(count - implicit_cut), line, count=1)
        return head + "\n".join(kept) + _MOD_RANGE.sub("", children) + tail

    out = _ITEM.sub(one, xml)
    return (out if any(what != KEPT for _, _, what in changes) else xml), changes


def changes_note(changes: list[tuple[str, str, str]]) -> str:
    """The Notes-tab text for a user code whose stand-ins were left out or put back (user_xml), or "" for none."""
    out = [c for c in changes if c[2] == LEFT_OUT]
    back = [c for c in changes if c[2].startswith(RESTORED)]
    kept = [c for c in changes if c[2] == KEPT]
    parts = []
    if out:
        parts.append(f"leaves out {len(out)} correction line(s) PoB can't read, added beside the item's real text ("
                     + "; ".join(f"{where}: {line}" for where, line, _ in out) + ")")
    if back:
        parts.append(f"puts back {len(back)} real item line(s) the builder had replaced with a correction ("
                     + "; ".join(f"{where}: {what[len(RESTORED) + 2:]}" for where, _, what in back) + ")")
    if kept:
        parts.append(f"keeps {len(kept)} correction line(s) whose real line it can't tell (PoB ignores them: "
                     + "; ".join(f"{where}: {line}" for where, line, _ in kept) + ")")
    if not parts:
        return ""
    return ("PoE2 Builder: this code " + "; it ".join(parts)
            + ". The builder's numbers include its corrections, so PoB shows this build without them.")


def user_code(xml: str, replaced: Callable[[str], str | None] = lambda _: None,
              added: Callable[[str, list[str]], bool] = lambda *_: False) -> tuple[str, list[tuple[str, str, str]]]:
    """The PoB code handed to the user for build XML (user_xml, with changes_note at the top of the Notes tab when it
    changed or kept anything), and the changes."""
    out, changes = user_xml(xml, replaced, added)
    note = changes_note(changes)
    return encode(with_note(out, note) if note else out), changes
