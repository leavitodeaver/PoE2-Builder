"""PoB build codes: URL-safe base64 of zlib-compressed build XML."""

import base64
import re
import zlib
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


# (PBEXPORT10, the manager 18 Dec 03:51) Item lines only this tool reads: real PoB can't parse them. The PoB code handed
# to the user leaves them out (user_xml), keeping the item's real text; the tool's own code (result["code"]: the reload
# check, rescoring, continuing a search, items-17's itemtext reader) keeps them. "LedgerMod:<Name> <TYPE> <value>" is
# builder/ledger's raw modifier line (bridge.lua's parser hook); "LedgerWeaponBase:<Field> <value>" is items-17's
# anvil weapon row (ITEMS24). The other Ledger item-line forms, LedgerShare:<Name> <line> and LedgerBonded:<augment>
# <line>, wrap a real line and stay as they are here (the manager's decision names these two; checked 18 Dec: every
# "^Ledger...:" line pattern in engine/ + builder/ and every "Ledger...:" string the builder writes, on pbexport-8 and
# items-17: LedgerMod, LedgerShare, LedgerBonded, and items-17's LedgerWeaponBase).
USER_ONLY_PREFIXES = ("LedgerMod:", "LedgerWeaponBase:")
_ITEM = re.compile(r"(<Item\b[^>]*>)(.*?)(</Item>)", re.S)
_LINE_TAGS = re.compile(r"^(?:\{[^}]*\})+")
_MOD_RANGE = re.compile(r"\s*<ModRange\b[^>]*/>")


def _user_only(line: str) -> bool:
    return _LINE_TAGS.sub("", line.strip()).startswith(USER_ONLY_PREFIXES)


def user_xml(xml: str) -> tuple[str, list[tuple[str, str]]]:
    """The build XML for the user's PoB: each item's tool-only lines (USER_ONLY_PREFIXES) taken out. Returns it and the
    (slot or "item <id>", line) pairs removed. An item that loses a line from its implicit block gets "Implicits: N"
    lowered by as many, and loses its <ModRange> children: their ids count the item's mod lines by position, so a removed
    line would shift every later id onto the wrong line; PoB writes each ranged line's range inline too ("{range:x}",
    Item.lua writeModLine) and reads it back from there (ItemsTab.lua calls ModRange "legacy"), so no real range is lost.
    An XML with no such line comes back unchanged."""
    slots = {}
    for tag in re.findall(r"<Slot\b[^>]*>", xml):
        name, item_id = re.search(r'\bname="([^"]+)"', tag), re.search(r'\bitemId="(\d+)"', tag)
        if name and item_id:
            slots.setdefault(item_id.group(1), name.group(1))
    removed: list[tuple[str, str]] = []

    def one(match: re.Match) -> str:
        head, inner, tail = match.groups()
        cut = inner.find("<")
        text, children = (inner, "") if cut < 0 else (inner[:cut], inner[cut:])
        lines = text.split("\n")
        if not any(_user_only(line) for line in lines):
            return match.group(0)
        item_id = re.search(r'\bid="(\d+)"', head)
        where = slots.get(item_id.group(1)) if item_id else None
        where = where or (f"item {item_id.group(1)}" if item_id else "item")
        kept, implicits_at, implicit_left, implicit_cut = [], None, 0, 0
        for line in lines:
            core = line.strip()
            in_implicits = implicits_at is not None and implicit_left > 0
            if implicits_at is not None and implicit_left > 0:
                implicit_left -= 1
            if _user_only(line):
                removed.append((where, _LINE_TAGS.sub("", core)))
                implicit_cut += in_implicits
                continue
            found = re.match(r"^Implicits:\s*(\d+)\s*$", core)
            if found and implicits_at is None:
                implicits_at, implicit_left = len(kept), int(found.group(1))
            kept.append(line)
        if implicits_at is not None and implicit_cut:
            line = kept[implicits_at]
            count = int(re.search(r"\d+", line).group(0))
            kept[implicits_at] = re.sub(r"\d+", str(count - implicit_cut), line, count=1)
        return head + "\n".join(kept) + _MOD_RANGE.sub("", children) + tail

    out = _ITEM.sub(one, xml)
    return (out if removed else xml), removed


def removed_note(removed: list[tuple[str, str]]) -> str:
    """The Notes-tab line for a user code that left tool-only lines out (user_xml), or "" for none."""
    if not removed:
        return ""
    listed = "; ".join(f"{where}: {line}" for where, line in removed)
    return (f"PoE2 Builder: this code leaves out {len(removed)} correction line(s) PoB can't read ({listed}). "
            "The builder's numbers include them, so PoB shows this build without them.")


def user_code(xml: str) -> tuple[str, list[tuple[str, str]]]:
    """The PoB code handed to the user for build XML (user_xml, with removed_note at the top of the Notes tab when it
    left anything out), and what it left out."""
    out, removed = user_xml(xml)
    return encode(with_note(out, removed_note(removed)) if removed else out), removed
