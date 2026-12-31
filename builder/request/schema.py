"""The build request: everything a user can ask of the optimizer (PLAN.md §4).

Names (skills, supports, passives, uniques, augments) are written as PoB shows them; the
constraint compiler resolves and validates them against the game data.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from builder import timeless_draw


def weapon_set_points(request) -> int:
    """(GGG5; the manager's ruling 11 Dec 12:14) The extra weapon-set passive points a request counts: its own
    extra_weapon_set_points when set, else Olroth's Boon's one under the 1.0 rules (LogbookQuestRune1: "Grants one Weapon
    Set Passive Skill Point"; an endgame Expedition reward taken like the other Boons) and 0 under 0.5."""
    value = getattr(request, "extra_weapon_set_points", None)
    if value is not None:
        return int(value)
    from builder import rules10

    if not rules10.on():
        return 0
    # (GGG6; AFTER_LAUNCH, quest rewards by request level) an endgame Boon: from QUEST_ENDGAME_LEVEL, as the other three
    level = getattr(request, "level", None)
    if quest_by_level() and level is not None and int(level) < QUEST_ENDGAME_LEVEL:
        return 0
    return 1


# (GGG6) The level the endgame Expedition Boons count from (= engine/bridge.lua BRIDGE_QUEST.ENDGAME_LEVEL: maps start at
# area level 65; a labelled assumption, MEDIUM), and the switch for counting quest rewards by the request's level
# (POE2_QUEST_BY_LEVEL=0: every reward at any level, as before)
QUEST_ENDGAME_LEVEL = 65


def quest_by_level() -> bool:
    import os

    return os.environ.get("POE2_QUEST_BY_LEVEL", "1").strip() != "0"

SCHEMA_VERSION = 1


class WeaponSwap(StrEnum):
    MUST = "must"
    MAY = "may"
    NEVER = "never"


class Offhand(StrEnum):
    ANY = "any"
    NONE = "none"
    SHIELD = "shield"
    FOCUS = "focus"
    QUIVER = "quiver"
    WEAPON = "weapon"  # dual wield


class DefenceStyle(StrEnum):
    """Which defence layers the gear leans on. CI and Mind over Matter are keystones: require them
    under `require.passives`."""

    ANY = "any"
    ARMOUR = "armour"
    EVASION = "evasion"
    ENERGY_SHIELD = "energy_shield"
    ARMOUR_EVASION = "armour_evasion"
    ARMOUR_ENERGY_SHIELD = "armour_energy_shield"
    EVASION_ENERGY_SHIELD = "evasion_energy_shield"
    HYBRID = "hybrid"


class GearTier(StrEnum):
    LEAGUE_START = "league_start"
    MID = "mid"
    ENDGAME = "endgame"
    MIRROR = "mirror"


class Objective(StrEnum):
    BOSS = "boss"
    BALANCED = "balanced"  # boss damage and clear speed together (the default)
    MAPPING = "mapping"


class MapJuice(StrEnum):
    """(R10 MAP1, THE USER 12 Dec: "add the juice setting, but use whatever density a t15 map with 3 tablets spawns,
    roughly, as the default") how dense a mapping request's maps are: builder/search/packs.JUICE."""
    PLAIN = "plain"  # a Waystone with no density lines and no tablets
    T15_3_TABLETS = "t15_3_tablets"  # (the default) a tier-15 Waystone's density lines + 3 tablets


class DamageType(StrEnum):
    PHYSICAL = "physical"
    FIRE = "fire"
    COLD = "cold"
    LIGHTNING = "lightning"
    CHAOS = "chaos"


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=True)


class Choices(Model):
    """Names in each category. Used twice in a request: once as requirements, once as bans."""

    skills: list[str] = []
    supports: list[str] = []
    passives: list[str] = []  # keystones or notables, e.g. "Mind Over Matter"
    uniques: list[str] = []
    item_classes: list[str] = []  # e.g. "Shield", "Two Hand Mace"
    augments: list[str] = []  # runes, Soul Cores, Idols, Ancient Augments
    mechanics: list[str] = []  # gem tags or PoB skill types, e.g. "minion", "CreatesSkeletonMinion"

    def items(self) -> list[tuple[str, str]]:
        return [(category, name) for category, names in self.__dict__.items() for name in names]


class Floors(Model):
    """Numeric minimums. Every floor is optional; none is ever relaxed silently."""

    life: int | None = Field(None, ge=0)
    energy_shield: int | None = Field(None, ge=0)
    life_es: int | None = Field(None, ge=0)  # maximum Life + maximum Energy Shield together (the user's ET request, 12 Nov)
    mana: int | None = Field(None, ge=0)
    ward: int | None = Field(None, ge=0)  # Runic Ward
    max_hit: dict[DamageType, int] = {}
    resists: dict[DamageType, int] = {
        DamageType.FIRE: 75, DamageType.COLD: 75, DamageType.LIGHTNING: 75, DamageType.CHAOS: 75,
    }
    block: int | None = Field(None, ge=0, le=100)
    evade: int | None = Field(None, ge=0, le=100)
    spare_spirit: int | None = Field(None, ge=0)
    # Optional (off by default): recovery against a boss, as a % of the boss's damage per second after mitigation that
    # the build's sustained recovery (Life, Energy Shield and Mana regeneration, leech, on-hit recovery, flasks at the
    # rate a boss fight refills them, and recoup, less what skill costs use) gives back (objective.boss_recovery)
    recovery: int | None = Field(None, ge=0, le=1000)
    # (THE USER, 23 Nov ~01:00: "I (as well as other people I've played with) won't play a build that doesn't have at least
    # 25% inc move speed outside of the campaign") increased movement speed, net of armour penalties (PoB's
    # MovementSpeedMod, not the fight's Chill-adjusted one), DEFAULT 25 for a request at ENDGAME_LEVEL or above; None: no
    # floor. The request can lower it
    movement_speed: int | None = Field(25, ge=-100, le=500)
    # (REQ1; THE USER 18 Dec 2026: "we need to add item rarity as an optional requirement") increased Rarity of Items
    # found, every source PoB applies (gear, passives, jewels, flasks / charms as configured) with the lines PoB leaves
    # unparsed put right (bridge.setItemRarity: Gravebind's / Loreweave's "Your other Modifiers ... do not apply").
    # OFF by default (None); a hard floor like the others when set
    item_rarity: int | None = Field(None, ge=-100, le=10000)
    # (THE USER, 23 Nov ~01:00: "even if someone doesn't specifically put in a 'survivable hit' floor value, it should still
    # strive to make the build tanky enough to survive endgame maps and pinnacle fights") a floor by default: survive one
    # of each ordinary hit type the request's boss deals (boss_hits.hit_sizes, headline reading; the red-flash nukes stay
    # a reported row, made to be walked out of). False: glass cannon allowed
    survive_boss_hits: bool = True


PIN_SLOTS = 5  # support sockets on a fully socketed skill gem (= builder/search/context.SUPPORT_SLOTS; not imported here)


class SkillSupports(Model):
    """(UI2; THE USER 10 Dec: "click on one of the empty slots to force it to use the support in that skill") supports
    pinned to one skill: the search keeps each in that skill's group (never moves it, never drops it); the group's other
    support sockets stay the search's to fill. `skill` is the main skill or a required skill."""

    skill: str
    supports: list[str] = []


class Budget(Model):
    # (THE USER, 22 Nov ~23:50: "don't put any caps on budget ... if I don't put a number in for the budget, it should
    # make me the best possible build without looking at costs") the whole build's spend, any one item may take all of
    # it; None: costs ignored (rares.rare_rules_tier, Context.price_cap)
    divines: float | None = Field(None, ge=0)
    gear_tier: GearTier = GearTier.ENDGAME  # solo self-found only (no prices); ignored when trading
    ssf: bool = False


OWNED_SLOTS = ("Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Belt", "Ring 1", "Ring 2",
               "Ring 3")


class OwnedItem(Model):
    """An exact item the user owns (builder/request/owned.py): its text as the game copies it (Ctrl+C) or PoB exports
    it, and the slot it goes in (None: the item's class decides; a ring or a one-hand weapon must say which)."""

    text: str = Field(min_length=1)
    slot: str | None = None
    wearer: Literal["me", "squire"] = "me"  # (SQUIRE2) "squire": your Summon Squire wears it (builder/request/squire_items.py)


class TimelessSeed(Model):
    """(SEEDS1 part D) The seed and the conqueror of a required Heroic Tragedy or Undying Hate (an owned one, or one to be bought):
    "Remembrancing 4242 songworthy deeds by the line of Medved" is seed 4242, conqueror Medved. Together they say what the jewel
    makes of each notable (builder/timeless_draw.py)."""

    name: str
    seed: int
    conqueror: str


class PickMod(Model):
    """(SLOTS1) A must-have mod on a picked rare: one affix of this mod group (builder/request/slot_picks.slot_options
    gives each slot's groups); the optimizer picks its tier."""

    group: str = Field(min_length=1)
    line: str = ""  # its text as the page shows it (display only)
    # at least this value on the line's first number (SLOTS2: Check request refuses one its best tier can't roll; the
    # search builds the rare with the affix rolled up to it, Search.ensure_picks rebuilds one below it and says so)
    min: float | None = None


class SlotPick(Model):
    """(SLOTS1; THE USER 11 Dec 2026: "click on a slot, add whatever piece of gear you want in that slot, and then the
    optimizer builds around those choices") One gear slot's pick, exactly one kind: `unique` (that unique), `base` (that
    base, the optimizer fills its mods), `mods` (a rare with these mod groups, on `base` if given, the optimizer fills the
    rest) or `text` (an exact item as the game copies it). The search keeps it in that slot. builder/request/slot_picks.py
    checks it (Check request) and lists a slot's options."""

    slot: str
    unique: str | None = None
    base: str | None = None
    mods: list[PickMod] = []
    text: str | None = None
    # The user has it: not priced. None = the default: a pasted item (`text`) is OWNED (THE USER 11 Dec 15:16: the box
    # ticked by default; unticked, the item is priced from the market), any other pick isn't
    owned: bool | None = None


class FocusKind(StrEnum):
    SLOT = "slot"  # one item slot (gear, flask, charm or a jewel socket: "Jewel <node id>")
    GROUP = "group"  # one skill group's supports (its active gem kept)
    TREE = "tree"  # the passive tree and the ascendancy (items, jewels and gems kept)
    # (JEWEL9) one more full jewel round: every jewel, the jewel sockets in the tree (and the points to reach them), the
    # items its own trials change (jewel-socket uniques, Cadigan's Epiphany, Zarokh's Gift); gems and other items kept
    JEWELS = "jewels"


class Focus(Model):
    """(SEARCHD1; the user, 24 Nov: "options to continue working on the overall build, or to optimize a single item or
    skill or the tree") optimize only this part of the seed build (seed_code); everything else is held exactly as it is."""

    kind: FocusKind
    slot: str | None = None  # kind slot: PoB's slot name, e.g. "Helmet", "Ring 1", "Jewel 26725"
    skill: str | None = None  # kind group: the group's first gem (its active skill)
    group: int | None = None  # kind group: PoB's group index, when it still holds `skill`


class OriginKind(StrEnum):
    CONTINUE = "continue"
    FOCUS = "focus"


class Origin(Model):
    """(SEARCHD1) Where a Continue or optimize-one-part run started: the result it came from. A run with an origin never
    delivers less than its seed build (seed_code) scored now: the seed is the floor."""

    kind: OriginKind
    result: str | None = None  # the saved result's file name (data/results)
    dps: float | None = None  # that result's delivered DPS, for the before / after
    label: str | None = None
    # (FINALIZE12; the manager's brief (1b)) that result's gear, slot -> {name, base, price, confidence, rare, unique,
    # owned}: the seed's items are the tool's own from that result, not the user's, so they keep its price and say where
    # they came from (None: a request made before this field; its kept items say their price isn't known)
    items: dict[str, dict] | None = None
    # (MAINRULE2) that result's CENTRAL skill (its Skeleton.main_skill: the search's own choice, not a user requirement):
    # a Continue run starts from it instead of screening every skill again (the app check POE2T8202; before MAINRULE2 the
    # Continue path put it in main_skill, a field that now folds into the REQUIRED skills). None: screen as usual
    central_skill: str | None = None
    # (SQUIRE2) what that result's Squire wore, his slot -> the item (origin_squire): PoB's code can't hold it, so without
    # this a Continue would start with a bare Squire
    squire_items: dict[str, dict] | None = None


ORIGIN_ITEM_FIELDS = ("name", "base", "price", "confidence", "rare", "unique", "owned")


def origin_items(result: dict) -> dict[str, dict]:
    """(FINALIZE12) A saved result's gear as Origin.items: each slot's name, base, price, confidence and kind."""
    return {slot: {k: item.get(k) for k in ORIGIN_ITEM_FIELDS}
            for slot, item in (result.get("gear") or {}).items() if isinstance(item, dict)}


def origin_squire(result: dict) -> dict[str, dict]:
    """(SQUIRE2) A saved result's Squire gear as Origin.squire_items (each with its text: `raw`); a copy of your own weapon
    is no item of his, and a result made before the text was kept has none to give."""
    return {slot: dict(item) for slot, item in (result.get("squire_gear") or {}).items()
            if isinstance(item, dict) and item.get("raw") and not item.get("copy_of_yours")}


class BuildRequest(Model):
    schema_version: int = SCHEMA_VERSION
    name: str = "Untitled request"
    notes: str = ""

    league: str | None = None  # None: the current challenge league
    hardcore: bool = False
    level: int = Field(95, ge=1, le=100)
    # Main-budget passive points beyond level and quests. (THE MANAGER'S RULING 28 Nov 07:48, R54-7 / R71-4: DEFAULT 1,
    # the Martyr of the First Edict's free point: each league (HC / SSF apart) has its own Martyr, Forbidden Rites has
    # them on Standard, HC and SSF (MEDIUM), the point is on the main budget (MEDIUM), gated behind the Fortress / Arbiter
    # of Ash; 61 + 9 of 238 real level-90+ pastes spend it. The default 0 left every search-made build a point short. 0:
    # a character who hasn't opened the Fortress, or a new league before its first Martyr. Was 0 until 28 Nov.)
    extra_passive_points: int = Field(1, ge=0, le=2)
    # (SEARCH39, the manager's ruling 24 Nov 01:59; RESEARCH56 R56-13) weapon-set passive points beyond quests: they raise
    # each weapon set's allowance. Olroth's Boon grants one ("Grants one Weapon Set Passive Skill Point", poe2db: HIGH);
    # the Martyr's point most likely doesn't (MEDIUM-LOW, UNVERIFIED). (GGG5, the manager's ruling 11 Dec 12:14) DEFAULT None:
    # the rules decide (weapon_set_points below): 1 under the 1.0 rules, where Olroth's Boon is taken like the other
    # endgame Expedition Boons (engine/bridge.lua BRIDGE_R10.addEndgameBoons), 0 under 0.5 (as before). An explicit
    # 0 / 1 / 2 (the page's Olroth's Boon box sends one) wins.
    extra_weapon_set_points: int | None = Field(None, ge=0, le=2)

    class_name: str | None = None
    ascendancies: list[str] = []  # empty: any (within class_name, if set)
    # (UI3, additive; THE USER 10 Dec: a Require / Ban toggle "on everything you select ... ascendancies") ascendancies
    # the build may NOT use: taken out of what `ascendancies` / class_name allow
    banned_ascendancies: list[str] = []
    # (MAINRULE2; THE USER 19 Dec, the later ruling, memory named-main-involvement) NO main-skill category: the request's
    # one skill list is require.skills (what the build must include; the search adds others up to the button cap and
    # maximizes total boss DPS). These two fields stay ONLY so an old request (or an API client) still loads: the
    # validator below folds them into require.skills (first, in order) and leaves them empty. The search's own "main"
    # (the central skill of a candidate: Skeleton.main_skill, the PoB main group) is set by the search, never here.
    main_skill: str | None = None  # (legacy input only: always None after validation)
    main_skills: list[str] = []  # (legacy input only, MAINRULE1's several mains: always [] after validation)
    max_buttons: int | None = Field(None, ge=1, le=12)  # player-pressed skills only

    require: Choices = Choices()
    forbid: Choices = Choices()
    # (UI2, additive: empty = today's behaviour) supports forced into a given skill's group (SkillSupports). The older
    # require.supports still means "in the main skill's group" (Gems.add_required_supports)
    skill_supports: list[SkillSupports] = []
    # (UI5, additive; THE USER 10 Dec, of a ban switched on in a skill's support slot: "That skill only") supports kept
    # out of ONE skill's group (builder/search/pins.py); they may still go in any other group. forbid.supports stays
    # the build-wide ban. Same shape as skill_supports: `supports` are the banned names
    skill_banned_supports: list[SkillSupports] = []

    weapon_type: str | None = None  # an item class, e.g. "Bow"
    weapon_unique: str | None = None
    # The user's own items (the user, 22 Nov): never counted in the budget. owned_uniques: required uniques (or the
    # weapon unique) the user has; owned_items: exact items pasted in, locked in their slot and built around
    owned_uniques: list[str] = []
    owned_items: list[OwnedItem] = []
    timeless_seeds: list[TimelessSeed] = []  # one for each required Timeless jewel whose seed is given
    # (UI3, additive; THE USER 10 Dec: "if I have an expensive augment or lineage support or something, there's no way to
    # tell it not to price those") gems (lineage supports; any priced gem) and augments (runes, Soul Cores, Idols) the
    # user owns. (UI5; THE USER 10 Dec: "if 'owned' is checked, it means that copy is free. if I own two of something
    # and want them both used in a build, then I'll add another") each listed name frees ONE copy: a name listed twice
    # frees two; copies the build uses beyond them are priced (State.spent, shopping.shopping_list). owned_uniques too
    owned_gems: list[str] = []
    owned_augments: list[str] = []
    offhand: Offhand = Offhand.ANY
    weapon_swap: WeaponSwap = WeaponSwap.MAY
    # (SLOTS1; THE USER 11 Dec: a required Benevolence went to weapon swap "instead of the primary") a required hand item
    # (a name from require.uniques, or an item class from require.item_classes) goes in WEAPON SET 1. Listing it here is
    # the user's explicit "may go in weapon swap" tick: only then may the search put it in weapon set 2 (or Master at Arms'
    # set 3: THE USER 11 Dec 15:16, any set but set 1 needs it), where it does nothing for the main skill (the result's
    # first line says so). Default empty (off): set 1 only
    weapon_swap_items: list[str] = []
    # (SLOTS1) per-slot picks from the inventory screen (SlotPick); a slot not listed: the optimizer decides
    slot_picks: list[SlotPick] = []

    defence: DefenceStyle = DefenceStyle.ANY
    floors: Floors = Floors()
    budget: Budget = Budget()

    objective: Objective = Objective.BALANCED
    # The boss the numbers are scored against: a builder/search/bosses.py preset name (its resistances, hits per damage
    # type). None: the default preset (bosses.DEFAULT)
    boss: str | None = None
    dps_gate: float | None = Field(None, ge=0)  # below this, report infeasible with the closest result
    # (R10 MAP1) a mapping request's map density (pack size, Magic / Rare packs): packs.JUICE; boss requests ignore it
    map_juice: MapJuice = MapJuice.T15_3_TABLETS

    # (PREVIEW1; the user, 23 Nov 2026: announced 1.0 content, asterisked, OFF BY DEFAULT) offer the 1.0 preview gems
    # and weapon classes (builder/preview): every number they touch is "1.0 preview, subject to change"
    preview_1_0: bool = False

    # NOT BUILT (UI10, FRESH_AUDIT A4, 21 Dec 2026): nothing in the search reads this (checked: git grep -i exploit
    # over builder/, engine/ and ledger/*.py: no other use of this field outside the page and tests; second source: PLAN.md's
    # Phase 4 row, "Not yet: approval queue, calibration form, exploits"). Its box is off the page; a saved request keeps its value
    allow_exploits: bool = True
    forbid_ledger_entries: list[str] = []

    seed_code: str | None = None  # PoB code to start from
    effort_minutes: int = Field(10, ge=1, le=240)
    focus: Focus | None = None  # (SEARCHD1) optimize only this part of the seed build
    origin: Origin | None = None  # (SEARCHD1) a Continue / focus run: the result it started from, its floor

    @model_validator(mode="before")
    @classmethod
    def _one_main_list(cls, data: Any) -> Any:
        """(MAINRULE2) An old request's main_skill / main_skills (MAINRULE1's several mains) fold into require.skills,
        first and in order (blanks and repeats dropped); both fields are left empty."""
        if not isinstance(data, dict):
            return data
        names = [data.get("main_skill")] + list(data.get("main_skills") or [])
        mains = list(dict.fromkeys(str(n).strip() for n in names if n is not None and str(n).strip()))
        if not mains:
            return {**data, "main_skill": None, "main_skills": []}
        require = data.get("require")
        if isinstance(require, Choices):
            require = require.model_dump()
        require = dict(require or {})
        require["skills"] = list(dict.fromkeys(mains + list(require.get("skills") or [])))
        return {**data, "main_skill": None, "main_skills": [], "require": require}

    def seed_problems(self) -> list[str]:
        problems = []
        for i, asked in enumerate(self.timeless_seeds):
            names = timeless_draw.CONQUERORS.get(asked.name)
            if names is None:
                problems.append(f"{asked.name} has no seed (only {' and '.join(timeless_draw.CONQUERORS)} are Timeless jewels here)")
                continue
            low, high = timeless_draw.pool(timeless_draw.VERSIONS[asked.name])["seeds"]
            if asked.name not in self.require.uniques:
                problems.append(f"a seed is given for {asked.name}, which isn't a required unique")
            if asked.name in [other.name for other in self.timeless_seeds[:i]]:
                problems.append(f"{asked.name}'s seed is given twice")
            if not low <= asked.seed <= high:
                problems.append(f"{asked.name}'s seed is a number from {low} to {high}, not {asked.seed}")
            if asked.conqueror not in names:
                problems.append(f"{asked.name} is by {', '.join(names[:-1])} or {names[-1]}"
                                + (f", not {asked.conqueror}" if asked.conqueror else ": choose the name on yours"))
        return problems

    @model_validator(mode="after")
    def _consistent(self) -> BuildRequest:
        problems = []
        required = set(self.require.items())
        for category, name in self.forbid.items():
            if (category, name) in required:
                problems.append(f"{name} is both required and forbidden ({category})")
        for pin in self.skill_supports:
            if pin.skill not in self.require.skills:  # (MAINRULE2: one list)
                problems.append(f"supports are pinned to {pin.skill}, which isn't a required skill")
            if len(pin.supports) > PIN_SLOTS:
                problems.append(f"{pin.skill} has {len(pin.supports)} pinned supports; a skill gem holds {PIN_SLOTS}")
            if len(set(pin.supports)) != len(pin.supports):
                problems.append(f"{pin.skill} names a pinned support twice")
            for name in pin.supports:
                if ("supports", name) in set(self.forbid.items()):
                    problems.append(f"{name} is pinned to {pin.skill} and forbidden")
        if len({pin.skill for pin in self.skill_supports}) != len(self.skill_supports):
            problems.append("a skill's pinned supports are listed twice")
        pinned_to = {pin.skill: set(pin.supports) for pin in self.skill_supports}
        for ban in self.skill_banned_supports:  # (UI5) a support kept out of one skill
            if ban.skill not in self.require.skills:  # (MAINRULE2: one list)
                problems.append(f"supports are banned from {ban.skill}, which isn't a required skill")
            for name in ban.supports:
                if name in pinned_to.get(ban.skill, ()):
                    problems.append(f"{name} is both pinned to {ban.skill} and banned from it")
                # (MAINRULE5; the manager's 21 Dec 06:46 decision) "required in the main skill's group and banned from
                # it" read main_skill, None since MAINRULE2's fold: never raised. Required supports go in the search's
                # CENTRAL skill's group (Gems.add_required_supports), unknown here: the setup names a required support
                # banned from the central skill (pins.required_support_problems); here only the per-skill pairs above
        if len({ban.skill for ban in self.skill_banned_supports}) != len(self.skill_banned_supports):
            problems.append("a skill's banned supports are listed twice")
        if self.weapon_unique and ("uniques", self.weapon_unique) in set(self.forbid.items()):
            problems.append(f"weapon {self.weapon_unique} is forbidden")
        for name in self.owned_uniques:
            if name not in self.require.uniques and name != self.weapon_unique:
                problems.append(f"{name} is marked owned but isn't a required unique or the weapon unique")
        problems += self.seed_problems()
        pinned = {name for pin in self.skill_supports for name in pin.supports}
        for name in self.owned_gems:
            if name not in self.require.supports and name not in self.require.skills and name not in pinned:
                problems.append(f"{name} is marked owned but isn't a required skill or support")
        for name in self.owned_augments:
            if name not in self.require.augments:
                problems.append(f"{name} is marked owned but isn't a required augment")
        for name in self.weapon_swap_items:  # (SLOTS1) the "may go in weapon swap" tick sits on a required item
            if name not in self.require.uniques and name not in self.require.item_classes:
                problems.append(f"{name} may go in weapon swap, but it isn't a required unique or item class")
            elif self.weapon_swap == WeaponSwap.NEVER:
                problems.append(f"{name} may go in weapon swap, but the request forbids weapon swap")
        for name in self.banned_ascendancies:
            if name in self.ascendancies:
                problems.append(f"{name} is both required and banned (ascendancies)")
        for item in self.owned_items:
            if item.wearer == "squire":
                from builder.request import squire_items

                if item.slot is not None and item.slot not in squire_items.SLOTS:
                    problems.append(f"your Squire has no {item.slot!r} slot (his: {', '.join(squire_items.SLOTS)})")
                continue
            if item.slot is not None and item.slot not in OWNED_SLOTS:
                problems.append(f"an owned item's slot {item.slot!r} isn't one of: {', '.join(OWNED_SLOTS)}")
        if self.boss:
            from builder.search import bosses

            if self.boss not in bosses.PRESETS:
                problems.append(f"boss {self.boss!r} is not a preset (one of: {', '.join(sorted(bosses.PRESETS))})")
        if self.focus is not None:
            if not self.seed_code:
                problems.append("optimizing one part needs a build to start from (a PoB code)")
            if self.focus.kind == FocusKind.SLOT and not self.focus.slot:
                problems.append("optimizing one item needs its slot")
            if self.focus.kind == FocusKind.GROUP and not self.focus.skill:
                problems.append("optimizing one skill group needs its skill")
        if self.origin is not None and not self.seed_code:
            problems.append("a Continue run needs the build it continues (a PoB code)")
        if problems:
            raise ValueError("; ".join(problems))
        return self
