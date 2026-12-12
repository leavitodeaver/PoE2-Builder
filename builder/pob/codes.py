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
