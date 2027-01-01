"""Local web app: request form, saved requests, PoB code inspection, prices and the rare price
calibration, optimizer runs, and trade-site links for a result's shopping list (made on click).

PoB runs in a worker process (it changes its process's working directory), started on first use.
"""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi import Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError

from builder import settings, timeless_draw
from builder.data import GameData, search_tree_refusal, skill_parts, tree_file_override, unique_versions
from builder.data.prices import RELEASE_LEAGUE, PriceFeed
from builder.data.rare_prices import RarePriceModel
from builder.data.rules import OFF_HAND_ITEMS
from builder.data.trade import RateLimited, TradeClient, TradeError
from builder.market.check import Checks
from builder.pob import codes
from builder.request import schema
from builder import preview
from builder import rules10
from builder.request.constraints import ENDGAME_LEVEL, FACT_FIELDS, compile_request, main_skill, passive_names, passive_rules, player_buttons
from builder.report.calibrate import Calibration
from builder.report.checklist import checklist
from builder.report.display import for_display  # (ROLES11: the one display filter, its note)
from builder.report.shopping import ready_link, shopping_list, trade_link
from builder.report.version_prices import VersionPricing
from builder.request.schema import BuildRequest
from builder.search.context import SUPPORT_SLOTS, make_payload, market_prices
from builder.web.runs import RESULTS_DIR, EditRefused, RunManager, edited
from builder.web.store import RequestStore, StaleVersion
from builder.web import gameart, switched_off, treeart, windowed
from builder.web.guard import LocalOnly
from builder.web.identity import identity
from builder.web.lore import Lore
from builder.web.treedata import synopsis_of, tree_payload

STATIC = Path(__file__).parent / "static"
SHARE_LINKS = [
    # Build-sharing sites PoB itself imports from: (pattern, raw-code URL)
    (re.compile(r"poe\.ninja/(?:poe2/)?pob/([\w-]+)"), "https://poe.ninja/poe2/pob/raw/{}"),
    (re.compile(r"pobb\.in/([\w-]+)"), "https://pobb.in/{}/raw"),
]


class Engine:
    """One PoB worker process, created lazily and shared by requests one at a time."""

    def __init__(self) -> None:
        self._pool = None
        self._lock = threading.Lock()
        self._fits: dict[str, list[str]] = {}  # (UI2) supports_for's answers

    def call(self, method: str, **kwargs):
        from builder.pob.pool import EnginePool

        with self._lock:
            if self._pool is None:
                self._pool = EnginePool(1)
            return self._pool.broadcast(method, **kwargs)[0]

    def facts_of(self, xml: str, fields: list[str] = FACT_FIELDS, squire: dict[str, str] | None = None) -> dict:
        """Load a build and read its facts, with nothing else using the engine in between. (SQUIRE2) `squire` (None: no
        Squire in the build): his slot -> item text, what your Summon Squire wears (no code holds it:
        builder/request/squire_items.py). Then the facts' `squireDps` is his own damage: PoB counts the skill the build was
        saved on, so a build saved on another skill showed none of his."""
        from builder.pob.pool import EnginePool

        with self._lock:
            if self._pool is None:
                self._pool = EnginePool(1)
            self._pool.broadcast("loadXml", xml=xml)
            # (SEEDFIX1) the pasted code's items with the ledger's item corrections, as the search reads them
            from builder.search import pasted_items

            pasted_items.correct_loaded(lambda method, **args: self._pool.broadcast(method, **args)[0])
            if squire:
                from builder.search.squire import his_item

                for slot, raw in sorted(squire.items()):
                    self._pool.broadcast("setSquireGear", slot=slot, raw=his_item(raw), fields=[])
            facts = self._pool.broadcast("facts", fields=fields)[0]
            if squire is not None:
                facts["squireDps"] = self._squire_dps(facts)
            return facts

    def _squire_dps(self, facts: dict) -> float:
        """PoB's damage a second with the Squire's group as the main one (inner.paste_readings' way), on the build just
        loaded. The caller holds the lock."""
        from builder.search.inner import MAIN_DPS_FIELDS
        from builder.search.objective import main_dps
        from builder.search.squire_gear import squire_group

        group = squire_group(facts["skillGroups"])
        if group is None:
            return 0.0
        self._pool.broadcast("setGroup", index=group["index"], main=True, mainActiveSkill=1)
        return main_dps(self._pool.broadcast("stats", fields=MAIN_DPS_FIELDS)[0])

    def supports_for(self, skill: str) -> list[str]:
        """(UI2) The supports PoB says can support `skill` (the bridge's supportCandidates, the search's own test), on an
        empty build holding that skill alone. Remembered per skill."""
        from builder.pob.pool import EnginePool

        with self._lock:
            known = self._fits.get(skill)
            if known is not None:
                return known
            if self._pool is None:
                self._pool = EnginePool(1)
            self._pool.broadcast("newBuild")
            self._pool.broadcast("setGroup", gems=[{"name": skill, "level": 20, "quality": 20}], main=True, fields=[])
            names = self._pool.broadcast("supportCandidates", group=1)[0]["names"]
            self._fits[skill] = names
            return names

    def close(self) -> None:
        if self._pool is not None:
            self._pool.close()


data = GameData()
store = RequestStore()
prices = PriceFeed()
engine = Engine()
runs = RunManager(prices, summarize=lambda xml: synopsis_of(engine.facts_of(xml)))
trade = TradeClient()
checks = Checks(trade)  # (WIN1: the price check)
calibration = Calibration(trade, prices, data)
version_pricing = VersionPricing(trade, prices, data)
lore = Lore(data)


@asynccontextmanager
async def lifespan(_: FastAPI):
    prices.freshen()  # (PRICE1: in the background, only what has grown old)
    yield
    engine.close()


app = FastAPI(title="PoE2 Builder", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def always_revalidate_page(request, call_next):
    # Browsers otherwise keep showing an old page after an update; revalidating is free locally. (UI9; the manager
    # 23:00: a restarted server's new page wasn't shown) every HTML response, whatever its path, and every static file
    response = await call_next(request)
    if (request.url.path.startswith("/static/") or request.url.path == "/"
            or response.headers.get("content-type", "").startswith("text/html")):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.add_middleware(LocalOnly)  # (UI10, A8: other web pages can't use this server; added last, so it comes first)


@app.get("/api/identity")
def page_identity() -> dict:
    """(UI10, A5; additive) Which PoE2 Builder this is (builder/web/identity.py), so the launcher opens its own only."""
    return identity()


# (UI9; the manager 23:00, a launch-critical bug: after a server update the browser kept the old page and scripts)
# A page shell is sent with each /static/ script and stylesheet URL versioned by that file's content
# (/static/tree.js?v=<hash>): a new build's page always names new URLs, so no cached copy of an old file can be used;
# the shell itself carries an ETag (its own hash) and Last-Modified, and is revalidated on every load (no-cache).
_STATIC_REF = re.compile(r'((?:src|href)="/static/)([^"?#]+)"')
_versions: dict[str, tuple[float, int, str]] = {}


def static_version(name: str) -> str:
    """A short hash of a static file's content (re-read when its size or time changes)."""
    import hashlib

    path = STATIC / name
    try:
        stat = path.stat()
    except OSError:
        return "0"
    known = _versions.get(name)
    if known and known[:2] == (stat.st_mtime, stat.st_size):
        return known[2]
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    _versions[name] = (stat.st_mtime, stat.st_size, digest)
    return digest


def page_shell(request: Request, name: str) -> Response:
    """A page's HTML with versioned static URLs, an ETag and Last-Modified; 304 when the browser's copy is current."""
    import hashlib
    from email.utils import formatdate

    path = STATIC / name
    raw = path.read_text(encoding="utf-8")
    html = _STATIC_REF.sub(lambda m: f'{m.group(1)}{m.group(2)}?v={static_version(m.group(2))}"', raw)
    etag = '"' + hashlib.sha256(html.encode("utf-8")).hexdigest()[:16] + '"'
    files = [path] + [STATIC / ref for _, ref in _STATIC_REF.findall(raw) if (STATIC / ref).exists()]
    newest = max(f.stat().st_mtime for f in files)  # the page changes when any file it names does
    headers = {"Cache-Control": "no-cache", "ETag": etag, "Last-Modified": formatdate(newest, usegmt=True)}
    if etag in [tag.strip() for tag in request.headers.get("if-none-match", "").split(",")]:
        return Response(status_code=304, headers=headers)
    return HTMLResponse(html, headers=headers)


@app.get("/")
def index(request: Request) -> Response:
    return page_shell(request, "index.html")


@app.get("/mechanics")
def mechanics_page(request: Request) -> Response:
    """The mechanics catalog (builder/ledger/mechanics.py): every mechanic PoB doesn't simulate, with its plan."""
    return page_shell(request, "mechanics.html")


@app.get("/api/mechanics")
def mechanics_catalog() -> dict:
    from builder.ledger import mechanics

    path = data.dir / "mechanics.json"
    if path.exists():
        stored = json.loads(path.read_text(encoding="utf-8"))
        if stored.get("inputs") == mechanics.inputs_stamp():
            return stored
    # (UI14) none stored, or made from another catalog.yaml / families.yaml / keywords (a catalog edit since): rebuild
    catalog = mechanics.build(data.dir)
    path.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
    return catalog


@app.get("/api/options")
def options() -> dict:
    passives = passive_names(data)
    mechanics = sorted({t for g in data.gems for t in g["tags"]} | {t for g in data.gems for t in g["skillTypes"]}, key=str.lower)
    default_league = prices.default_league()  # (the configured league, the manager 18 Nov 14:50: not poe.ninja's first)
    try:
        leagues = [league["id"] for league in prices.leagues()]
    except OSError:
        leagues = []
    from builder.search.context import unlisted
    league_warnings = prices.league_warnings(default_league, (prices.cache_dir / default_league / "exchange").exists())
    return {
        "data": data.manifest,
        # (UI7) the classes as the search has them: the 1.0 classes the preview modules add (Duelist, Shadow, ...:
        # builder/preview add_class, the same data compile_request checks against), each new one listed in
        # preview_classes for the 1.0 asterisk
        "classes": (shown := form_data()).classes,
        "preview_classes": preview_classes(shown),
        "lists": {
            "skills": data.active_skills, "supports": data.supports, "passives": passives,
            # (UI12; AUDIT84 A67-176) the uniques and item classes from the form's data (form_data: under the 1.0 rules
            # with the preview uniques, e.g. Benevolence, the data the request check uses); 0.5: the plain data
            "uniques": shown.unique_names, "item_classes": shown.item_classes, "augments": data.augments,
            "mechanics": mechanics,
        },
        "weapon_types": data.weapon_types,
        # (PREVIEW1) 1.0 preview names, offered by the form while its "1.0 preview" box is ticked (builder/preview)
        "preview_lists": preview.option_lists(),
        "preview_note": preview.ASTERISK,
        # (MAINRULE3) a skill's parts, {part: its gem} (builder/data/skill_parts: Archon of Chayula's "Chayula's Will"),
        # offered in the Skills list marked "part of <gem>"; a request naming one is folded onto the gem
        "skill_parts": skill_parts.part_names(shown.active_skills),
        "enums": {
            "offhand": [e.value for e in schema.Offhand], "weapon_swap": [e.value for e in schema.WeaponSwap],
            "defence": [e.value for e in schema.DefenceStyle], "gear_tier": [e.value for e in schema.GearTier],
            "objective": [e.value for e in schema.Objective], "damage": [e.value for e in schema.DamageType],
        },
        "defaults": BuildRequest().model_dump(),
        "leagues": leagues,
        "default_league": default_league,
        "default_league_warnings": league_warnings,
        # (UI1) the league the tool moves to on release day (builder/data/prices.py RELEASE_LEAGUE), for the form's note
        "release_league": RELEASE_LEAGUE,
        # (UI2, additive) names in `lists` a new character in the league can't get, each with why: the form's pickers
        # leave them out (THE USER: league-obtainable only); a saved request that names one still shows it
        "unobtainable": unobtainable_names(shown),
        # (MISSING10, additive) supports nobody lists in the league: the search picks none by itself, the form marks them
        "unlisted": {"supports": sorted(unlisted())},
        # (UI2, additive) support sockets per skill gem (the search's SUPPORT_SLOTS), for the skill cards' empty slots
        "support_slots": SUPPORT_SLOTS,
        # (UI2, additive) each unique's item class, so the weapon field lists weapons only
        "unique_types": {u["name"]: u.get("type") for u in shown.uniques},  # (UI12; A67-176: form_data)
        # (UI12, additive) the item classes that sit in a hand (weapons, Shield / Focus / Quiver: the search's
        # required_items._hand_types), for the 'may go in weapon swap' tick on required weapons / off-hands
        # (UI12, additive) the endgame level (constraints.ENDGAME_LEVEL): the page ticks Olroth's Boon from it (GGG6)
        "endgame_level": ENDGAME_LEVEL,
        "hand_classes": sorted(set(data.weapon_types) | set(shown.weapon_types) | set(OFF_HAND_ITEMS)),
        # (SEEDS1, additive) the Timeless jewels: the seeds and the names one can have, for the boxes beside a required one
        "timeless": {name: {"seeds": timeless_draw.pool(version)["seeds"], "conquerors": timeless_draw.CONQUERORS[name]}
                     for name, version in timeless_draw.VERSIONS.items()},
        # (UI3, additive) the gems the search prices (lineage gems: Context.gem_price), for the form's 'owned' boxes
        # (uniques and augments are all priced)
        "priced_gems": sorted({g["name"] for g in data.gems if g.get("lineage")}),
        # (UI6, additive) the curated Mechanics box: groups, entries with the game's definitions, the raw names each
        # stands for (a saved request's raw tag shows as its entry), the dropped flag families with their evidence
        "mechanics_catalog": mechanics_catalog_cached(),
        # (UI6, additive) THEME1's themes (builder/search/themes.py, branch theme-1) when that module is present: the
        # page shows its Themes group (a slider each) only then, and sends 'themes' only when one is set
        **({"themes": themes_list} if (themes_list := theme_options()) else {}),
        # (UI8; UIBREAK1 F19, additive) which rules the server runs: under 1.0 (the default) the 1.0 content is always on
        # (preview.on), so the page hides the 'Include 1.0 preview content' box, which only a 0.5 server reads
        "rules_1_0": rules10.on(),
        # (UI10; FRESH_AUDIT A9, additive) what the search doesn't try yet (its switches that are off), in plain words
        "search_off": switched_off.rows(),
        # (TREE10UI, additive) the page shows GGG's 1.0 preview tree: its label, and (GGG2) the note every result on it
        # carries; "refusal" only while the search can't run on it here (search_tree_refusal: Optimize refuses), else None
        **({"tree_preview": tree_preview()} if tree_file_override() else {}),
    }


def form_data():
    """(UI7) The game data the form offers: the data a default request is checked against (preview.data_for: with the
    1.0 classes, ascendancies, gems and uniques the preview modules add while the 1.0 rules are on)."""
    return preview.data_for(BuildRequest(), data)


_shown_lore: dict[int, Lore] = {}


def shown_lore() -> Lore:
    """(UI12; AUDIT84 A67-176) The game's words for the form's data (form_data): the plain `lore` under the 0.5 rules,
    else one Lore of the 1.0 copy (with the preview uniques and gems), made once when first asked."""
    shown = form_data()
    if shown is data:
        return lore
    if id(shown) not in _shown_lore:
        _shown_lore[id(shown)] = Lore(shown, lore.root)
    return _shown_lore[id(shown)]


def preview_classes(shown) -> dict[str, list[str]]:
    """(UI7) The classes and ascendancies the preview modules added (marked 'preview' in the tree's classes): class ->
    its added ascendancies (every one, for an added class)."""
    out: dict[str, list[str]] = {}
    for c in shown.tree["classes"]:
        added = [a["name"] for a in c["ascendancies"] if c.get("preview") or a.get("preview")]
        if added:
            out[c["name"]] = added
    return out


def mechanics_catalog_cached() -> dict:
    from builder.request import mechanics_catalog

    cached = getattr(mechanics_catalog_cached, "value", None)
    if cached is None:
        cached = mechanics_catalog_cached.value = mechanics_catalog.catalog(data, mechanics_catalog.game_dir(data))
    return cached


def theme_options() -> list[dict]:
    try:
        from builder.search import themes
    except ImportError:
        return []
    return themes.catalog()


GRANTS_SKILL = re.compile(r"Grants Skill: (?:Level \S+ )?(.+?)\s*$")  # (Context.granted_by's pattern)


def granted_skill_names(game) -> set[str]:
    """(THE USER 14 Dec) The skills an obtainable unique (not gone_unique), a passive or a non-hidden weapon base grants,
    by the name in its "Grants Skill:" line, the same reading as builder/search/context.Context.granted_by."""
    from builder.search.context import gone_unique

    names: set[str] = set()
    for unique in game.uniques:
        if gone_unique(unique["name"], unique.get("raw")):
            continue
        for line in (unique.get("raw") or "").splitlines():
            if m := GRANTS_SKILL.search(re.sub(r"\{[^}]*\}", "", line)):
                names.add(m.group(1))
    for node in game.tree["nodes"]:
        for line in node.get("stats") or []:
            if m := GRANTS_SKILL.search(line):
                names.add(m.group(1))
    for base in game.bases:
        if base.get("hidden"):
            continue
        for line in (base.get("implicit") or "").splitlines():
            if not line.startswith("{") and (m := GRANTS_SKILL.match(line)):
                names.add(m.group(1))
    from builder.preview import new_nodes  # (MAINRULE3: the 1.0 virtual nodes, Herald of the Dreamer's Herald of Chayula)

    names |= {skill for _node, skill, _ascendancy in new_nodes.grants()}
    from builder.search import granted_sources  # (U270: a weapon's own attack, a rare's suffix, an item a passive gives)

    return names | (granted_sources.names(game) if granted_sources.on() else set())


def unobtainable_names(game=None) -> dict[str, dict[str, str]]:
    """The gems and uniques no character in the league can get (builder/search/context: PoB's legacy gems bar
    LIVE_LEGACY, gone_gems(), gone_unique()), by list, with the reason."""
    from builder.search.context import LIVE_LEGACY, gone_gems, gone_unique, unlisted, waiting_unique

    nobody = unlisted()  # (MISSING10: nobody lists these in the league; the form still offers them, marked: options' "unlisted")
    gone = {name: why for name, why in gone_gems().items() if name not in nobody}
    out: dict[str, dict[str, str]] = {"skills": {}, "supports": {}, "uniques": {}}
    offered: set[str] = set()
    granted = granted_skill_names(game or data)  # (THE USER 14 Dec: every item-granted skill must be selectable)
    for gem in data.gems:
        name = gem["name"]
        if name in granted and not gem["support"]:
            # (THE USER 14 Dec, "if any item-granted skill can't be selected as a main or secondary skill": Tear Through
            # Reality) a skill an obtainable unique, passive or weapon base grants stays selectable even when its free
            # gem copy is gone (gone_gems: Solar Orb, Coiling Bolts; the 1.0 overlay's stubs, whose liveness reads "dead
            # in files" because a granted skill has no gem item). The search never sockets it as a gem (Context.gems
            # still leaves it out); it brings its source (Context.skill_source / granted_by, skeletons.skill_problems).
            offered.add(name)
            continue
        if name in gone:
            why = gone[name]
        elif gem.get("legacy") and name not in LIVE_LEGACY:
            why = "a legacy gem (Path of Building's data; not in the current game)"
        else:  # (an item- or passive-granted skill stays: a request may require it, the search brings its source)
            offered.add(name)
            continue
        out["supports" if gem["support"] else "skills"][name] = why
    for key in ("skills", "supports"):  # a name one gem offers stays (four names are shared by two gems: COV30)
        out[key] = {name: why for name, why in out[key].items() if name not in offered}
    uniques = (game or data).uniques  # (UI12; A67-176: the form's data, with the 1.0 preview uniques)
    kept = {u["name"] for u in uniques if not gone_unique(u["name"], u.get("raw"))}
    out["uniques"] = {u["name"]: waiting_unique(u["name"]) or "can no longer be obtained (builder/search/context.GONE_UNIQUES)"
                      for u in uniques if u["name"] not in kept}
    return out


def parse_request(body: dict) -> BuildRequest:
    try:
        return BuildRequest.model_validate(body)
    except ValidationError as error:
        raise HTTPException(422, detail=[{"field": ".".join(map(str, e["loc"])), "message": plain_message(e["msg"])}
                                         for e in error.errors()])


def plain_message(text: str) -> str:
    """(UI8; UIBREAK1 F6) pydantic's 'Value error, ' / 'Assertion failed, ' prefix off a request error the page shows."""
    for prefix in ("Value error, ", "Assertion failed, "):
        if text.startswith(prefix):
            return text[len(prefix):]
    return text


def issues_of(request: BuildRequest) -> list[dict]:
    return [issue.__dict__ for issue in compile_request(request, preview.data_for(request, data)).issues] + league_issues(request)


def league_issues(request: BuildRequest) -> list[dict]:
    """(UI10; FRESH_AUDIT A7) A league poe.ninja doesn't list, said by Check request (the search goes ahead with no unique,
    gem or currency prices for it). A warning: its list may be older than the league. Read from the cached list, and
    nothing is said while none is cached."""
    listed = prices.listed_leagues() if request.league else None
    if not listed or request.league in listed:
        return []
    return [{"level": "warning", "field": "league", "message":
             f"'{request.league}' isn't a league poe.ninja lists ({', '.join(listed)}), so the search may have no prices "
             "for it. Pick one from the list, or leave it empty for the usual one."}]


# The passive tree page (interactive tree for the request form and for results) ------------------

_tree_cache: dict = {}
_allocation_cache: dict[str, dict] = {}


@app.get("/api/tree")
def passive_tree() -> dict:
    if "tree" not in _tree_cache:
        _tree_cache["tree"] = tree_payload(data.page_tree, passive_rules(data))  # (GGG2: the page's tree, PoB's names)
    return _tree_cache["tree"]


@app.get("/api/tree/art")
def tree_art() -> dict:
    """Where each icon and frame sits in the art images (built from PoB's sprite sheets on first use)."""
    try:
        return treeart.ensure(data)
    except (treeart.ArtUnavailable, OSError, ValueError) as error:
        raise HTTPException(404, f"no tree art: {error}")


@app.get("/api/tree/art/{name}")
def tree_art_image(name: str) -> FileResponse:
    path = treeart.art_dir() / name
    if name not in treeart.FILES or not path.exists():
        raise HTTPException(404, "no such image")
    return FileResponse(path, headers={"Cache-Control": "public, max-age=86400"})


def radius_view(jewel: dict) -> dict:
    """What the result tree draws for a radius jewel (keeps the payload small: no nodes merely in reach)."""
    return {"socket": jewel["socket"], "name": jewel["name"], "radius": jewel["radius"],
            "centres": jewel.get("centres") or [jewel["socket"]], "affected": jewel.get("affected") or [],
            "unconnected": jewel.get("unconnected") or [], "allowsUnconnected": bool(jewel.get("allowsUnconnected")),
            # The larger Time-Lost radius (custom model): the radius and the passives it adds
            "enlarged": jewel.get("enlarged")}


class AllocatedBody(BaseModel):
    code: str


@app.post("/api/tree/allocated")
def allocated_passives(body: AllocatedBody) -> dict:
    """The passive tree nodes a PoB code allocates, from loading it in the engine."""
    code = body.code.strip()
    if code not in _allocation_cache:
        try:
            xml = codes.decode(code)
        except Exception as error:
            raise HTTPException(400, f"That doesn't look like a PoB code ({error}).")
        facts = engine.facts_of(xml, fields=[])
        if len(_allocation_cache) >= 16:
            _allocation_cache.pop(next(iter(_allocation_cache)))
        _allocation_cache[code] = {
            "ids": [p["id"] for p in facts["passives"]], "className": facts["className"],
            "ascendClassName": facts["ascendClassName"],
            # Socketed radius jewels: their radius and the passives they change or let the tree take
            "radiusJewels": [radius_view(j) for j in facts.get("radiusJewels") or []],
        }
    return _allocation_cache[code]


# The game's own art and font, extracted from the user's own game into data/ (UI1; builder/web/gameart.py) ----------

@app.get("/api/art")
def art_index() -> dict:
    """Which image each gem, skill, unique and base uses, the tooltip pieces and the fonts; {"available": false} until
    the art is extracted (the page then shows placeholders)."""
    index = gameart.load_index()
    return {"available": True, **index, "job": gameart.status} if index else {"available": False, "job": gameart.status}


@app.post("/api/art/extract")
def art_extract() -> dict:
    return gameart.start()


@app.get("/api/art/{group}/{name}")
def art_file(group: str, name: str) -> FileResponse:
    folder = gameart.current()
    if folder is None or group not in ("img", "fonts") or "/" in name or "\\" in name or name.startswith("."):
        raise HTTPException(404, "no such file")
    path = folder / group / name
    if not path.is_file():
        raise HTTPException(404, "no such file")
    return FileResponse(path, headers={"Cache-Control": "public, max-age=604800"})


# The game's own words for hover cards (UI1) ------------------------------------------------------

@app.get("/api/supports_for/{skill:path}")
def supports_for(skill: str) -> dict:
    """(UI2) The supports that can go in `skill`'s group (PoB's support rules, as the search reads them), for a skill
    card's support slots. 404 for a name that isn't an active skill."""
    if skill not in set(data.active_skills):
        raise HTTPException(404, f"unknown skill {skill!r}")
    try:
        names = engine.supports_for(skill)
    except Exception as error:  # noqa: BLE001 (PoB failed: the page offers every support, and says so)
        return {"skill": skill, "supports": None, "error": str(error)}
    return {"skill": skill, "supports": names}


@app.get("/api/search_text")
def search_text() -> dict:
    """(UI9, additive) What each picker entry can also be found by: {skills | supports | uniques | augments: {name:
    text}}, the gems' descriptions and stat lines, the uniques' and augments' mod lines (builder/web/search_text.py)."""
    from builder.web import search_text as st
    from builder.web.lore import tables_dir

    shown = shown_lore()  # (UI12; AUDIT84 A67-176: the form's data: a 1.0 preview unique is found by its lines too)
    return st.cached(shown.data, shown.index(), tables_dir(shown.root))


@app.get("/api/lore/keywords")
def lore_keywords() -> dict:
    """Every game keyword's id and term (KeywordPopups), so the page can mark keywords in any text."""
    return lore.keywords()


@app.get("/api/lore/{kind}/{name:path}")
def lore_entry(kind: str, name: str) -> dict:
    """A gem, keyword, passive, unique or base, in the game's words (builder/web/lore.py)."""
    entry = shown_lore().get(kind, name)  # (UI12; A67-176: a 1.0 preview unique's card text too)
    if entry is None:
        raise HTTPException(404, f"no {kind} called {name}")
    return entry


@app.get("/api/requests")
def list_requests() -> list[dict]:
    return store.list()


@app.get("/api/requests/{request_id}")
def get_request(request_id: int) -> dict:
    request = store.get(request_id)
    if request is None:
        raise HTTPException(404, "no such request")
    # (UI8, additive) the row's version: the page sends it back with Save, so a stale copy isn't silently overwritten
    return {**request.model_dump(), "saved_version": store.version(request_id)}


class SaveBody(BaseModel):
    id: int | None = None
    request: dict
    # (UI8) the version the page opened (GET's saved_version): a row saved since then is a 409 'stale' unless
    # overwrite is set (the user chose Overwrite); absent: no check (older pages)
    version: int | None = None
    overwrite: bool = False


@app.post("/api/requests")
def save_request(body: SaveBody) -> dict:
    request = parse_request(body.request)
    try:
        request_id, recreated, version = store.save_checked(request, body.id, None if body.overwrite else body.version)
    except StaleVersion as stale:
        raise HTTPException(409, detail={"stale": True, "current": stale.current, "message":
                                         "This request changed in another tab since you opened it."})
    reply = {"id": request_id, "issues": issues_of(request), "version": version}
    if recreated:
        # (UI8; UIBREAK1 F13) its saved copy was deleted elsewhere: it was saved again as a new entry
        reply["note"] = "Its saved copy had been deleted (in another tab or the Library), so it was saved again as a new entry."
    return reply


@app.delete("/api/requests/{request_id}")
def delete_request(request_id: int) -> dict:
    store.delete(request_id)
    return {"ok": True}


@app.get("/api/rules")
def request_rules() -> list[dict]:
    """(UI3, additive) the rule table behind the form's 'can't be met' notices: each rule's evidence and the exceptions
    searched (builder/request/legal.py)."""
    from builder.request import legal

    return legal.table()


@app.post("/api/validate")
def validate(body: dict) -> dict:
    from builder.request import squire_items

    request = parse_request(body)
    # (SQUIRE2, additive) "squire": the request holds a Squire, so the page shows whose item a pasted one is
    return {"issues": [*issues_of(request), *budget_issues(request)], "squire": squire_items.in_request(request)}


def budget_issues(request: BuildRequest) -> list[dict]:
    """(MISSING9 O10; THE USER 24 Dec) What the form says when something required costs more than the whole budget: it counts as
    already owned (missing9.settle). From the saved prices; none, or nothing required, says nothing."""
    from builder.search import missing9

    require = request.require
    if request.budget.divines is None or request.budget.ssf or not (
            require.uniques or require.supports or require.skills or require.augments or request.weapon_unique
            or request.skill_supports or any(pick.unique for pick in request.slot_picks)):
        return []
    try:
        table = prices.table(request.league, refresh=False)
    except Exception:  # (no saved prices: the search says so itself)
        return []
    note = missing9.form_note(request, data, market_prices(table))
    return [{"level": "warning", "field": "budget.required", "message": note}] if note else []


@app.post("/api/slots/layout")
def slots_layout(body: dict) -> dict:
    """(UI11, additive; THE USER 11 Dec: the Build page's inventory screen, whose slots follow the build: "ritualist
    having 3 ring slots and master at arms having 3 weapon swaps") The inventory screen this request's build can have:
    SLOTS1's slot_picks.slot_layout (each slot's state yes / if / no, why, and whether PoB can score it) plus its notes."""
    from builder.request import slot_picks

    request = parse_request(body)
    return slot_picks.slot_layout(request, preview.data_for(request, data))  # (UI12; A67-176: the request check's data)


@app.get("/api/slots/options")
def slots_options(slot: str, base: str | None = None) -> dict:
    """(UI11, additive) What a slot's picker offers: its item classes, bases, uniques and rollable mod groups
    (slot_picks.slot_options; with `base`: that base's groups)."""
    from builder.request import slot_picks

    if slot not in slot_picks.pick_slots():
        raise HTTPException(404, detail=f"no slot named {slot!r}")
    # (UI12; AUDIT84 A67-176) the form's data: under the 1.0 rules its uniques include the preview ones (Benevolence);
    # the preview's own bases are hidden (they carry their uniques and are never offered as rares: preview.add_bases),
    # so they are left out of the slot's base list
    shown = form_data()
    got = slot_picks.slot_options(shown, slot, base)
    hidden = {b["name"] for b in shown.bases if b.get("hidden")}
    # (UI12; SLOTS2 e5bbc7ab2) each mod group's best-tier top roll (mod_groups' 'top'), for the 'at least' box
    base_row = next((b for b in slot_picks.slot_bases(shown, slot) if b["name"] == base), None) if base else None
    tops = {g: row.get("top") for g, row in slot_picks.mod_groups(shown, slot, base_row).items()}
    return {**got, "bases": [b for b in got["bases"] if b["name"] not in hidden],
            "mods": [{**m, "top": tops.get(m["group"])} for m in got["mods"]]}


class SlotCardBody(BaseModel):
    slot: str
    unique: str | None = None
    base: str | None = None
    mods: list[dict] = []
    text: str | None = None


@app.post("/api/slots/card")
def slots_card(body: SlotCardBody) -> dict:
    """(UI11, additive) The in-game item card a slot's pick shows (itemcard.js draws it): a unique's own card (PoB's
    text, its current version), a base as a Normal item, a rare with must-have mods (their lines with '#' for the
    numbers the optimizer picks), or a pasted item as the game copied it. {card, error, slot}."""
    from builder.request.itemtext import parse
    from builder.request.owned import read_item

    shown = form_data()  # (UI12; AUDIT84 A67-176: the form's data, with the 1.0 preview uniques and their bases)
    if body.text:
        from builder.request import slot_picks

        # (UI12; AUDIT82 A67-156) the slot read_item knows: a swap slot reads as its set 1 twin (slot_picks.read_slot)
        read = read_item(body.text, shown, slot_picks.read_slot(body.slot) if body.slot else None)
        return {"card": read.card, "error": read.error, "slot": read.slot, "slots": read.slots}
    if body.unique:
        found = next((u for u in shown.uniques if u.get("name") == body.unique), None)
        if found is None:
            return {"card": None, "error": f"no unique named {body.unique!r}", "slot": body.slot}
        return {"card": parse(found.get("raw") or "", shown).card(), "error": None, "slot": body.slot}
    lines = [str(m.get("line") or m.get("group") or "") for m in body.mods]
    if body.base:
        rarity = "Rare" if lines else "Normal"
        name = "Rare: the optimizer fills the rest" if lines else body.base
        text = "\n".join([f"Rarity: {rarity}", *([name] if lines else []), body.base, *lines])
        return {"card": parse(text, shown).card(), "error": None, "slot": body.slot}
    if lines:
        return {"card": {"rarity": "RARE", "name": "Rare: the optimizer fills the rest", "base": f"any {body.slot} base",
                         "properties": [], "requires": {}, "mods": [{"text": line, "kind": "explicit"} for line in lines],
                         "flags": []}, "error": None, "slot": body.slot}
    return {"card": None, "error": "the pick names no item", "slot": body.slot}


class OwnedBody(BaseModel):
    text: str
    slot: str | None = None
    taken: list[str] = []  # (UI8, additive) the slots the user's other items hold: 'Auto' puts a ring in a free one
    wearer: str = "me"  # (SQUIRE2, additive) "squire": your Summon Squire wears it


@app.post("/api/owned/read")
def read_owned(body: OwnedBody) -> dict:
    """What an item the user pasted reads as (its name, base, class and slots, or why it can't be read): the page's
    "Your own items" box (builder/request/owned.py)."""
    from builder.request.owned import read_item

    return read_item(body.text, form_data(), body.slot or None, body.taken, body.wearer).describe()


class InspectBody(BaseModel):
    code: str
    request: dict | None = None
    # (UI10; UIBREAK3 F44, additive) "form": judge against `request` even when the code is a saved result's (by default
    # a saved result's code is judged against that result's own request)
    against: str | None = None


def resolve_code(text: str) -> str:
    """A PoB code, or a poe.ninja / pobb.in share link the user pasted (fetched like PoB does)."""
    text = text.strip()
    for pattern, raw_url in SHARE_LINKS:
        match = pattern.search(text)
        if match:
            request = urllib.request.Request(raw_url.format(match.group(1)), headers={"User-Agent": prices.user_agent})
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read().decode("utf-8").strip()
    return text


def squire_wears(form: dict | None, match: dict | None) -> dict[str, str]:
    """(SQUIRE2) What the checked build's Squire wears, his slot -> item text: the form's items marked as his, else what the
    saved result with this code gave him."""
    from builder.request.owned import read_item

    his: dict[str, str] = {}
    for item in (form or {}).get("owned_items") or []:
        if isinstance(item, dict) and item.get("wearer") == "squire":
            read = read_item(str(item.get("text") or ""), form_data(), item.get("slot") or None, taken=list(his), wearer="squire")
            if not read.error:
                his[read.slot] = read.text
    if not his and match:
        try:
            saved = json.loads((RESULTS_DIR / match["name"]).read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError):
            return his
        his = {slot: item["raw"] for slot, item in schema.origin_squire(saved).items()}
    return his


@app.post("/api/inspect")
def inspect(body: InspectBody) -> dict:
    try:
        code = resolve_code(body.code)
        xml = codes.decode(code)
    except Exception as error:  # bad base64/zlib, or the link didn't resolve
        raise HTTPException(400, f"That doesn't look like a PoB code or share link ({error}).")
    from builder.request import squire_items

    match = result_with_code(code)
    has_squire = squire_items.in_xml(xml)
    his = squire_wears(body.request, match) if has_squire else {}
    facts = engine.facts_of(xml, squire=his) if has_squire else engine.facts_of(xml)
    # (SQUIRE2) the build's damage is his when he deals more than the skill it was saved on; the page says so
    saved = max(facts["stats"].get(k) or 0.0 for k in ("FullDPS", "CombinedDPS", "Minion.CombinedDPS")) if has_squire else 0.0
    his_dps = facts.get("squireDps") or 0.0
    if his_dps > saved:
        facts["stats"]["Minion.CombinedDPS"] = his_dps
    result = {
        "summary": {key: facts[key] for key in ("className", "ascendClassName", "level", "allocated", "ascendancyAllocated")},
        "mainSkill": main_skill(facts),
        "buttons": player_buttons(facts),
        "stats": facts["stats"],
        "warnings": facts["warnings"],
        "items": facts["items"],
        "checks": None,
        # (UI9; UIBREAK2 F31, additive) the code is a saved result's: that result's figures, named beside these
        "result_match": match,
        # (SQUIRE2, additive) a build with a Squire: what he wears here, or that nobody said (null: no Squire)
        # `dps`: his own damage where it is the build's; `saved_dps`: the saved skill's
        "squire": {"wears": sorted(his), "note": None if his else squire_items.MISSING,
                   "dps": his_dps if his_dps > saved else None, "saved_dps": saved} if has_squire else None,
    }
    # (UI10; UIBREAK3 F44) a saved result's code was judged against the Build form's request (the defaults on a fresh
    # page: Chaos res >= 75 'x' where its own page said >= 20 'v'): it is judged against the result's own request,
    # unless the page asks for the form's; `checked_against` says which
    judged = body.request
    result["checked_against"] = None
    own = saved_request_of(result["result_match"]) if body.against != "form" else None
    if own is not None:
        judged = own
        result["checked_against"] = {"kind": "result", "request_name": own.get("name"), "result": result["result_match"]["name"]}
    elif body.request is not None:
        result["checked_against"] = {"kind": "form", "request_name": body.request.get("name"),
                                     "result_has_own": result["result_match"] is not None}
    if judged is not None:
        request = parse_request(judged)
        compiled = compile_request(request, preview.data_for(request, data))
        result["checks"] = [check.__dict__ for check in compiled.check(facts)]
        result["issues"] = [issue.__dict__ for issue in compiled.issues]
    return result


def made_now() -> dict | None:
    """(UI12) inner.made_with() for this server (code version, rules, tree, game data, PoB data), or None when the
    search has no made_with (before SEARCHB30 rides) or it fails."""
    try:
        from builder.search.inner import made_with
    except ImportError:
        return None
    try:
        return made_with()
    except Exception:  # noqa: BLE001 (a stamp must never fail a reload)
        return None


def saved_request_of(match: dict | None) -> dict | None:
    """(UI10; F44) The request a saved result was searched with (its file's "request"), or None."""
    if not match:
        return None
    try:
        request = json.loads((RESULTS_DIR / match["name"]).read_text(encoding="utf-8")).get("request")
    except (OSError, ValueError, KeyError):
        return None
    return request if isinstance(request, dict) else None


@app.get("/api/settings")
def get_settings() -> dict:
    # (FINALIZE5; the manager 11 Dec 23:58 (2)) the Run page's hint: the shortest search time that holds finalize's
    # required tail on this PC at these workers (builder/search/tail_costs.py: its measured costs; None: the switch off)
    from builder.search import tail_costs

    workers = settings.workers()
    return {"workers": workers, "max_workers": settings.max_workers(),
            "recommended_workers": settings.recommended_workers(), "cpu_threads": os.cpu_count(),
            "shortest_minutes": tail_costs.shortest_minutes(workers)}


class SettingsBody(BaseModel):
    workers: int


@app.post("/api/settings")
def update_settings(body: SettingsBody) -> dict:
    settings.set_workers(body.workers)
    return get_settings()


# (TREE10UI; the manager 10 Dec 21:56) A server showing GGG's 1.0 preview tree was look-only while the
# search ran on PoB 0.5's tree. (GGG2) PoB now builds and calculates on tree 1_0 (builder/pob/tree10, GGG1), and the search
# plans on PoB's own 1_0 dump (GameData.tree), so a search starts on it; every way to start or steer a search still
# refuses while search_tree_refusal() says why not (the 1.0 rules off, no 1_0 tree for PoB, or a POE2_TREE_FILE tree)
def refuse_on_preview_tree() -> None:
    if (why := search_tree_refusal()) is not None:
        raise HTTPException(409, why)


def tree_preview() -> dict:
    """(TREE10UI; GGG2) What the page says about the preview tree it shows: label, the result note, refusal (or None)."""
    from builder.search.run import preview_tree_note

    return {"label": data.page_tree.get("label"), "refusal": search_tree_refusal(), "note": preview_tree_note()}


class RunBody(BaseModel):
    request: dict
    id: int | None = None  # the saved request this run belongs to, if any


@app.post("/api/runs")
def start_run(body: RunBody) -> dict:
    refuse_on_preview_tree()
    request = parse_request(body.request)
    errors = [i for i in compile_request(request, preview.data_for(request, data)).issues if i.level == "error"]
    if errors:
        raise HTTPException(422, detail=[{"field": i.field, "message": i.message} for i in errors])
    try:
        record = runs.start(request, body.id)
    except RuntimeError as error:
        raise HTTPException(409, str(error))
    return for_display(record.view())


class ContinueBody(BaseModel):
    """(SEARCHD1; the user, 24 Nov: "options to continue working on the overall build, or to optimize a single item or
    skill or the tree") a new run from a saved result's exact build: its request, its PoB code as the seed (the floor)."""

    result: str  # the saved result's file name (data/results)
    minutes: int = 5
    focus: dict | None = None  # None: Continue the whole build; else schema.Focus (a slot, a skill group or the tree)


def continued_request(result: dict, name: str, minutes: int, focus: dict | None) -> BuildRequest:
    """The request a Continue / Optimize-one-part run gets: the result's own request, its code as the seed, the minutes
    chosen, and where it came from (origin). A focus run starting from a focus result starts afresh on its new part."""
    if not result.get("code"):
        raise HTTPException(422, "that result has no build to continue (no PoB code)")
    request = dict(result["request"])
    # (the app check POE2T8202: a request naming no main skill re-ran the skill screen, 393 setups, on a Continue run: the
    # result's own main skill is the build being continued. MAINRULE2: carried as origin.central_skill, the search's own
    # choice; main_skill would now make it a REQUIRED skill, which the user never asked for)
    central = (result.get("skeleton") or {}).get("main_skill")
    from builder.search import play_state  # (SEARCHB44: the build as it was played, an older result's press rates too)

    request.update(seed_code=play_state.code_of(result), effort_minutes=minutes, focus=focus,
                   origin={"kind": "focus" if focus else "continue", "result": name, "central_skill": central,
                           "dps": (result.get("dps") or {}).get("full"), "label": result.get("label"),
                           "items": schema.origin_items(result), "squire_items": schema.origin_squire(result) or None})
    base = re.sub(r" \((continued|one part: .*)\)$", "", request.get("name") or "Untitled request")
    request["name"] = f"{base} (continued)" if not focus else f"{base} (one part: {focus.get('slot') or focus.get('skill') or 'tree'})"
    return parse_request(request)


@app.post("/api/runs/continue")
def continue_run(body: ContinueBody) -> dict:
    refuse_on_preview_tree()
    path = RESULTS_DIR / body.result
    if path.parent != RESULTS_DIR or path.suffix != ".json" or not path.exists():
        raise HTTPException(404, "no such result")
    if not 1 <= body.minutes <= 240:
        raise HTTPException(422, "minutes must be 1-240")
    result = json.loads(path.read_text(encoding="utf-8"))
    request = continued_request(result, body.result, body.minutes, body.focus)
    errors = [i for i in compile_request(request, preview.data_for(request, data)).issues if i.level == "error"]
    if errors:
        raise HTTPException(422, detail=[{"field": i.field, "message": i.message} for i in errors])
    try:
        record = runs.start(request, None, source=parse_request(result["request"]))
    except RuntimeError as error:
        raise HTTPException(409, str(error))
    return for_display(record.view())


@app.get("/api/runs/current")
def current_run() -> dict:
    record = runs.current()
    return for_display(record.view()) if record else {}


@app.get("/api/runs/{run_id}")
def get_run(run_id: int, since: int = 0) -> dict:
    record = runs.runs.get(run_id)
    if record is None:
        raise HTTPException(404, "no such run")
    return for_display(record.view(since))


@app.post("/api/runs/{run_id}/request")
def update_run_request(run_id: int, body: dict) -> dict:
    """An edit to the request of a run in progress: the search continues from its best build with it. (UI10, A1) The page
    sends {"request": the form now, "was": the form as the run last had it}: what differs is the edit (runs.edited), and a
    Continue / one-part run keeps its part, its starting build and its floor. A bare request is taken whole, as before."""
    refuse_on_preview_tree()
    whole = "request" not in body  # (a request has no field of that name)
    form = parse_request(body if whole else body["request"])
    was = None if whole or body.get("was") is None else parse_request(body["was"])
    record = runs.runs.get(run_id)
    if record is None:
        raise HTTPException(404, "no such run")
    try:
        request = edited(record.request, form, was)
    except ValidationError as error:
        raise HTTPException(422, detail=[{"field": "request", "message": plain_message(e["msg"])} for e in error.errors()])
    except EditRefused as error:
        raise HTTPException(409, str(error))
    errors = [i for i in compile_request(request, preview.data_for(request, data)).issues if i.level == "error"]
    if errors:
        raise HTTPException(422, detail=[{"field": i.field, "message": i.message} for i in errors])
    try:
        return runs.update(run_id, form, was)
    except (RuntimeError, EditRefused) as error:
        raise HTTPException(409, str(error))


@app.post("/api/runs/{run_id}/compare")
def compare_with_run(run_id: int, body: dict) -> dict:
    """(UI10, A1; additive) Whether the form shows this run's request ({"differs": []}), so its edits may reach the run;
    else the fields that differ. A Continue / one-part run started while the form showed something else took the form's
    first edit as its new request, and silently became that other request."""
    if run_id not in runs.runs:
        raise HTTPException(404, "no such run")
    return {"differs": runs.form_differs(run_id, parse_request(body))}


@app.post("/api/runs/{run_id}/cancel")
def cancel_run(run_id: int) -> dict:
    record = runs.runs.get(run_id)
    if record is None:
        raise HTTPException(404, "no such run")
    record.cancel = True
    return {"ok": True}


_result_cards: dict[str, tuple[float, dict]] = {}


def code_hash(code: str) -> str:
    import hashlib

    return hashlib.sha256(code.strip().encode("utf-8")).hexdigest()[:16] if code.strip() else ""


def result_with_code(code: str) -> dict | None:
    """(UI9; F31) The newest saved result whose PoB code is this one: its name and DPS figures, else None."""
    wanted = code_hash(code)
    if not wanted or not RESULTS_DIR.exists():
        return None
    for path in sorted(RESULTS_DIR.glob("*.json"), reverse=True):
        card = result_card(path)
        if card.get("code_hash") == wanted:
            return {"name": path.name, "dps": card.get("dps"), "pob_dps": card.get("pob_dps"), "label": card.get("label")}
    return None


def result_card(path) -> dict:
    """(UI1) What the Library shows of a saved result: its class, main skill, DPS and verdict (cached by file time)."""
    stamp = path.stat().st_mtime
    known = _result_cards.get(path.name)
    if known and known[0] == stamp:
        return known[1]
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    summary = result.get("summary") or {}
    main = next((g["gems"][0]["name"] for g in result.get("groups") or [] if g.get("main") and g.get("gems")), None)
    card = {"label": result.get("label"), "class": summary.get("ascendClassName") or summary.get("className"),
            # (UI2, additive) both names, for the row's class / ascendancy art
            "base_class": summary.get("className"), "ascendancy": summary.get("ascendClassName"),
            "level": summary.get("level"), "main_skill": main, "dps": (result.get("dps") or {}).get("full"),
            "feasible": result.get("feasible"), "request_name": (result.get("request") or {}).get("name"),
            # (UI9; UIBREAK2 F31, additive) PoB's own DPS with the search's assumptions, and the code's fingerprint, so
            # Check a build can name a saved result's numbers beside its own
            "pob_dps": (result.get("dps") or {}).get("pob_full"), "code_hash": code_hash(result.get("code") or "")}
    _result_cards[path.name] = (stamp, card)
    return card


@app.get("/api/results")
def list_results(detail: bool = False) -> list[dict]:
    """Saved optimizer results, newest first; with ?detail=1 each also says its class, main skill, DPS and verdict."""
    paths = sorted(RESULTS_DIR.glob("*.json"), reverse=True) if RESULTS_DIR.exists() else []
    return [{"name": p.name, "saved_at": p.stat().st_mtime, **(for_display(result_card(p)) if detail else {})}
            for p in paths]


_choice_parents: dict[str, str] | None = None


def with_choice_parents(nodes: list[dict]) -> list[dict]:
    """(UI10; UIBREAK3 F42) The result's ascendancy passives, each choose-one OPTION (the tree's isMultipleChoiceOption:
    Crusade of Faith under Lead the Crusade, Point Blank / Far Shot under Projectile Proximity Specialisation, the
    Pathfinder's Concoctions ...) given `option_of`: its parent's name (the linked isMultipleChoice node). The options
    are small nodes, so the header counted them in 'N small passives' and never named the choice. By name: a saved
    result lists names only (older results too)."""
    global _choice_parents
    if _choice_parents is None:
        tree_nodes = {n["id"]: n for n in data.tree["nodes"]}
        _choice_parents = {}
        for node in tree_nodes.values():
            if node.get("isMultipleChoiceOption") and node.get("name"):
                parent = next((tree_nodes[j].get("name") for j in node.get("linked") or []
                               if (tree_nodes.get(j) or {}).get("isMultipleChoice")), None)
                if parent:
                    _choice_parents[node["name"]] = parent
    return [dict(n, option_of=_choice_parents[n["name"]]) if not n.get("virtual") and n.get("name") in _choice_parents
            else n for n in nodes]


@app.get("/api/results/{name}")
def get_result(name: str) -> dict:
    path = RESULTS_DIR / name
    if path.parent != RESULTS_DIR or path.suffix != ".json" or not path.exists():
        raise HTTPException(404, "no such result")
    result = json.loads(path.read_text(encoding="utf-8"))
    result["saved_as"] = name  # (SEARCHD1: the page's Continue / Optimize-one-part buttons name the result by it)
    # (UI12; SEARCHB30 via the manager 12 Dec 10:26 / 12:02, additive) what the tool runs NOW, in the same shape as the
    # result's own result["made_with"] (searchb-r10-t179 12af4d1a9: inner.made_with), so the page can say a reloaded
    # result was made by an older version and name what differs; None when this build has no made_with yet
    result["made_now"] = made_now()
    # (UI10; UIBREAK3 F42) a choose-one option taken names its parent, so the header can say which was chosen
    if result.get("ascendancy_nodes"):
        result["ascendancy_nodes"] = with_choice_parents(result["ascendancy_nodes"])
    if result.get("gear") and result.get("code"):
        # (THE USER 14 Dec: "there are no details for each item on the gear result page") a saved result made before
        # run.fill_item_lines: its quick rares / kept items get their lines from the result's own code
        from builder.search.run import fill_item_lines

        fill_item_lines(result["gear"], result.get("pob_code") or result["code"])  # (PBEXPORT10)
    if result.get("gear"):
        # The shopping list at today's prices (the one saved with the run had the prices of its day)
        request = BuildRequest.model_validate(result["request"])
        try:
            table = prices.table(request.league, refresh=False)
        except Exception:
            table = None
        payload = make_payload(request, table)
        result["shopping"] = shopping_list(result, data, {
            "augments": payload["augment_prices"], "gems": payload["gem_prices"], "league": payload["league"],
            "rare_model": payload["rare_model"], "materials": payload["craft_prices"],
            "exchange_from": table.exchange_from() if table is not None else None,
            "exchange_quiet": table.exchange_quiet() if table is not None else None,
            "unique_versions": unique_versions.load(payload["league"])}, trade.stats(offline=True))
        from builder.report import budget_verdict
        budget_verdict.settle(result)  # (ITEMS22, AUDIT99 A67-360: the reloaded result's Budget verdict, today's labels)
        result["checklist"] = checklist(result)
    # (ROLES11, the manager's 10:03 DECISION) the page shows no team tags; the saved file keeps them (report.display)
    return for_display(result)


@app.get("/api/prices")
def price_status(league: str | None = None) -> dict:
    # (PRICE1) the page asks this when it opens and when the league changes: what has grown old is then asked for in the
    # background, and `refreshing` tells the page to look again
    refreshing = not prices.freshen(league)
    table = prices.table(league, refresh=False)
    return {"league": table.league, "fetched_at": table.fetched_at, "exchange": len(table.exchange), "uniques": len(table.uniques),
            "origin": table.origin, "refreshing": refreshing}


@app.post("/api/prices/refresh")
def refresh_prices(league: str | None = None) -> dict:
    league = league or prices.default_league()
    statuses = prices.refresh(league)
    return {"league": league, "statuses": statuses, **price_status(league)}


# Rare price calibration (a user-started job; PLAN.md §7) ---------------------------------------

@app.post("/api/prices/calibrate")
def start_calibration(league: str | None = None) -> dict:
    try:
        return calibration.start(league or prices.default_league())
    except RuntimeError as error:
        raise HTTPException(409, str(error))


@app.post("/api/prices/calibration/cancel")
def cancel_calibration() -> dict:
    calibration.cancel = True
    return {"ok": True}


@app.get("/api/prices/calibration")
def calibration_status(league: str | None = None) -> dict:
    league = league or calibration.status.get("league") or prices.default_league()
    status = {k: v for k, v in calibration.status.items() if k != "samples"}
    return {"job": status, "model": RarePriceModel.load(league).describe(), "league": league}


# Unique version pricing (a user-started job; PLAN.md §7 "Unique versions") --------------------

@app.post("/api/prices/versions")
def start_version_pricing(league: str | None = None) -> dict:
    try:
        return version_pricing.start(league or prices.default_league())
    except RuntimeError as error:
        raise HTTPException(409, str(error))


@app.post("/api/prices/versions/cancel")
def cancel_version_pricing() -> dict:
    version_pricing.cancel = True
    return {"ok": True}


@app.get("/api/prices/versions")
def version_pricing_status(league: str | None = None) -> dict:
    league = league or version_pricing.status.get("league") or prices.default_league()
    return {"job": version_pricing.status, "league": league, "planned": version_pricing.planned(),
            "priced": unique_versions.summary(unique_versions.load(league))}


# The window of its own (builder/window), and the price check through it --------------------------

app.include_router(windowed.routes(checks, prices))


# Trade links (one search per click, a few at most; never automatic) ----------------------------

class TradeLinkBody(BaseModel):
    item: dict
    part: str = "item"  # "item", "base" (a jewel to craft from), or "rune:<name>" for something in its sockets
    league: str | None = None
    ready: bool = False  # (WIN1) only the address that opens the search: the site isn't asked


@app.post("/api/trade/link")
def make_trade_link(body: TradeLinkBody) -> dict:
    league = body.league or prices.default_league()
    if body.part not in ("item", "base") and not body.part.startswith("rune:"):
        raise HTTPException(422, "part must be 'item', 'base' or 'rune:<name>'")
    if body.ready:
        try:
            return {"league": league, **ready_link(trade, league, body.item, body.part)}
        except (KeyError, TypeError) as error:
            raise HTTPException(422, f"not a shopping-list item ({error})")
    try:
        rates = prices.table(league, refresh=False).currency
    except Exception:
        rates = None  # no price data: the link still works, without asking prices
    try:
        link = trade_link(trade, league, body.item, body.part, rates=rates)
        version = link.get("version")
        if version and (rates is not None or not version["listed"]):
            # This exact version's price, for the shopping list from now on (without rates there's
            # nothing to price listings with)
            link["version"] = unique_versions.record(league, body.item["name"], body.item["variants"], version)
        return {"league": league, **link}
    except RateLimited as error:
        raise HTTPException(429, f"The trade site asks us to wait: try again in {error.wait:.0f}s "
                                 "(its rate limit; your open trade-site tabs count too)")
    except TradeError as error:
        raise HTTPException(502, str(error))
    except (KeyError, TypeError) as error:
        raise HTTPException(422, f"not a shopping-list item ({error})")
