#!/usr/bin/env python3
"""
Refresh auction-house prices into assets/data.js

Primary prices come straight from AHledger's public crafting API (the upstream
source ForeverEcon displays), which returns every recipe, result price, bulk
reagent buy price, listing depth and estimated sales/day in one request. AltBank's
public market snapshot fills listing depth and 7-day trend, and a throttled
ForeverEcon item-page pass (at most hourly) keeps sold/day on raw materials/fish
and the handful of items AHledger's recipe data does not cover.

Market
------
The AHledger market id is `forever.pvp.alliance.us` ("PvP Alliance US"); every
response is checked against that id and label. The ForeverEcon slow pass sends
`fe_market=us-pvp-alliance` and verifies "Prices for PvP Alliance US" on every
page, so the board can never silently mix markets.

Design notes
------------
* Coverage: the nine tabs (fishing + alchemy, cooking, engineering,
  leatherworking, blacksmithing, enchanting, first aid and tailoring).
* Fast path: one AHledger API call (~2 MB, cached five minutes upstream), one
  AltBank snapshot call, then a build. Normally finishes in a couple of seconds.
* Slow path: only items that are not recipe results (~291 item pages) are read
  from ForeverEcon, at most once an hour, paced on one keep-alive connection.
* Every HTTP request has a hard wall-clock deadline, so a trickling page cannot
  wedge the refresh for an hour the way the old 1,239-page scan could.
* A missing item or failed slow page never blanks the board: previous values are
  carried forward from data/latest.json.
* Every new AHledger scan time appends one line to data/history.jsonl.

Usage
-----
    python3 scripts/refresh.py              # fast refresh (slow pass when due)
    python3 scripts/refresh.py --dry-run    # fetch + print, write nothing
    python3 scripts/refresh.py --slow       # force the ForeverEcon slow pass
    python3 scripts/refresh.py --skip-slow  # skip the ForeverEcon slow pass
"""

from __future__ import annotations

import argparse
import gzip
import html as html_mod
import http.client
import json
import re
import signal
import sys
import time
import urllib.request
import zlib
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from alchemy_catalog import ALCHEMY_ITEMS, ALCHEMY_RECIPES  # noqa: E402
from cooking_catalog import COOKING_CATS, COOKING_ITEMS, COOKING_RECIPES  # noqa: E402
from engineering_catalog import (  # noqa: E402
    ENGINEERING_CATS, ENGINEERING_ITEMS, ENGINEERING_RECIPES,
)
from leatherworking_catalog import (  # noqa: E402
    LEATHERWORKING_CATS, LEATHERWORKING_ITEMS, LEATHERWORKING_RECIPES,
)
from blacksmithing_catalog import (  # noqa: E402
    BLACKSMITHING_CATS, BLACKSMITHING_ITEMS, BLACKSMITHING_RECIPES,
)
from enchanting_catalog import (  # noqa: E402
    ENCHANTING_CATS, ENCHANTING_ITEMS, ENCHANTING_RECIPES,
)
from first_aid_catalog import (  # noqa: E402
    FIRST_AID_CATS, FIRST_AID_ITEMS, FIRST_AID_RECIPES,
)
from tailoring_catalog import (  # noqa: E402
    TAILORING_CATS, TAILORING_ITEMS, TAILORING_RECIPES,
)

ROOT = SCRIPT_DIR.parent
DATA_DIR = ROOT / "data"
HISTORY = DATA_DIR / "history.jsonl"
CACHE = DATA_DIR / "latest.json"
OUT_JS = ROOT / "assets" / "data.js"
CONFIG = ROOT / "assets" / "config.js"

BASE = "https://foreverecon.com"
HOST = "foreverecon.com"
MARKET_ID = "us-pvp-alliance"
MARKET = "PvP Alliance US"          # how ForeverEcon labels this market
COOKIE = f"fe_market={MARKET_ID}"
UA = (
    "GuildProfitBoard/2.2 (personal guild dashboard; "
    "reads public AHledger/AltBank endpoints and <=291 ForeverEcon pages hourly; "
    "contact: set-your-email-here)"
)
# Deliberately one request at a time on one keep-alive connection; measure the
# gap from request start to request start. The slow pass (~291 pages) takes
# roughly 2-3 minutes and runs at most once an hour.
MIN_INTERVAL = 0.55
TIMEOUT = 25
REQUEST_HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Cookie": COOKIE,
    "Connection": "keep-alive",
}

ALCHEMY_CATS = {
    "flask": "Flasks",
    "elixir": "Potions & elixirs",
    "transmute": "Transmutes",
    "goods": "Trade goods",
}
COOLDOWN_SOURCE = "ForeverEcon /cooldowns, client build 1.60.1.70938"

# --------------------------------------------------------------------------
# Catalog.  slug = the /item/<slug> path on foreverecon.com.
# kind: fish | clam | pearl | meat | cooked | reagent
# zones/skill are the site's Classic-era data (not re-verified in Forever).
# --------------------------------------------------------------------------
CATALOG = [
    # ---- fish -------------------------------------------------------------
    dict(key="darkclaw-lobster", slug="i-darkclaw-lobster", name="Darkclaw Lobster",
         kind="fish", skill=205, water="Open water",
         zones=["Tanaris", "Feralas", "Azshara", "Dustwallow Marsh", "Swamp of Sorrows"]),
    dict(key="whitescale-salmon", slug="i-raw-whitescale-salmon", name="Raw Whitescale Salmon",
         kind="fish", skill=330, water="Open water",
         zones=["Azshara", "Winterspring"]),
    dict(key="sunscale-salmon", slug="i-raw-sunscale-salmon", name="Raw Sunscale Salmon",
         kind="fish", skill=330, water="Pools & open water", note="Daytime only",
         zones=["Azshara", "Feralas", "Winterspring"]),
    dict(key="nightfin-snapper", slug="raw-nightfin-snapper", name="Raw Nightfin Snapper",
         kind="fish", skill=330, water="Pools & open water", note="Night only",
         zones=["Feralas", "Moonglade", "Western Plaguelands", "Azshara"]),
    dict(key="winter-squid", slug="winter-squid", name="Winter Squid",
         kind="fish", skill=330, water="Open water", note="Winterspring only",
         zones=["Winterspring"]),
    dict(key="stonescale-eel", slug="i-stonescale-eel", name="Stonescale Eel",
         kind="fish", skill=230, water="Pools & open water",
         zones=["Azshara", "Feralas", "Tanaris", "Blasted Lands"]),
    dict(key="glossy-mightfish", slug="i-raw-glossy-mightfish", name="Raw Glossy Mightfish",
         kind="fish", skill=230, water="Open water",
         zones=["Azshara", "Feralas", "Tanaris"]),
    dict(key="spotted-yellowtail", slug="i-raw-spotted-yellowtail", name="Raw Spotted Yellowtail",
         kind="fish", skill=205, water="Open water",
         zones=["Stranglethorn Vale", "Tanaris", "Feralas", "Azshara"]),
    dict(key="mithril-head-trout", slug="i-mithril-head-trout", name="Raw Mithril Head Trout",
         kind="fish", skill=205, water="Open water",
         zones=["Stranglethorn Vale", "Badlands", "Swamp of Sorrows", "Desolace", "Dustwallow Marsh"]),
    dict(key="deviate-fish", slug="i-deviate-fish", name="Deviate Fish",
         kind="fish", skill=55, water="Pools & open water",
         zones=["The Barrens"]),
    dict(key="greater-sagefish", slug="i-raw-greater-sagefish", name="Raw Greater Sagefish",
         kind="fish", skill=230, water="Pools only",
         zones=["The Hinterlands", "Felwood", "Un'Goro Crater", "Azshara"]),
    dict(key="spinefin-halibut", slug="i-raw-spinefin-halibut", name="Raw Spinefin Halibut",
         kind="fish", skill=330, water="Open water",
         zones=["Eastern Plaguelands", "Western Plaguelands"]),
    dict(key="firefin-snapper", slug="i-firefin-snapper", name="Firefin Snapper",
         kind="fish", skill=130, water="Pools & open water",
         zones=["Stranglethorn Vale", "Desolace", "Arathi Highlands", "Hillsbrad Foothills", "Tanaris"]),
    dict(key="oily-blackmouth", slug="i-oily-blackmouth", name="Oily Blackmouth",
         kind="fish", skill=55, water="Pools & open water",
         zones=["Westfall", "Darkshore", "Wetlands", "Stranglethorn Vale", "Desolace"]),
    dict(key="redgill", slug="i-raw-redgill", name="Raw Redgill",
         kind="fish", skill=230, water="Open water",
         zones=["Tanaris", "Feralas", "Azshara"]),
    dict(key="sagefish", slug="i-raw-sagefish", name="Raw Sagefish",
         kind="fish", skill=130, water="Pools only",
         zones=["Thousand Needles", "Dustwallow Marsh", "Wetlands", "Ashenvale", "Hillsbrad Foothills"]),
    dict(key="plated-armorfish", slug="i-raw-plated-armorfish", name="Raw Plated Armorfish",
         kind="fish", skill=230, water="Open water",
         zones=["Azshara", "Feralas", "Tanaris", "Blasted Lands"]),
    dict(key="summer-bass", slug="i-raw-summer-bass", name="Raw Summer Bass",
         kind="fish", skill=130, water="Open water", note="Seasonal (Classic: summer)",
         zones=["Hillsbrad Foothills", "Arathi Highlands", "The Hinterlands"]),

    # ---- clams + pearls ---------------------------------------------------
    dict(key="golden-pearl", slug="golden-pearl", name="Golden Pearl",
         kind="pearl", skill=230, water="From clams",
         zones=["Tanaris", "Azshara", "Feralas", "Winterspring"]),
    dict(key="black-pearl", slug="i-black-pearl", name="Black Pearl",
         kind="pearl", skill=230, water="From clams",
         zones=["Tanaris", "Azshara", "Feralas", "Winterspring"]),
    dict(key="iridescent-pearl", slug="i-iridescent-pearl", name="Iridescent Pearl",
         kind="pearl", skill=130, water="From clams",
         zones=["Stranglethorn Vale", "Hillsbrad Foothills", "Desolace", "Dustwallow Marsh"]),
    dict(key="small-lustrous-pearl", slug="i-small-lustrous-pearl", name="Small Lustrous Pearl",
         kind="pearl", skill=55, water="From clams",
         zones=["Westfall", "Loch Modan", "Darkshore", "Wetlands"]),
    dict(key="zesty-clam-meat", slug="i-zesty-clam-meat", name="Zesty Clam Meat",
         kind="meat", skill=230, water="From clams", zones=["Tanaris"]),
    dict(key="tangy-clam-meat", slug="i-tangy-clam-meat", name="Tangy Clam Meat",
         kind="meat", skill=130, water="From clams", zones=["Stranglethorn Vale"]),
    dict(key="clam-meat", slug="i-clam-meat", name="Clam Meat",
         kind="meat", skill=55, water="From clams", zones=["Westfall"]),
    dict(key="giant-clam-meat", slug="i-giant-clam-meat", name="Giant Clam Meat",
         kind="meat", skill=None, water="From clams", zones=[]),

    # ---- cooked -----------------------------------------------------------
    dict(key="lobster-stew", slug="i-lobster-stew", name="Lobster Stew", kind="cooked"),
    dict(key="baked-salmon", slug="i-baked-salmon", name="Baked Salmon", kind="cooked"),
    dict(key="cooked-yellowtail", slug="i-spotted-yellowtail", name="Spotted Yellowtail", kind="cooked"),
    dict(key="poached-sunscale", slug="i-poached-sunscale-salmon", name="Poached Sunscale Salmon", kind="cooked"),
    dict(key="cooked-mightfish", slug="i-cooked-glossy-mightfish", name="Cooked Glossy Mightfish", kind="cooked"),
    dict(key="cooked-halibut", slug="i-spinefin-halibut", name="Spinefin Halibut", kind="cooked"),
    dict(key="grilled-squid", slug="grilled-squid", name="Grilled Squid", kind="cooked"),
    dict(key="nightfin-soup", slug="nightfin-soup", name="Nightfin Soup", kind="cooked"),
    dict(key="sagefish-delight", slug="i-sagefish-delight", name="Sagefish Delight", kind="cooked"),

    # ---- reagents ---------------------------------------------------------
    dict(key="soothing-spices", slug="soothing-spices", name="Soothing Spices", kind="reagent"),
    dict(key="spring-water", slug="refreshing-spring-water", name="Refreshing Spring Water", kind="reagent"),
    dict(key="stonescale-oil", slug="stonescale-oil", name="Stonescale Oil", kind="reagent"),
]

# recipe: output key -> list of (input key, qty, is_fish)
RECIPES = {
    "lobster-stew":        dict(inputs=[("darkclaw-lobster", 1, True), ("spring-water", 1, False)]),
    "baked-salmon":        dict(inputs=[("whitescale-salmon", 1, True), ("soothing-spices", 1, False)]),
    "cooked-yellowtail":   dict(inputs=[("spotted-yellowtail", 1, True)]),
    "poached-sunscale":    dict(inputs=[("sunscale-salmon", 1, True)]),
    "cooked-mightfish":    dict(inputs=[("glossy-mightfish", 1, True), ("soothing-spices", 1, False)]),
    "cooked-halibut":      dict(inputs=[("spinefin-halibut", 1, True)]),
    "grilled-squid":       dict(inputs=[("winter-squid", 1, True), ("soothing-spices", 1, False)]),
    "nightfin-soup":       dict(inputs=[("nightfin-snapper", 1, True), ("spring-water", 1, False)]),
    "sagefish-delight":    dict(inputs=[("greater-sagefish", 1, True), ("soothing-spices", 1, False)]),
}

ZONES = [
    dict(name="Tanaris", skill=230, hub="Gadgetzan", access="Neutral hub", tier=1,
         catches=["darkclaw-lobster", "golden-pearl", "black-pearl", "zesty-clam-meat",
                  "stonescale-eel", "spotted-yellowtail", "glossy-mightfish", "mithril-head-trout"],
         note="The one zone where the whole loot table sells. Clams at skill 230, not 330."),
    dict(name="Feralas", skill=330, hub="Feathermoon Stronghold", access="Alliance town", tier=1,
         catches=["nightfin-snapper", "sunscale-salmon", "darkclaw-lobster", "golden-pearl",
                  "stonescale-eel", "glossy-mightfish", "redgill"],
         note="Nightfin at night, Sunscale by day. Best single-zone variety for cooking."),
    dict(name="Azshara", skill=330, hub="Talrendis Point", access="Alliance FP", tier=2,
         catches=["whitescale-salmon", "sunscale-salmon", "nightfin-snapper", "darkclaw-lobster",
                  "golden-pearl", "greater-sagefish", "stonescale-eel"],
         note="The Alliance route to Whitescale Salmon and Baked Salmon."),
    dict(name="Winterspring", skill=330, hub="Everlook", access="Neutral hub", tier=2,
         catches=["winter-squid", "whitescale-salmon", "sunscale-salmon", "golden-pearl"],
         note="Only source of Winter Squid. Stockpile before the Dec 9 raid unlock."),
    dict(name="Dustwallow Marsh", skill=205, hub="Theramore", access="Alliance town", tier=3,
         catches=["darkclaw-lobster", "mithril-head-trout", "greater-sagefish", "tangy-clam-meat"],
         note="Lowest-skill lobster on the Alliance side."),
    dict(name="Stranglethorn Vale", skill=205, hub="Booty Bay", access="Neutral hub", tier=3,
         catches=["mithril-head-trout", "spotted-yellowtail", "firefin-snapper",
                  "oily-blackmouth", "tangy-clam-meat"],
         note="Deep pool-fishing market, low unit value."),
    dict(name="Blasted Lands", skill=330, hub="Nethergarde Keep", access="Alliance town", tier=3,
         catches=["stonescale-eel", "plated-armorfish"],
         note="Stonescale Eel swarms; deepest market on the board."),
    dict(name="The Hinterlands", skill=230, hub="Aerie Peak", access="Alliance town", tier=4,
         catches=["greater-sagefish"],
         note="Sagefish pools, but cooking sagefish loses money. Sell raw."),
    dict(name="Felwood", skill=330, hub="Emerald Sanctuary", access="Alliance town", tier=4,
         catches=["greater-sagefish", "nightfin-snapper"],
         note="Sagefish pools plus night-only Nightfin."),
    dict(name="The Barrens", skill=55, hub="Ratchet", access="Neutral hub", tier=4,
         catches=["deviate-fish"],
         note="Horde territory, but Ratchet is neutral by boat from Booty Bay."),
    dict(name="Westfall", skill=55, hub="Sentinel Hill", access="Alliance town", tier=4,
         catches=["oily-blackmouth", "small-lustrous-pearl", "clam-meat"],
         note="Home-zone clam and pool farming; low value per catch."),
    dict(name="Wetlands", skill=130, hub="Menethil Harbor", access="Alliance town", tier=4,
         catches=["greater-sagefish", "oily-blackmouth", "small-lustrous-pearl"],
         note="Close to Ironforge if you want a short session."),
]


# --------------------------------------------------------------------------
# Sources
# --------------------------------------------------------------------------
# Primary prices come straight from AHledger's public crafting API (the same
# auction scans ForeverEcon shows, but in one request and with copper precision).
# AltBank's public market snapshot fills item-level listing counts/trends.
# A small ForeverEcon item-page pass (only items that are not recipe results)
# keeps the estimated sold/day figures and the handful of non-AHledger items
# fresh; it runs at most once an hour.
API_UA = (
    "GuildProfitBoard/2.2 (personal guild dashboard; "
    "reads public AHledger/AltBank endpoints)"
)
AHLEDGER_MARKET = "forever.pvp.alliance.us"
AHLEDGER_CRAFTING = (
    f"https://api.ahledger.com/v1/crafting/{AHLEDGER_MARKET}?all=1&limit=3000"
)
ALTBANK_CURRENT = f"https://altbank-ah.com/data/m/{MARKET_ID}/current.json"

SLOW_INTERVAL = 60 * 60          # seconds between ForeverEcon slow-field passes
REQUEST_DEADLINE = 25            # hard wall-clock limit for one JSON request
SLOW_DEADLINE = 8                # hard wall-clock limit for one ForeverEcon page

# ForeverEcon calls this fish "Winter Squid"; AHledger calls the same item
# "Raw Winter Squid". Everything else matches exactly (checked against all five
# catalogs).
NAME_ALIASES = {
    "winter squid": "raw winter squid",
}

# Reagent vendor buy prices in copper (client vendor data): recipe cost uses
# whichever is cheaper, the vendor counter or the AH bulk buy price. These are
# the consumable/reagent items sold by NPC vendors that appear in the catalogs.
VENDOR_BUY = {
    159: 5,          # Refreshing Spring Water
    3371: 4,         # Empty Vial
    2320: 10,        # Coarse Thread
    2324: 25,        # Bleach
    2604: 50,        # Red Dye
    3372: 40,        # Leaded Vial
    4289: 50,        # Salt
    4470: 38,        # Simple Wood
    6260: 50,        # Blue Dye
    2321: 100,       # Fine Thread
    2605: 100,       # Green Dye
    2880: 100,       # Weak Flux
    6217: 124,       # Copper Rod
    4399: 200,       # Wooden Stock
    17034: 200,      # Maple Seed
    4340: 350,       # Gray Dye
    17035: 400,      # Stranglethorn Seed
    3857: 500,       # Coal
    4291: 500,       # Silken Thread
    4341: 500,       # Yellow Dye
    8925: 500,       # Crystal Vial
    10648: 500,      # Blank Parchment
    2325: 1000,      # Black Dye
    6261: 1000,      # Orange Dye
    3466: 2000,      # Strong Flux
    4400: 2000,      # Heavy Stock
    8343: 2000,      # Heavy Silken Thread
    10647: 2000,     # Engineer's Ink
    4342: 2500,      # Purple Dye
    10290: 2500,     # Pink Dye
    11291: 4500,     # Star Wood
    14341: 5000,     # Rune Thread
    18256: 6000,     # Imbued Vial
    18567: 150000,   # Elemental Flux
}


class BlockedError(RuntimeError):
    """The source answered with a bot challenge / rate limit (403/429)."""


class DeadlineExceeded(RuntimeError):
    """A single HTTP request exceeded its wall-clock deadline."""


@contextmanager
def deadline(seconds: float):
    """Interrupt a trickling HTTP response even if bytes keep the socket alive."""
    if not hasattr(signal, "setitimer"):
        yield
        return

    def _hit(signum, frame):  # noqa: ANN001
        raise DeadlineExceeded(f"request exceeded {seconds:g}s")

    old_handler = signal.signal(signal.SIGALRM, _hit)
    old_timer = signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)
        if old_timer[0] > 0:
            signal.setitimer(signal.ITIMER_REAL, old_timer[0], old_timer[1])


def fetch_json(url: str, timeout: float = 20, deadline_s: float = REQUEST_DEADLINE):
    last: Exception | None = None
    for attempt in range(3):
        try:
            with deadline(deadline_s):
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": API_UA, "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    if resp.status != 200:
                        raise RuntimeError(f"HTTP {resp.status} for {url}")
                    return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:                       # noqa: BLE001
            last = exc
            if attempt < 2:
                time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"could not read {url}: {last}")


# --------------------------------------------------------------------------
# ForeverEcon slow-field client (public item pages)
# --------------------------------------------------------------------------
class Fetcher:
    """Sequential keep-alive client: one connection, paced request starts."""

    def __init__(self) -> None:
        self.conn: http.client.HTTPSConnection | None = None
        self.next_start = 0.0
        self.uses = 0

    def close(self) -> None:
        if self.conn is not None:
            try:
                self.conn.close()
            except OSError:
                pass
            self.conn = None
        self.uses = 0

    def get(self, url: str) -> str:
        path = url[len(BASE):] if url.startswith(BASE) else url
        last: Exception | None = None
        for attempt in range(2):
            wait = self.next_start - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self.next_start = time.monotonic() + MIN_INTERVAL
            try:
                with deadline(SLOW_DEADLINE):
                    if self.conn is None:
                        self.conn = http.client.HTTPSConnection(HOST, timeout=TIMEOUT)
                    self.conn.request("GET", path, headers=REQUEST_HEADERS)
                    resp = self.conn.getresponse()
                    body = resp.read()
                    self.uses += 1
                    if self.uses >= 40:
                        self.close()
                    elif resp.will_close:
                        self.close()
                    if resp.status != 200:
                        if resp.status in (403, 429):
                            raise BlockedError(
                                f"HTTP {resp.status} bot challenge from ForeverEcon "
                                f"(Retry-After={resp.getheader('Retry-After')}, "
                                f"X-Vercel-Mitigated={resp.getheader('X-Vercel-Mitigated')})"
                            )
                        raise RuntimeError(f"HTTP {resp.status} for {path}")
                    enc = (resp.getheader("Content-Encoding") or "").lower()
                    if "gzip" in enc:
                        body = gzip.decompress(body)
                    elif "deflate" in enc:
                        body = zlib.decompress(body)
                    return body.decode("utf-8", "replace")
            except BlockedError:
                self.close()
                raise
            except Exception as exc:                      # noqa: BLE001
                last = exc
                self.close()
                if attempt < 1:
                    time.sleep(1.0)
        assert last is not None
        raise last


_fetcher = Fetcher()


def fetch(url: str) -> str:
    return _fetcher.get(url)


def to_lines(page: str) -> list[str]:
    page = re.sub(r"<script[\s\S]*?</script>", " ", page, flags=re.I)
    page = re.sub(r"<style[\s\S]*?</style>", " ", page, flags=re.I)
    page = re.sub(r"<[^>]+>", "\n", page)
    page = html_mod.unescape(page).replace("\u2212", "-").replace("\xa0", " ")
    return [ln.strip() for ln in page.split("\n") if ln.strip()]


CURRENCY = re.compile(
    r"^(?:(\d+(?:\.\d+)?)\s*g)?\s*(?:(\d+(?:\.\d+)?)\s*s)?\s*(?:(\d+(?:\.\d+)?)\s*c)?$",
    re.I,
)


def parse_money(text: str):
    """'1g44s73c' / '1.4g' / '9.0s' / '76c' -> float copper. None if not money."""
    t = text.strip().lower().replace(",", "")
    if not t or t in {"-", "--", "n/a", "none"}:
        return None
    m = CURRENCY.match(t)
    if not m or not any(m.groups()):
        return None
    g, s, c = (float(x) if x else 0.0 for x in m.groups())
    return int(round(g * 10000 + s * 100 + c))


def parse_count(text: str):
    """'4,717' / '11.0K' / '1.2M' -> int. None if not a count."""
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([KkMm]?)$", text.strip().replace(",", ""))
    if not m:
        return None
    mult = {"k": 1000, "m": 1_000_000}.get(m.group(2).lower(), 1)
    return int(round(float(m.group(1)) * mult))


def parse_name(page: str):
    """Item name from the page's <h1> (e.g. 'Darkclaw Lobster')."""
    m = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", page)
    if not m:
        return None
    name = html_mod.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))
    return re.sub(r"\s+", " ", name).strip() or None


def find_value(lines: list[str], label: str, kind: str = "text"):
    """Return the value rendered just after `label`."""
    for i, ln in enumerate(lines):
        if not ln.lower().startswith(label.lower()):
            continue
        for j in range(i + 1, min(i + 6, len(lines))):
            cand = lines[j]
            if kind == "money":
                best = None
                for width in range(1, 7):
                    chunk = "".join(lines[j:j + width])
                    got = parse_money(chunk)
                    if got is not None and (best is None or len(chunk) > best[0]):
                        best = (len(chunk), got)
                if best is not None:
                    return best[1]
            elif kind == "int":
                got = parse_count(cand)
                if got is not None:
                    return got
            elif kind == "pct":
                m = re.match(r"^([+-]?\d+(?:\.\d+)?)\s*%$", cand)
                if m:
                    return float(m.group(1))
            else:
                if cand and not cand.startswith(("Median", "Depth", "Listed", "Every", "Prices")):
                    return cand
    return None


def market_ok(lines: list[str]) -> bool:
    """True when the page says 'Prices for' followed by our market's label."""
    for i, ln in enumerate(lines):
        if ln == "Prices for" and i + 1 < len(lines) and lines[i + 1] == MARKET:
            return True
    return False


def scrape(slug: str) -> dict:
    page = fetch(f"{BASE}/item/{slug}")
    lines = to_lines(page)
    if not market_ok(lines):
        raise ValueError(f"market mismatch: page did not render {MARKET!r}")
    return {
        "name": parse_name(page),
        "price": find_value(lines, "Current price", "money"),
        "buyout": find_value(lines, "Lowest buyout", "money"),
        "listed": find_value(lines, "Listed", "int"),
        "sold": find_value(lines, "Est. sold / day", "int"),
        "trend": find_value(lines, "vs 7D avg", "pct"),
        "vendor": find_value(lines, "Vendor sells for", "money"),
    }


# --------------------------------------------------------------------------
# Source indexes
# --------------------------------------------------------------------------
def name_key(name) -> str:
    k = re.sub(r"\s+", " ", str(name or "")).strip().lower()
    return NAME_ALIASES.get(k, k)


def parse_iso(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def index_ahledger(payload: dict):
    if payload.get("market") != AHLEDGER_MARKET or payload.get("marketLabel") != MARKET:
        raise RuntimeError(
            f"AHledger returned market {payload.get('market')!r} / "
            f"{payload.get('marketLabel')!r}, expected {AHLEDGER_MARKET!r} / {MARKET!r}"
        )
    recipes = payload.get("recipes")
    if not isinstance(recipes, list) or len(recipes) < 1500:
        raise RuntimeError("AHledger crafting response is missing recipes")
    results: dict[str, dict] = {}
    results_by_id: dict[int, dict] = {}
    reagents: dict[str, dict] = {}
    reagents_by_id: dict[int, dict] = {}
    known_results: set[str] = set()
    known_reagents: set[str] = set()
    known_result_ids: set[int] = set()
    known_reagent_ids: set[int] = set()
    for entry in recipes:
        if not isinstance(entry, dict):
            continue
        res = entry.get("result") or {}
        rk = name_key(res.get("name"))
        rid = res.get("id")
        if rk:
            known_results.add(rk)
        if isinstance(rid, (int, float)):
            known_result_ids.add(int(rid))
        rp = entry.get("resultPrice")
        if rk and isinstance(rp, (int, float)) and rp > 0:
            listed = entry.get("resultListed")
            sold = entry.get("resultSalesPerDay")
            cand = {
                "price": int(round(rp)),
                "listed": int(listed) if isinstance(listed, (int, float)) and listed >= 0 else None,
                "sold": int(round(sold)) if isinstance(sold, (int, float)) and sold >= 0 else None,
                "id": int(rid) if isinstance(rid, (int, float)) else None,
            }
            prev = results.get(rk)
            if prev is None or (prev.get("sold") is None and cand.get("sold") is not None):
                results[rk] = cand
            prev_id = results_by_id.get(int(rid)) if isinstance(rid, (int, float)) else None
            if isinstance(rid, (int, float)) and (
                    prev_id is None or (prev_id.get("sold") is None and cand.get("sold") is not None)):
                results_by_id[int(rid)] = cand
        for g in entry.get("reagents") or []:
            gk = name_key(g.get("name"))
            gid = g.get("id")
            if gk:
                known_reagents.add(gk)
            if isinstance(gid, (int, float)):
                known_reagent_ids.add(int(gid))
            gp = g.get("price")
            if gk and isinstance(gp, (int, float)) and gp > 0:
                cand = {"price": int(round(gp)),
                        "id": int(gid) if isinstance(gid, (int, float)) else None}
                prev = reagents.get(gk)
                if prev is None or (prev.get("id") is None and cand.get("id") is not None):
                    reagents[gk] = cand
                if isinstance(gid, (int, float)) and int(gid) not in reagents_by_id:
                    reagents_by_id[int(gid)] = cand
    return (results, results_by_id, reagents, reagents_by_id,
            known_results, known_reagents, known_result_ids, known_reagent_ids)


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------
def load_cache() -> dict:
    if CACHE.exists():
        try:
            return json.loads(CACHE.read_text())
        except json.JSONDecodeError:
            pass
    return {"items": {}, "runs": []}


def alchemy_recipe_rows() -> list[dict]:
    """Recipe catalog as shipped in data.js (URLs + makes + mats)."""
    return [{
        "key": r["key"],
        "name": r["name"],
        "cat": r["cat"],
        "classic": bool(r["classic"]),
        "skill": r["skill"],
        "cooldown": r["cooldown"],
        "output": r["output"],
        "makes": int(r.get("makes", 1)),
        "mats": [[k, q] for k, q in r["mats"]],
        "recipeUrl": f"{BASE}/recipe/{r['recipe']}",
    } for r in ALCHEMY_RECIPES]


def cooking_recipe_rows() -> list[dict]:
    """Cooking catalog as shipped in data.js (URLs + makes + mats + effects)."""
    return [{
        "key": r["key"],
        "name": r["name"],
        "cat": r["cat"],
        "classic": bool(r["classic"]),
        "skill": r["skill"],
        "cooldown": r["cooldown"],
        "output": r["output"],
        "makes": int(r.get("makes", 1)),
        "mats": [[k, q] for k, q in r["mats"]],
        "recipeUrl": f"{BASE}/recipe/{r['recipe']}",
        "effect": r.get("effect", ""),
        "effectFull": r.get("effect_full", ""),
    } for r in COOKING_RECIPES]


def engineering_recipe_rows() -> list[dict]:
    """Engineering catalog as shipped in data.js (URLs + makes + mats + effects)."""
    return [{
        "key": r["key"],
        "name": r["name"],
        "cat": r["cat"],
        "classic": bool(r["classic"]),
        "skill": r["skill"],
        "cooldown": r["cooldown"],
        "output": r["output"],
        "makes": int(r.get("makes", 1)),
        "mats": [[k, q] for k, q in r["mats"]],
        "recipeUrl": f"{BASE}/recipe/{r['recipe']}",
        "effect": r.get("effect", ""),
        "effectFull": r.get("effect_full", ""),
    } for r in ENGINEERING_RECIPES]


def leatherworking_recipe_rows() -> list[dict]:
    """Leatherworking catalog as shipped in data.js (URLs + mats + effects)."""
    return catalog_recipe_rows(LEATHERWORKING_RECIPES)


def catalog_recipe_rows(recipes: list[dict]) -> list[dict]:
    """Recipe rows for the newer profession catalogs (custom URLs supported)."""
    return [{
        "key": r["key"],
        "name": r["name"],
        "cat": r["cat"],
        "classic": bool(r["classic"]),
        "skill": r["skill"],
        "cooldown": r["cooldown"],
        "output": r["output"],
        "makes": int(r.get("makes", 1)),
        "mats": [[k, q] for k, q in r["mats"]],
        "recipeUrl": r.get("recipe_url") or f"{BASE}/recipe/{r['recipe']}",
        "effect": r.get("effect", ""),
        "effectFull": r.get("effect_full", ""),
    } for r in recipes]


def payload_core(payload: dict) -> str:
    """Stable data fingerprint; ignores timestamps that do not change prices."""
    core = {
        k: v for k, v in payload.items()
        if k not in {"refreshed", "slow_refreshed", "failures"}
    }
    return json.dumps(core, sort_keys=True, separators=(",", ":"))


def append_history(payload: dict, snapshots: dict) -> bool:
    """Append one history line per new snapshot; returns True if appended."""
    ts = payload.get("refreshed") or payload["generated"]
    last_ts = None
    try:
        if HISTORY.exists():
            with HISTORY.open("rb") as fh:
                fh.seek(0, 2)
                size = fh.tell()
                fh.seek(max(0, size - 131072))
                tail = fh.read().decode("utf-8", "replace").splitlines()
            for line in reversed(tail):
                try:
                    last_ts = json.loads(line).get("ts")
                    break
                except json.JSONDecodeError:
                    continue
    except OSError:
        pass
    if last_ts == ts:
        return False
    line = {"ts": ts}
    line.update(snapshots)
    with HISTORY.open("a") as fh:
        fh.write(json.dumps(line) + "\n")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--min-age", type=int, default=0, metavar="MINUTES",
                    help="skip the refresh if the cached snapshot was fetched less than this long ago")
    ap.add_argument("--slow", action="store_true",
                    help="force the hourly ForeverEcon slow-field pass")
    ap.add_argument("--skip-slow", action="store_true",
                    help="skip the ForeverEcon slow-field pass this run")
    args = ap.parse_args()

    cache = load_cache()

    def cache_age_minutes() -> float | None:
        for key in ("refreshed", "generated"):
            dt = parse_iso(cache.get(key))
            if dt is not None:
                return (datetime.now(timezone.utc) - dt).total_seconds() / 60
        return None

    if args.min_age > 0 and not args.dry_run:
        age = cache_age_minutes()
        if age is not None and age < args.min_age:
            print(f"snapshot is {age:.1f} min old (min {args.min_age}) — nothing to do")
            return 0

    # Fetch the fast, direct sources first. If either fails, keep the last good
    # snapshot untouched rather than writing half a market.
    try:
        ah_payload = fetch_json(AHLEDGER_CRAFTING, timeout=35, deadline_s=45)
        (results, results_by_id, reagents, reagents_by_id,
         known_results, known_reagents, known_result_ids, known_reagent_ids) = index_ahledger(ah_payload)
        alt_payload = fetch_json(ALTBANK_CURRENT, timeout=25, deadline_s=35)
        alt_items = alt_payload.get("i") if alt_payload.get("m") == MARKET_ID else None
        if not isinstance(alt_items, dict):
            raise RuntimeError(f"AltBank did not return the {MARKET_ID} market")
    except Exception as exc:                           # noqa: BLE001
        print(f"error: fast source refresh failed ({exc}) — keeping the last good snapshot.",
              file=sys.stderr)
        return 2

    prev_specs = {
        "fishing": cache.get("items", {}),
        "alchemy": (cache.get("alchemy") or {}).get("items", {}),
        "cooking": (cache.get("cooking") or {}).get("items", {}),
        "engineering": (cache.get("engineering") or {}).get("items", {}),
        "leatherworking": (cache.get("leatherworking") or {}).get("items", {}),
        "blacksmithing": (cache.get("blacksmithing") or {}).get("items", {}),
        "enchanting": (cache.get("enchanting") or {}).get("items", {}),
        "first_aid": (cache.get("first_aid") or {}).get("items", {}),
        "tailoring": (cache.get("tailoring") or {}).get("items", {}),
    }
    specs = [
        {"name": "fishing", "key": "fishing", "items": CATALOG, "fish": True,
         "prev": prev_specs["fishing"], "out": {}},
        {"name": "alchemy", "key": "alchemy", "items": ALCHEMY_ITEMS, "fish": False,
         "prev": prev_specs["alchemy"], "out": {}},
        {"name": "cooking", "key": "cooking", "items": COOKING_ITEMS, "fish": False,
         "prev": prev_specs["cooking"], "out": {}},
        {"name": "engineering", "key": "engineering", "items": ENGINEERING_ITEMS, "fish": False,
         "prev": prev_specs["engineering"], "out": {}},
        {"name": "leatherworking", "key": "leatherworking", "items": LEATHERWORKING_ITEMS, "fish": False,
         "prev": prev_specs["leatherworking"], "out": {}},
        {"name": "blacksmithing", "key": "blacksmithing", "items": BLACKSMITHING_ITEMS, "fish": False,
         "prev": prev_specs["blacksmithing"], "out": {}, "min_priced_frac": 0.25},
        {"name": "enchanting", "key": "enchanting", "items": ENCHANTING_ITEMS, "fish": False,
         "prev": prev_specs["enchanting"], "out": {}, "min_priced_frac": 0.25},
        {"name": "first_aid", "key": "first_aid", "items": FIRST_AID_ITEMS, "fish": False,
         "prev": prev_specs["first_aid"], "out": {}, "min_priced_frac": 0.25},
        {"name": "tailoring", "key": "tailoring", "items": TAILORING_ITEMS, "fish": False,
         "prev": prev_specs["tailoring"], "out": {}, "min_priced_frac": 0.25},
    ]

    name_groups: dict[str, list] = {}
    slug_groups: dict[str, list] = {}
    for spec in specs:
        for item in spec["items"]:
            slug = item["slug"]
            if spec["fish"]:
                key = item["key"]
                row = {k: v for k, v in item.items() if k != "slug"}
                row["slug"] = slug
                row["url"] = f"{BASE}/item/{slug}"
            else:
                key = slug
                row = {"slug": slug, "name": item["name"],
                       "url": item.get("url") or f"{BASE}/item/{slug}"}
                if isinstance(item.get("id"), int):
                    row["id"] = item["id"]
            prev = spec["prev"].get(key) or {}
            for field in ("price", "buyout", "listed", "sold", "trend", "vendor", "buy",
                          "vendor_buy", "id"):
                if prev.get(field) is not None:
                    row[field] = prev[field]
            row["fetched"] = False
            spec["out"][key] = row
            nk = name_key(row.get("name") or item.get("name"))
            name_groups.setdefault(nk, []).append(row)
            slug_groups.setdefault(slug, []).append((row, spec))

    def resolve(nk: str, row: dict):
        """Match by AHledger item id when the catalog has one, else by name."""
        rid0 = row.get("id") if isinstance(row.get("id"), int) else None
        if rid0 is not None:
            if rid0 in results_by_id:
                res = results_by_id[rid0]
            elif rid0 in known_result_ids:
                res = None
            else:
                res = results.get(nk)
            if rid0 in reagents_by_id:
                reag = reagents_by_id[rid0]
            elif rid0 in known_reagent_ids:
                reag = None
            else:
                reag = reagents.get(nk)
        else:
            res = results.get(nk)
            reag = reagents.get(nk)
        return res, reag

    # ---- 1. AHledger: exact copper prices, bulk reagent buy prices, result
    #         listings and estimated sales/day for everything it knows.
    matched_seen: set[str] = set()
    for nk, rows in name_groups.items():
        for row in rows:
            res, reag = resolve(nk, row)
            if not res and not reag:
                continue
            matched_seen.add(nk)
            if reag:
                row["buy"] = reag["price"]
                if not res:
                    row["price"] = reag["price"]
                    row["buyout"] = reag["price"]
            if res:
                row["price"] = res["price"]
                row["buyout"] = res["price"]
                if res.get("listed") is not None:
                    row["listed"] = res["listed"]
                if res.get("sold") is not None:
                    row["sold"] = res["sold"]
                if not reag:
                    row["buy"] = res["price"]
            rid = (res or reag).get("id")
            if isinstance(rid, (int, float)):
                row["id"] = int(rid)
            row["fetched"] = True
    matched_names = len(matched_seen)

    # Vendor-bought reagents are often cheaper at the NPC counter than on the
    # AH; expose the static vendor price so the client can pick the minimum.
    for rows in name_groups.values():
        for row in rows:
            vid = row.get("id")
            if isinstance(vid, int) and vid in VENDOR_BUY:
                row["vendor_buy"] = VENDOR_BUY[vid]

    # ---- 2. AltBank: item-level listing depth, 7-day average trend, and a
    #         fallback price for anything AHledger has no recipe row for.
    for nk, rows in name_groups.items():
        for row in rows:
            rid = row.get("id")
            if not isinstance(rid, int):
                continue
            arr = alt_items.get(str(rid))
            if not isinstance(arr, list) or len(arr) < 11:
                continue
            p, q, a7 = arr[0], arr[1], arr[6]
            res, reag = resolve(nk, row)
            if res:
                price = res["price"]
            elif reag:
                price = reag["price"]
            elif isinstance(p, (int, float)) and p > 0:
                price = int(round(p))
                row["price"] = price
                row["buyout"] = price
                row["buy"] = row.get("buy") if isinstance(row.get("buy"), (int, float)) else price
                row["fetched"] = True
            else:
                price = row.get("buyout") if isinstance(row.get("buyout"), (int, float)) else None
            if not res and isinstance(q, (int, float)) and q >= 0:
                row["listed"] = int(q)
            if price and isinstance(a7, (int, float)) and a7 > 0:
                row["trend"] = round((price - a7) / a7 * 100, 1)

    # ---- 3. ForeverEcon slow pass: sold/day for raw materials/fish (and the
    #         handful of items AHledger's recipe data does not cover), at most
    #         once an hour. Cheap fast cycles never touch those pages.
    slow_targets: dict[str, dict] = {}
    for nk, rows in name_groups.items():
        if nk in known_results:
            continue
        full = nk not in known_reagents
        for row in rows:
            slug = row["slug"]
            if not str(row.get("url", "")).startswith(f"{BASE}/item/"):
                continue          # fallback AHledger-only item; no ForeverEcon page
            target = slow_targets.setdefault(slug, {"full": False, "name": row.get("name")})
            if full:
                target["full"] = True

    slow_due = bool(slow_targets) and not args.skip_slow
    if slow_due:
        prev_slow = parse_iso(cache.get("slow_refreshed"))
        if not args.slow and prev_slow is not None:
            slow_due = (datetime.now(timezone.utc) - prev_slow).total_seconds() >= SLOW_INTERVAL

    slow_failures = 0
    slow_blocked = False
    slow_got: dict[str, dict] = {}
    if slow_due:
        total_slow = len(slow_targets)
        consecutive = 0
        print(f"slow pass: refreshing sold/day on {total_slow} ForeverEcon item pages")
        for idx, (slug, info) in enumerate(slow_targets.items(), 1):
            try:
                got = scrape(slug)
                slow_got[slug] = got
                consecutive = 0
                print(f"[slow {idx:3}/{total_slow}] {str(info['name']):<32} "
                      f"sold={got.get('sold')} listed={got.get('listed')}", flush=True)
            except BlockedError as exc:
                slow_blocked = True
                print(f"warning: ForeverEcon slow pass blocked ({exc}); keeping prior "
                      f"material sales estimates.", file=sys.stderr)
                break
            except Exception as exc:                   # noqa: BLE001
                slow_failures += 1
                consecutive += 1
                print(f"[slow {idx:3}/{total_slow}] {str(info['name']):<32} FAILED: {exc}",
                      file=sys.stderr)
                if consecutive >= 5:
                    print("warning: slow pass stopped after 5 consecutive failures; "
                          "keeping prior material sales estimates.", file=sys.stderr)
                    break

    for slug, got in slow_got.items():
        target = slow_targets[slug]
        for row, _spec in slug_groups.get(slug, []):
            row["fetched"] = True
            if target["full"]:
                for field in ("price", "buyout", "listed", "sold", "trend", "vendor"):
                    if got.get(field) is not None:
                        row[field] = got[field]
                if isinstance(row.get("buyout"), (int, float)) and not isinstance(got.get("price"), (int, float)):
                    row["price"] = row["buyout"]
                if isinstance(row.get("price"), (int, float)):
                    row["buy"] = row["price"]
            else:
                if got.get("sold") is not None:
                    row["sold"] = got["sold"]
                if got.get("listed") is not None and not isinstance(row.get("listed"), (int, float)):
                    row["listed"] = got["listed"]
                if got.get("vendor") is not None and not isinstance(row.get("vendor"), (int, float)):
                    row["vendor"] = got["vendor"]
                if got.get("trend") is not None and row.get("trend") is None:
                    row["trend"] = got["trend"]

    # ---- 4. Validate before touching the good snapshot.
    items = specs[0]["out"]
    alch_items = specs[1]["out"]
    cook_items = specs[2]["out"]
    eng_items = specs[3]["out"]
    lw_items = specs[4]["out"]
    bs_items = specs[5]["out"]
    en_items = specs[6]["out"]
    fa_items = specs[7]["out"]
    ta_items = specs[8]["out"]
    all_item_maps = (items, alch_items, cook_items, eng_items, lw_items,
                     bs_items, en_items, fa_items, ta_items)

    def priced_count(m: dict) -> int:
        return sum(1 for v in m.values() if isinstance(v.get("buyout"), (int, float)))

    counts = [priced_count(m) for m in all_item_maps]
    sizes = [len(m) for m in all_item_maps]
    if any(c < s * float(spec.get("min_priced_frac", 0.5))
           for c, s, spec in zip(counts, sizes, specs)):
        print(f"error: price coverage collapsed (buyouts {counts} of {sizes}) — refusing to "
              f"overwrite good data.", file=sys.stderr)
        return 2

    now = datetime.now(timezone.utc)
    scan_dt = parse_iso(ah_payload.get("pricesAsOf")) or now
    failures = slow_failures + (len(slow_targets) if slow_blocked else 0)
    slow_refreshed = now.isoformat(timespec="seconds") if slow_due else cache.get("slow_refreshed")

    payload = {
        "generated": scan_dt.isoformat(timespec="seconds"),
        "generated_display": scan_dt.strftime("%b %d, %Y %H:%M UTC"),
        "refreshed": now.isoformat(timespec="seconds"),
        "market": MARKET,
        "market_id": MARKET_ID,
        "source": "https://api.ahledger.com/v1/crafting/forever.pvp.alliance.us",
        "source_note": (
            "Prices from AHledger's public US PvP Alliance API (AHledger player scans); "
            "raw-material sales estimates via ForeverEcon (AHledger scans); listings/trends "
            "cross-filled from AltBank. Unofficial."
        ),
        "failures": failures,
        "slow_refreshed": slow_refreshed,
        "items": items,
        "recipes": RECIPES,
        "zones": ZONES,
        "alchemy": {
            "items": alch_items,
            "recipes": alchemy_recipe_rows(),
            "categories": ALCHEMY_CATS,
            "cooldown_source": COOLDOWN_SOURCE,
            "failures": sum(1 for v in alch_items.values() if not v.get("fetched")),
        },
        "cooking": {
            "items": cook_items,
            "recipes": cooking_recipe_rows(),
            "categories": COOKING_CATS,
            "cooldown_source": "Client item text via ForeverEcon (camping features share a 1-hour cooldown)",
            "failures": sum(1 for v in cook_items.values() if not v.get("fetched")),
        },
        "engineering": {
            "items": eng_items,
            "recipes": engineering_recipe_rows(),
            "categories": ENGINEERING_CATS,
            "cooldown_source": "Client item text via ForeverEcon (camping features share a 1-hour cooldown)",
            "failures": sum(1 for v in eng_items.values() if not v.get("fetched")),
        },
        "leatherworking": {
            "items": lw_items,
            "recipes": leatherworking_recipe_rows(),
            "categories": LEATHERWORKING_CATS,
            "cooldown_source": "Client item text via ForeverEcon (camping features share a 1-hour cooldown)",
            "failures": sum(1 for v in lw_items.values() if not v.get("fetched")),
        },
        "blacksmithing": {
            "items": bs_items,
            "recipes": catalog_recipe_rows(BLACKSMITHING_RECIPES),
            "categories": BLACKSMITHING_CATS,
            "cooldown_source": "Client item text via ForeverEcon (Sharpening Wheel, Anvil and Master Forge share a 1-hour camping cooldown)",
            "failures": sum(1 for v in bs_items.values() if not v.get("fetched")),
        },
        "enchanting": {
            "items": en_items,
            "recipes": catalog_recipe_rows(ENCHANTING_RECIPES),
            "categories": ENCHANTING_CATS,
            "cooldown_source": "Client item text via ForeverEcon (Enchanted Lute, Arcane Forge and Arcane Salvager share a 1-hour camping cooldown)",
            "failures": sum(1 for v in en_items.values() if not v.get("fetched")),
        },
        "first_aid": {
            "items": fa_items,
            "recipes": catalog_recipe_rows(FIRST_AID_RECIPES),
            "categories": FIRST_AID_CATS,
            "cooldown_source": "Client item text via ForeverEcon (First Aid Kit, Toxin Study and Plague Doctor's Laboratory share a 1-hour camping cooldown)",
            "failures": sum(1 for v in fa_items.values() if not v.get("fetched")),
        },
        "tailoring": {
            "items": ta_items,
            "recipes": catalog_recipe_rows(TAILORING_RECIPES),
            "categories": TAILORING_CATS,
            "cooldown_source": "Client item text via ForeverEcon (Faction Banner, Loom and Spinning Wheel share a 1-hour camping cooldown); Mooncloth has a 4-day cooldown",
            "failures": sum(1 for v in ta_items.values() if not v.get("fetched")),
        },
    }

    if args.dry_run:
        print(json.dumps({
            "scan": payload["generated"],
            "matched_names": matched_names,
            "slow_due": slow_due,
            "slow_failures": slow_failures,
            "item_counts": {s["key"]: len(s["out"]) for s in specs},
            "priced_counts": {s["key"]: priced_count(s["out"]) for s in specs},
            "sample_flask": alch_items.get("i-flask-of-distilled-wisdom"),
        }, indent=2))
        return 0

    unchanged = payload_core(payload) == payload_core(cache)
    if unchanged and not slow_due:
        print(f"snapshot unchanged (AHledger scan {payload['generated']}); nothing written")
        return 0

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(payload, indent=2) + "\n")

    OUT_JS.parent.mkdir(parents=True, exist_ok=True)
    OUT_JS.write_text(
        "/* Generated by scripts/refresh.py -- do not edit by hand. */\n"
        "window.FOREVER_DATA = "
        + json.dumps(payload, separators=(",", ":"))
        + ";\n"
    )

    snapshot_maps = {}
    for key, m in (
            ("buyout", items), ("alchemy", alch_items), ("cooking", cook_items),
            ("engineering", eng_items), ("leatherworking", lw_items),
            ("blacksmithing", bs_items), ("enchanting", en_items),
            ("first_aid", fa_items), ("tailoring", ta_items)):
        snapshot_maps[key] = {k: v.get("buyout") for k, v in m.items()
                              if isinstance(v.get("buyout"), (int, float))}
    appended = append_history(payload, snapshot_maps)

    labels = ("fishing", "alchemy", "cooking", "engineering", "leatherworking",
              "blacksmithing", "enchanting", "first aid", "tailoring")
    summary = " + ".join(f"{c}/{s} {label}" for c, s, label in zip(counts, sizes, labels))
    print(f"\nWrote {OUT_JS.relative_to(ROOT)}  "
          f"(AHledger scan {payload['generated']}; {matched_names} names matched; "
          f"{summary} items priced; "
          f"slow pass {'ran' if slow_due else 'skipped'}, {failures} page failures; "
          f"history {'appended' if appended else 'already current'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
