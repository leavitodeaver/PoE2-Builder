"""(OLD1, U602; an OVERCOUNT in the wrong form, an UNDERCOUNT with the item lines) Buffs that only one animal form carries.

The game (27643583): Walking Calamity, "This Skill's effects are suppressed if you leave Bear form, but will resume if you return to
Bear form before the duration expires" (ActiveSkills walking_calamity; poe2db's Walking_Calamity page, 31 Dec 2026, the same words).
Lunar Blessing is a Werewolf's; its own text doesn't say what another form does to it, but a talisman's Bloodforged suffix sells just
that: "Lunar Blessing remains active in Bear and Wyvern Forms" (lunar_blessing_is_allowed_in_wyvern_and_bear_form), beside "Walking
Calamity remains active in Werewolf and Wyvern Forms" (walking_calamity_is_allowed_in_wolf_and_wyvern_form). So without the line it
is suppressed there too (MEDIUM-HIGH: read from the pair, not spelled out by the skill).

Before: Lunar Blessing's damage gained as Cold counted for every main skill used while Shapeshifted, a Bear's too; Walking Calamity's
meteors beside another skill, and its Rage, counted in every form; and nothing read the two item lines.

The form is the main skill's: what you do all fight. Going back into the Buff's own form now and then would bring it back for that
while; that play isn't counted. Path of Building's own half (the Cold damage) is the bridge's: bridge.FORM_BUFFS. POE2_FORM_BUFFS=0:
as before."""
from __future__ import annotations

import os
import re

ON = os.environ.get("POE2_FORM_BUFFS", "1") != "0"
CALAMITY, LUNAR = "Walking Calamity", "Lunar Blessing"
HOME = {CALAMITY: "Bear", LUNAR: "Wolf"}
FORMS = ("Bear", "Wolf", "Wyvern")
OWN = {CALAMITY: (CALAMITY, "Meteors"), LUNAR: (LUNAR, "Moonbeam")}  # (the Buff itself, or what falls by it, as the main skill)
SAID = {"Bear": "Bear form", "Wolf": "Werewolf form", "Wyvern": "Wyvern form"}
_NAMED = {"bear": "Bear", "werewolf": "Wolf", "wolf": "Wolf", "wyvern": "Wyvern"}
LINE = re.compile(r"^(Walking Calamity|Lunar Blessing) remains active in (\w+) and (\w+) Forms$", re.I)
ENTRY = "model-old1-form-buffs"


def forms(buff: str, texts) -> set[str]:
    """The forms `buff` stays up in: its own, and those an item's line adds."""
    out = {HOME[buff]}
    for text in texts or ():
        m = LINE.match(str(text or "").strip())
        if ON and m and m.group(1).lower() == buff.lower():
            out |= {_NAMED[w.lower()] for w in m.groups()[1:] if w.lower() in _NAMED}
    return out


def stays(buff: str, main_name: str | None, main_types, texts) -> tuple[bool, str]:
    """(does `buff` stay up while you use the main skill, why not). A main skill whose types aren't known: yes, as before."""
    types = set(main_types or ())
    if not ON or not main_name or not types or main_name in OWN[buff]:
        return True, ""
    here = next((f for f in FORMS if f in types), None)
    held = forms(buff, texts)
    if here in held:
        return True, ""
    where = SAID.get(here, "Human form")
    return False, (f"{main_name} is used in {where}, and {buff}'s effects are suppressed outside "
                   f"{' and '.join(SAID[f] for f in FORMS if f in held)}")


def note(buff: str, main_name: str | None, main_types, texts) -> list[dict]:
    """The report's row for a Buff that the main skill's form switches off, or that an item's line keeps up in it."""
    up, why = stays(buff, main_name, main_types, texts)
    line = f"{buff} remains active in {' and '.join(SAID[f][:-5] for f in FORMS if f != HOME[buff])} Forms"
    if not up:
        return [{"label": f"{buff} in the main skill's form*", "value": "suppressed: 0", "confidence": "MEDIUM-HIGH", "entry": ENTRY,
                 "basis": f"{why} (the game's text; a talisman's Blood suffix lifts it: \"{line}\")",
                 "play": (f"{buff} gives {main_name} nothing here: leave it out, use an attack of "
                          f"{SAID[HOME[buff]]}, or wear the talisman's line")}]
    types = set(main_types or ())
    if ON and HOME[buff] not in types and types & (forms(buff, texts) - {HOME[buff]}):
        where = SAID[next(f for f in FORMS if f in types)]
        return [{"label": f"{buff} in the main skill's form*", "value": f"stays up in {where}", "confidence": "HIGH", "entry": ENTRY,
                 "basis": f"\"{line}\" (the talisman's Blood suffix): without it, suppressed in {where}: 0",
                 "play": f"Use {buff}, then go back to {main_name}: the talisman's line keeps it up"}]
    return []
