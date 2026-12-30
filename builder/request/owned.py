"""Items the user already owns (the user, 22 Nov: "when you select some piece of gear in the utility as a prerequisite
for the build, there needs to be an option to not include it in the budget, if you already have an expensive weapon or
something and want to build around it").

An owned item is pasted as the game copies it (Ctrl+C on the item), as the trade site copies it, or as PoB exports it
(its item list, or its unique list, which leaves the Rarity line out). It is read (builder/request/itemtext.py) against
PoB's item data (its rarity, name and base, and from the base its class and the slots it can go in); the search equips
the text (with a Rarity line put in when the paste had none), locks the slot and counts no price for it
(gear.Gear.setup). PoB parses the rest of the text when it is
equipped: a line it can't read is reported by the search, not here.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from builder.data import GameData

ONE_SLOT = {"Helmet": "Helmet", "Body Armour": "Body Armour", "Gloves": "Gloves", "Boots": "Boots", "Amulet": "Amulet",
            "Belt": "Belt"}
OFF_HAND_ONLY = {"Shield", "Focus", "Quiver"}
RING_SLOTS = ["Ring 1", "Ring 2", "Ring 3"]
SLOTS = ["Weapon 1", "Weapon 2", *ONE_SLOT, *RING_SLOTS]


@dataclass
class OwnedRead:
    text: str
    rarity: str = ""  # NORMAL / MAGIC / RARE / UNIQUE
    name: str = ""
    base: str = ""
    type: str = ""  # the base's item class, e.g. "Two Hand Mace"
    sub_type: str | None = None
    level: int = 0  # the base's level requirement
    two_handed: bool = False
    slots: list[str] = field(default_factory=list)  # where it can go
    slot: str | None = None  # where it goes (the request's choice, or the only one)
    error: str | None = None
    card: dict | None = None  # (UI4) the item card's parts (itemtext.ItemText.card)
    # (UI10; FRESH_AUDIT A14) what looks wrong in the text (oddities.remarks): said on the card and by Check request, and
    # the item is used as pasted either way
    remarks: list[str] = field(default_factory=list)

    @property
    def unique(self) -> bool:
        return self.rarity in ("UNIQUE", "RELIC")

    def describe(self) -> dict:
        return {"rarity": self.rarity, "name": self.name, "base": self.base, "type": self.type, "slots": self.slots,
                "slot": self.slot, "error": self.error, "card": self.card, "pob_text": self.text}


def read_item(text: str, data: GameData, slot: str | None = None, taken: tuple[str, ...] | list[str] = (),
              wearer: str = "me") -> OwnedRead:
    """(UI4) Any paste is read by builder/request/itemtext.py: the game's copy, PoB's export, PoB's unique-list copy
    (no Rarity line: the rarity is worked out). read.text is what PoB is given (with a Rarity line put in when the paste
    had none); read.card is what the page's item card draws. (SQUIRE2) `wearer` "squire": the item goes in your Squire's own
    slots (squire_items.slots_of): the first of its class none of his other items holds (`taken`)."""
    from builder.request.itemtext import parse

    parsed = parse(text, data)
    read = OwnedRead(text=parsed.pob_text())
    read.card = parsed.card()
    if parsed.error:
        read.error = parsed.error
        return read
    read.rarity, read.name = parsed.rarity, parsed.name
    bases = {b["name"]: b for b in data.bases}
    if read.unique and "unidentified" not in parsed.flags and not any(u["name"] == read.name for u in data.uniques):
        # (UI7; A67-99; the manager 10 Dec 15:57) a unique PoB doesn't list (tomorrow: every new 1.0 unique) is still
        # usable: the search equips the pasted text (gear.setup_owned: nothing looks the name up), and PoB reads its
        # lines; a line it can't read is reported by the search
        note = (f"Path of Building doesn't list a unique named '{read.name}' yet (new in 1.0?): the build uses the "
                f"lines you pasted.")
        if read.card is not None:
            read.card["notes"] = [*read.card.get("notes", []), note]
    base = bases.get(parsed.base)
    if base is None:
        read.error = (f"PoB knows no item base in '{' / '.join(parsed.header[:2])}': the line after the name should be "
                      f"the item's base type")
        return read
    read.base, read.type, read.sub_type = base["name"], base["type"], base.get("subType")
    read.level = (base.get("req") or {}).get("level") or 0
    from builder.request import oddities

    read.remarks = oddities.remarks(parsed, base, data)
    if read.remarks and read.card is not None:
        read.card["notes"] = [*read.card.get("notes", []), *read.remarks]
    read.two_handed = bool({"two_hand_weapon", "twohand"} & set(base.get("tags") or []))
    if wearer == "squire":
        from builder.request import squire_items

        read.slots = squire_items.slots_of(read.type, read.sub_type)
        if not read.slots or (slot and slot not in read.slots):
            read.error = (f"a Squire's {read.type} goes in {' or '.join(read.slots)}, not {slot}" if read.slots
                          else squire_items.refuse(read.type, read.sub_type))
        else:  # (FIX1, U311: his second weapon goes in his other hand, by itself)
            read.slot = slot or next((s for s in read.slots if s not in taken), read.slots[0])
        return read
    if read.type in ONE_SLOT:
        read.slots = [ONE_SLOT[read.type]]
    elif read.type == "Ring":
        read.slots = list(RING_SLOTS)
    elif read.type in OFF_HAND_ONLY:
        read.slots = ["Weapon 2"]
    elif read.type in data.weapon_types:
        read.slots = ["Weapon 1"] if read.two_handed else ["Weapon 1", "Weapon 2"]
    elif read.type == "Flask":  # (SLOTS2) a Life flask in Flask 1, a Mana flask in Flask 2 (slot_picks.FLASK_SLOTS)
        from builder.request.slot_picks import FLASK_SLOTS

        read.slots = [s for s, pool in FLASK_SLOTS.items() if pool == read.sub_type]
    elif read.type == "Charm":  # (SLOTS2) any charm slot (slot_picks.charm_slots: the belt decides how many count)
        from builder.request.slot_picks import charm_slots

        read.slots = charm_slots()
    if not read.slots:
        read.error = (f"a {read.type} can't be an owned item yet (only weapons, off hands, armour, jewellery, flasks "
                      "and charms)")
        return read
    if slot:
        if slot not in read.slots:
            read.error = f"a {read.type} can't go in {slot} (it goes in {' or '.join(read.slots)})"
            return read
        read.slot = slot
    elif len(read.slots) == 1:
        read.slot = read.slots[0]
    elif read.type == "Charm" and (free := [s for s in read.slots if s not in taken]):
        read.slot = free[0]  # (SLOTS2) 'Auto' for a charm: the first charm slot none of the user's other items holds
    elif read.type == "Ring" and (free := [s for s in read.slots[:2] if s not in taken]):
        # (UI8; UIBREAK1 F21) 'Auto' for a ring: the first ring slot none of the user's other items holds (`taken`: the
        # slots they're in); Ring 3 only by choice (it needs Ritualist's '+1 Ring Slot')
        read.slot = free[0]
    else:
        held = " (your other items hold both)" if read.type == "Ring" else ""
        read.error = f"choose its slot: {' or '.join(read.slots[:2] if read.type == 'Ring' else read.slots)}{held}"
    return read
