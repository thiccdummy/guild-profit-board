# Guild Profit Board

An eight-tab profit board — **Fishing**, **Alchemy**, **Cooking**, **Engineering**,
**Leatherworking**, **Blacksmithing**, **Enchanting** and **Tailoring** — for
**World of Warcraft Forever**, on the **US PvP Alliance** market.
Prices come straight from **AHledger's public API** (the same player auction scans behind
[ForeverEcon](https://foreverecon.com/)); AltBank cross-fills listing depth and 7-day trends,
and a throttled ForeverEcon pass keeps sold/day estimates fresh on raw materials and the
handful of items outside AHledger's recipe data. The browser also quietly overlays fresh
AHledger prices on page load and every five minutes, while the baked snapshot keeps the
offline copy useful. It was born as the guild's fishing board and grew into the full crafting
ledger: the Monarch's board now covers the fishing rod, the alchemy lab, the kitchen, the
workshop, the tannery, the forge, the enchanter's table and the tailor's shop.

Pearls are priced **per pearl**, not per cast — a pearl is a roll of the dice inside a clam, so it
sits high on the board without being a reliable per-catch number.

It answers eleven questions for a guildmate:

1. **What do I fish?** — ranked by gold per catch, then by how much the market actually absorbs.
2. **Where do I stand?** — the zone list carries the Alliance hub, the skill gate and the catches.
3. **Do I cook it or sell it raw?** — including the cases where cooking *loses* money.
4. **What do I brew?** — 54 flasks, potions, elixirs, transmutes and trade goods ranked by net
   profit per craft and profit margin, with the colour of every reagent laid bare.
5. **What do I cook?** — 127 Forever recipes ranked by net profit per craft and profit margin,
   with what each dish does, material costs, DATAMINED marks and the shared camp cooldown.
6. **What do I engineer?** — 246 tracked recipes, from copper ammo stacks to high-ticket sniper
   rifles, ranked by net profit per craft and profit margin, with what each device does and the
   1-hour camp cooldown on the workbench and bots.
7. **What do I stitch?** — 484 tracked Leatherworking recipes, filterable by armor slot or by
   kits, camp gear, leathers and trade goods; ranked by net profit per craft and profit margin,
   with the 1-hour camp cooldown on the tent, tanning rack and sewing machine.
8. **What do I forge?** — 504 Blacksmithing recipes, filterable by weapons, shields, armor slot,
   camp and trade goods; ranked by net profit per craft and profit margin, with the 1-hour camp
   cooldown on the sharpening wheel, anvil and master forge.
9. **What do I enchant?** — 82 Enchanting recipes across oils, wands and staves, runed rods,
   relics, enchanted goods and camp tools; ranked by net profit per craft and profit margin.
10. **What do I tailor?** — 470 Tailoring recipes for armor by slot, bags, cloth and trade goods,
    and camp banners/looms/spinning wheels; ranked by net profit per craft and profit margin.
11. **Craft or sell the mats?** — every crafting tab's verdicts and trap notes check whether
    crafting actually beats selling the materials, and warn when a recipe is rationed by a
    per-character cooldown.

No frameworks, no build step, no accounts, no paid services.

---

## Send it to a guildmate (the thing most people actually want)

```bash
python3 scripts/build_single.py
```

That produces **`dist/guild-profit-board.html`** — one self-contained file with the CSS, JS and
the current price snapshot baked in (all eight tabs).

- It opens by **double-clicking**, in Chrome, Firefox, Edge, Safari, on phone or desktop.
- No server, no `assets/` folder, no `localhost` link needed. When online it will try one
  silent AHledger refresh; offline it simply keeps the baked snapshot.
- Attach it in Discord/DM, or send `dist/guild-profit-board-site.zip` if a mail filter
  objects to `.html` attachments.

A `localhost:8000` link will never work for anyone but you — that address means "this
machine". For a clickable link you both can use, host it (Option A or B below); the single
file is also published at `/guild-profit-board.html` on the hosted site.

---

## Run it right now

```bash
cd guild-profit-board
python3 -m http.server 8000
# open http://localhost:8000  (Alchemy #alchemy, Cooking #cooking, Engineering #engineering, Leatherworking #leatherworking, Blacksmithing #blacksmithing, Enchanting #enchanting, Tailoring #tailoring)
```

Or just double-click `index.html` — it works from `file://` too, because the baked data is a
plain script (`assets/data.js`); any live refresh is optional and fails silently.

Refresh the numbers by hand at any time:

```bash
python3 scripts/refresh.py
```

---

## Host it for free (pick one)

### Option A — GitHub Pages (recommended: auto-refresh + free hosting)

1. Create a **public** repo and push this folder:
   ```bash
   cd guild-profit-board
   git init && git add . && git commit -m "guild profit board"
   git branch -M main
   git remote add origin git@github.com:YOU/guild-profit-board.git
   git push -u origin main
   ```
2. Repo **Settings → Pages → Build and deployment → Source: GitHub Actions**.
3. Repo **Settings → Actions → General → Workflow permissions: Read and write**.
4. Open the **Actions** tab → *Refresh prices* → **Run workflow** once.
5. Your board is at `https://YOU.github.io/guild-profit-board/`.

From then on, `.github/workflows/refresh.yml` refreshes every 15 minutes as a fallback and
redeploys; the local timer (if installed) refreshes every 10 minutes. Cost: **$0** — scheduled
Actions and Pages hosting are free for public repos.

### Option B — Cloudflare Pages / Netlify Drop (no git)

Drag the folder onto [pages.cloudflare.com](https://pages.cloudflare.com) or
[app.netlify.com/drop](https://app.netlify.com/drop). Free. There is no cron, so refresh
by running `python3 scripts/refresh.py` and re-uploading (or connect the repo and let the
host's own scheduled build run it).

### Option C — one file in the guild Discord

`python3 scripts/refresh.py`, then paste the output of:

```bash
python3 - <<'PY'
import json;d=json.load(open("data/latest.json"))
print(d["generated_display"], d["market"])
PY
```

…or just use the **Copy shopping list** button on the board itself (each tab copies its own
visible list).

---

## Customising

| File | What to change |
|---|---|
| `assets/config.js` | Guild name, title, tagline, market label, default auction cut, raid countdown |
| `scripts/refresh.py` → `CATALOG` | Which fishing items are tracked (add a `key`, `slug`, `name`, `kind`) |
| `scripts/refresh.py` → `RECIPES` | Fishing recipe inputs, and which ones are fish you catch yourself |
| `scripts/refresh.py` → `ZONES` | Fishing zone cards, Alliance hubs, catches |
| `scripts/alchemy_catalog.py` | Alchemy recipes, reagent quantities, yields (`makes`), categories, cooldowns |
| `scripts/cooking_catalog.py` | Cooking recipes, ingredient quantities, yields (`makes`), categories, effects |
| `scripts/engineering_catalog.py` | Engineering recipes, material quantities, yields (`makes`), categories, effects, camp cooldowns |
| `scripts/leatherworking_catalog.py` | Leatherworking recipes, material quantities, yields (`makes`), slot/type categories, effects, camp cooldowns |
| `scripts/blacksmithing_catalog.py` | Blacksmithing recipes, material quantities, yields, categories, effects, camp cooldowns |
| `scripts/enchanting_catalog.py` | Enchanting recipes, material quantities, yields, categories, effects, camp cooldowns |
| `scripts/tailoring_catalog.py` | Tailoring recipes, material quantities, yields, categories, effects, camp cooldowns |
| `assets/style.css` | Colours |

The bottom-right morale avatar uses `assets/morale-nightelf.png` (the static poster/reduced-motion
fallback), a keyed/cropped render of the in-game Night Elf female in the Black Mageweave Regalia from
the WarcraftMaps WoW Forever dressing room (Blizzard game-model art). While idle she plays
`assets/morale-nightelf-idle.webp`, a 20 fps (53-frame, 2.65 s) loop of the real in-game Stand
animation, and periodically cross-fades into WoW-style standing fidgets: Stand 2
(`morale-nightelf-stand2.webp`, 3.0 s), Stand 3 (`morale-nightelf-stand3.webp`, 1.85 s), and Stand 4
(`morale-nightelf-stand4.webp`, 2.55 s). Clicking her plays `assets/morale-nightelf-dance.webp`, a
20 fps (96-frame, 4.8 s) clip of the real in-game dance. All loops were captured from the WarcraftDB
Forever dressing room and the single-file build inlines every image as a data URI so it works
offline.

`scripts/refresh.py` covers every item in `CATALOG`, `ALCHEMY_ITEMS`, `COOKING_ITEMS`,
`ENGINEERING_ITEMS`, `LEATHERWORKING_ITEMS`, `BLACKSMITHING_ITEMS`, `ENCHANTING_ITEMS` and
`TAILORING_ITEMS`. New-profession catalogs include explicit AHledger item
IDs so duplicate item names resolve to the right price. Fast refreshes read AHledger's craftable-items
API plus AltBank's market snapshot; an hourly slow pass reads only the raw materials/fish (and
the few items AHledger does not carry) from ForeverEcon. Shared slugs are fetched once and
reused. Mats cost uses AHledger's bulk reagent buy price (`buy`), or the static NPC vendor buy
price (`vendor_buy`) when that is cheaper; market/output prices use the item market price
(`buyout`). The tabs, filters and copy buttons in `assets/app.js` read
whatever those catalogs produce. Click
any column header to sort by that column; click it again to flip the direction. Blank or
unpriced cells always stay at the bottom. Every tab has a **Min sold / day** filter (25 by
default, matching the old illiquid rule; set 0 for no floor) and a **Positive margin only**
checkbox (positive net only on Fishing); unpriced rows stay visible unless Positive margin
only is checked. `assets/data.js` and `data/latest.json` are generated — don't hand-edit them.

---

## Link previews (Discord / Slack)

`assets/og.png` is the 1200×630 card Discord shows when someone pastes the link. It is generated from `design/og-card.html` (kept out of the published site) and referenced by absolute URL in `index.html`.

To change the card: edit `design/og-card.html`, open it in a browser, and capture the `#card` element at 1200×630 (the `.cap` overlay link exists so the element can be picked in a browser's element screenshot / accessibility tree). Save it over `assets/og.png`, then bump `?v=9` to `?v=10` in both `og:image` and `twitter:image`. Crawlers cache images by URL, so the bump is what makes them refetch.

Discord also caches the whole embed per page URL. If the plain link is already sitting in a channel, paste it again with a query on the end (`…/guild-profit-board/?v=9`) to force a fresh preview.

---

## How "live" this actually is (honest version)

| | |
|---|---|
| **Market** | **PvP Alliance US** — AHledger market `forever.pvp.alliance.us` (`marketLabel: PvP Alliance US`) and AltBank `us-pvp-alliance`. Every AHledger/AltBank response is checked for that market; the ForeverEcon slow pass also sends `fe_market=us-pvp-alliance` and verifies `Prices for PvP Alliance US` on each page. |
| **Primary source** | Direct AHledger public API: `https://api.ahledger.com/v1/crafting/forever.pvp.alliance.us?all=1&limit=3000` — exact copper `resultPrice`, bulk reagent `price`, `resultListed`, `resultSalesPerDay`, plus the scan timestamp (`pricesAsOf`). |
| **Secondary sources** | AltBank `https://altbank-ah.com/data/m/us-pvp-alliance/current.json` for listing depth and 7-day trend; ForeverEcon public item pages (at most hourly, only non-recipe-result items that ForeverEcon carries) for sold/day on raw materials/fish and the few items AHledger does not carry. |
| **Refresh cadence** | Fast API path every 10 minutes by local timer, with a GitHub Actions fallback every 15 minutes; ForeverEcon slow pass at most once an hour. The browser also overlays fresh AHledger data on load and every 5 minutes. |
| **True real-time?** | Not tick-by-tick: AHledger updates on player scans (cached upstream for 5 minutes). The baked snapshot renders instantly; the silent browser fetch replaces prices/costs/listings as soon as AHledger has newer scan data, and silently falls back if the API is unreachable. |
| **GitHub gotcha** | Scheduled workflows pause after ~60 days with no commits. The timer commits a fresh snapshot when AHledger has new data, which keeps it awake. |
| **Politeness** | Fast runs make 2 JSON requests total (AHledger + AltBank). The hourly slow pass reads only ForeverEcon-tracked raw-material pages, one persistent HTTPS connection, ≥0.55 s between request starts, descriptive User-Agent, gzip, two attempts per page, and 8 s hard wall-clock limit per request. AHledger/AltBank calls have 3 attempts with 25–45 s hard limits. |
| **Failure behaviour** | AHledger/AltBank failure aborts before writing and keeps the last good snapshot. A failed slow page or missing price keeps the previous value; price coverage is checked against a per-tab floor (50% of existing tabs, 25% of the larger new tabs) before anything is overwritten. A stuck page hits the hard deadline instead of hanging the refresh for an hour. |
| **History** | Each new snapshot appends to `data/history.jsonl` (fishing + all eight crafting professions' buyouts), so you own a price time-series the source doesn't publish. |
| **Accuracy detail** | `buyout` / `price` is the market price (lowest listing with 10+ listings, median of units below that, per AHledger). `buy` is AHledger's bulk reagent buy price (average of the cheapest 20 units, or cheapest quarter under 80 listings). Mats cost uses `buy`; crafted output and selling mats use `buyout`. |

### It looks after itself

Nobody has to press a button. Two independent refresh paths check their own work:

| Layer | What it does | If it fails |
|---|---|---|
| **GitHub Actions** (`:07,:22,:37,:52` UTC, every 15 min) | Refreshes only if the snapshot was fetched over ~8 min ago; otherwise just re-deploys. Deploy has an automatic retry. | The local timer covers a dropped/delayed run; the retry covers a failed Pages deploy |
| **This machine** (`:00,:10,:20,:30,:40,:50` local, every 10 min) | `scripts/local_refresh.sh`: refresh (skip if fetched under ~6 min ago) → build → commit if changed → push → watch the Actions run → confirm the live page serves the new snapshot | Retries the refresh twice, then re-triggers the deploy with one empty commit (rate-limited to once per 45 min) |

The two are deliberately offset and guard on `refreshed` (fetch time), while the displayed stamp
uses AHledger's `pricesAsOf` (actual scan time). The fast path finishes in a couple of seconds;
the hourly slow pass covers ~350 ForeverEcon raw-material pages and takes a few minutes. The
machine's timer pushes over the existing SSH key
and reads the public Actions API, so **no GitHub token is involved or stored anywhere**. It also
refuses to run if the working tree is dirty or has unpushed commits — it will never overwrite
your edits.

It survives reboots, Game Mode ↔ Desktop switches, and logging out (`Persistent=true`, and
systemd's default `KillUserProcesses=no` keeps the user manager alive). It runs a missed cycle
after the machine wakes up.

Every run appends to `~/.local/state/hench4life/refresh.log`, so "is it working?" is one command:

    tail -20 ~/.local/state/hench4life/refresh.log

A healthy cycle ends with `live site is serving the new snapshot`. If the board ever does go
stale (over 2 hours without a refresh), the page shows its own yellow banner, and the log names the step that gave up.

To stop or inspect the local half (in a normal terminal):

    systemctl --user list-timers fishing-board-refresh.timer
    systemctl --user status fishing-board-refresh.service
    systemctl --user disable --now fishing-board-refresh.timer

Turning it off does not break the board — GitHub's schedule keeps refreshing on its own.

## What the numbers mean (and don't)

**Fishing**

- **Fate** picks the best exit for each catch — raw to AH, raw to a vendor, cooked to AH, cooked
  to vendor — and the chip says where the money comes from. (The column keeps its old name; the
  Monarch is fond of it.)
- **Net / unit** = that best exit − auction cut − spices/water you must buy. Your fishing time
  is not charged, because nobody can price it without drop rates.
- **Vendor** = what an NPC vendor pays for one. No cut and no waiting, so it is the floor under
  every price here — and for junk fish it can beat the auction house after the cut.
- **Zone loot and skill gates are original-game data**, carried over and not re-verified in
  Forever. Treat them as strong defaults, not gospel.

**Alchemy**

- **Mats cost** = each reagent's lowest buyout × the quantity one craft uses. Every reagent is
  assumed bought on the AH; there is no "I farmed it myself" mode because that would hide the
  opportunity cost.
- **Net profit / craft** = best crafted exit (output lowest buyout × yield × (1 − cut), or output
  vendor × yield) − mats cost. When a craft makes several units (Ghost Dye, Frost Oil, Shadow Oil
  ×2; Transmute: Elemental Fire ×3) the whole batch is counted.
- **Profit margin** = net profit / craft as a share of mats cost.
- **Craft vs mats** — behind the scenes the board compares crafting against simply selling the mat
  bundle (AH after cut, or vendor). If selling the mats pays more, net profit is negative and the
  verdict reads `SELL MATS`.
- **DATAMINED** — recipes tagged `DATAMINED` are Forever additions found in client data by
  ForeverEcon (not an official patch note). Untagged recipes are original-game recipes that
  ForeverEcon lists for Forever; their skill numbers are original-game data, not re-verified in
  Forever.
- **Cooldowns are per character** — read from ForeverEcon's `/cooldowns` page (client build
  1.60.1.70938): 2 days on Arcanite and Legionite, 23 hours on the eight elemental transmutes,
  1 hour on Iron → Gold and Mithril → Truesilver, 10 minutes on Elemental Fire. Profit is shown
  **per craft**, never converted into a gold-per-day wage.
- **Unpriced / retired recipes are left out.** `Major Healing Potion` is no longer craftable in
  Forever, so it is not in the catalog.

**Cooking**

- **Mats cost** = each ingredient's lowest buyout × the quantity one craft uses. As with Alchemy,
  every ingredient is assumed bought on the AH — the board still charges what farmed mats would
  fetch, so "free" fish are not free.
- **Net profit / craft** = best crafted exit (output lowest buyout × yield × (1 − cut), or output
  vendor × yield) − mats cost. Multi-unit yields count the whole batch (for example Blood Sausage
  ×2, Goldthorn Tea ×4, Dirge's Kickin' Chimaerok Chops ×5).
- **Profit margin** = net profit / craft as a share of mats cost.
- **Craft vs mats** — if selling the ingredient bundle pays more than cooking, net profit is
  negative and the verdict reads `SELL MATS`. Cook only when the dish beats its ingredients (or
  when you value the effect more than the spread).
- **Effect** is the item's “What it does” text from ForeverEcon, shortened for the table; hover for
  the full text. ForeverEcon lists no effect for the three original-game dishes and a few Forever
  items, so those show a dash rather than a guess.
- **DATAMINED** — 124 of the 127 recipes are Forever additions found in client data by ForeverEcon
  (not an official patch note). The three untagged recipes — Grilled Squid, Nightfin Soup and
  Monster Omelet — are original-game recipes that ForeverEcon lists for Forever; their skill
  numbers are original-game data.
- **Cooldowns are per character, profit is per craft.** Cooking has no per-craft cooldown. Feasts
  and the Iron Oven are camping features that share a **1-hour cooldown per character** (client
  data, via ForeverEcon). Nothing here is converted into a gold-per-day wage.
- **Unpriced stays visible.** Recipes whose output or an ingredient has no lowest buyout on
  ForeverEcon are marked `UNPRICED` instead of being guessed or hidden.

**Engineering**

- **Mats cost** = each material's lowest buyout × the quantity one craft uses. Every material is
  assumed bought on the AH — including crafted parts such as Thorium Widgets or blasting powder,
  even when you could make them yourself. There is no "I farmed it myself" mode because that
  would hide the opportunity cost.
- **Net profit / craft** = best crafted exit (output lowest buyout × yield × (1 − cut), or output
  vendor × yield) − mats cost. Multi-unit yields count the whole batch (for example Thorium
  Grenade ×3, Rough Dynamite ×2, Crafted Light Shot ×200, Thorium Shells ×200).
- **Profit margin** = net profit / craft as a share of mats cost.
- **Craft vs mats** — if selling the materials themselves pays more than crafting, net profit is
  negative and the verdict reads `SELL MATS`; otherwise it is `AVOID`.
- **Verdict thresholds** — `CORE` is 1g+ profit per craft and 25+ sold/day; `STRONG` is 25s+ and
  25+ sold/day; `VOLUME` is a 500g+/day market with a positive craft; `ILLIQUID` is under 25
  sold/day; missing prices stay visible as `UNPRICED`. Engineering spans cheap ammo and powders
  through high-ticket guns, so `25+ sold/day` is the durable-demand bar here rather than cooking's
  100+/day. The KPI row and trap notes use the same thresholds.
- **Effect** is the item's “What it does” text from ForeverEcon, clamped to two lines in the
  table; hover for the full text. ForeverEcon lists no effect for 88 of the 246 items (many parts
  and passive gear pieces), so those show a dash rather than a guess.
- **DATAMINED** — 242 of the 246 recipes are Forever additions found in client data by
  ForeverEcon (not an official patch note). The four untagged recipes — Thorium Grenade, Dense
  Blasting Powder, Thorium Widget and Solid Blasting Powder — are original-game recipes that
  ForeverEcon lists for Forever; their skill numbers are original-game data.
- **Cooldowns are per character, profit is per craft.** Engineering has no per-craft cooldown.
  The Anarchist's Workbench, Reagent Bot and Repair Bot are camping features that share a
  **1-hour cooldown per character** (client item text via ForeverEcon). Nothing here is converted
  into a gold-per-day wage.
- **Unpriced stays visible.** Recipes whose output or a material has no lowest buyout on
  ForeverEcon are marked `UNPRICED` instead of being guessed or hidden — this is common for new
  Forever rockets and a few gated gadgets, whose outputs have no scans yet.

**Leatherworking**

- **Mats cost** = each material's lowest buyout × the quantity one craft uses. Every material is
  assumed bought on the AH — leathers, hides, thread, dyes, scales and even crafted pieces such
  as Cured Rugged Hide or Heavy Leather are charged at what they would fetch, not treated as
  free. There is no "I farmed it myself" mode because that would hide the opportunity cost.
- **Net profit / craft** = best crafted exit (output lowest buyout × yield × (1 − cut), or output
  vendor × yield) − mats cost. **Profit margin** = net profit / craft as a share of mats cost.
- **Craft vs mats** — if selling the materials themselves pays more than crafting, net profit is
  negative and the verdict reads `SELL MATS`; otherwise it is `AVOID`.
- **Verdict thresholds** — `CORE` is 1g+ profit per craft and 25+ sold/day; `STRONG` is 25s+ and
  25+ sold/day; `VOLUME` is a 500g+/day market with a positive craft; `ILLIQUID` is under 25
  sold/day (the default filter hides those); missing prices stay visible as `UNPRICED`. The KPI
  row and trap notes use the same thresholds. Many high-ticket Forever armor pieces are thin
  (under 25 sold/day), so lower **Min sold / day** to 0 to see them.
- **Categories** — armor and gear are split by the item slot ForeverEcon labels (Head, Shoulder,
  Back, Chest, Wrist, Hands, Waist, Legs, Feet); the rest are Armor kits & camp and Leathers &
  trade goods. The slot/type lives on the item page; there is no separate Leatherworking-only
  subcategory published by the source.
- **Effect** is the item's “What it does” text from ForeverEcon, clamped to two lines in the
  table; hover for the full text. Only 27 of the 484 recipes list one (mostly armor kits, quivers,
  a few special gear pieces, and the three camp objects); the rest show a dash rather than a guess.
- **DATAMINED** — 481 of the 484 recipes are Forever additions found in client data by
  ForeverEcon (not an official patch note). The three untagged recipes — Rugged Armor Kit, Cured
  Rugged Hide and Thick Armor Kit — are original-game recipes that ForeverEcon lists for Forever;
  their skill numbers (250/250/200) are original-game data.
- **Cooldowns are per character, profit is per craft.** Leatherworking has no per-craft cooldown.
  The Camp Tent, Tanning Rack and Sewing Machine are camping features that share a **1-hour
  cooldown per character** (client item text via ForeverEcon). Nothing here is converted into a
  gold-per-day wage.
- **Unpriced stays visible.** Many Forever leatherworking pieces (especially armor and scales)
  have no output listing yet, and a few recipes need a material with no buyout; those stay visible
  as `UNPRICED` rather than being guessed or hidden.

**Blacksmithing, Enchanting, Tailoring**

- **Coverage** — the three newest tabs are built from 1,056 tracked AHledger/Forever recipes
  (Blacksmithing 504, Enchanting 82, Tailoring 470) and 1,381 item rows (638 Blacksmithing,
  155 Enchanting, 588 Tailoring). All tabs share the same mats-cost,
  output, vendor, net-profit, margin, sold/day, market/day and verdict columns.
- **Categories** — Blacksmithing: camp & forge, weapons, shields, armor by slot (Head, Shoulder,
  Chest, Wrist, Hands, Waist, Legs, Feet) and bars/stones/goods. Enchanting: camp & tools, oils &
  coatings, wands & staves, runed rods, relics & trinkets, enchanted goods. Tailoring: camp &
  banners, bags & containers, armor by slot (Head, Shoulder, Back, Chest, Wrist, Hands, Waist, Legs,
  Feet), cloth & trade goods.
  Enchanting covers the **82 item-producing** Forever recipes (oils, wands, rods, relics, enchanted
  goods and camp tools); service-only weapon/armor enchants have no output item or sale price and
  are not on the profit board.
- **DATAMINED vs classic** — the new tabs include the original-game recipes ForeverEcon still
  tags as classic: Blacksmithing 4 (Dense Weightstone, Dense Sharpening Stone, Thorium Belt,
  Elemental Sharpening Stone), Enchanting 1 (Runed Arcanite Rod), Tailoring 4 (Bolt of Mageweave,
  Bolt of Runecloth, Runecloth Bag, Mooncloth). Their skill numbers are original-game data;
  everything else is tagged DATAMINED.
- **Cooldowns are per character, profit is per craft.** Blacksmithing's Sharpening Wheel, Anvil
  and Master Forge; Enchanting's Enchanted Lute, Arcane Forge and Arcane Salvager; and Tailoring's
  Faction Banner, Loom and Spinning Wheel are camping features that share a **1-hour cooldown per
  character**. Tailoring also has Mooncloth on a **4-day per-character cooldown**. Profit is never
  multiplied by daily cooldown counts.
- **Effect** is the item's Use/Equip or “What it does” text where the client/source provides one;
  plain armor, bars, cloth and many trade goods show a dash. **Unpriced** outputs or materials
  stay visible instead of being hidden or guessed, and the trap notes call out losing recipes,
  thin high-profit markets and missing prices per tab.
- **Verdict thresholds** — Blacksmithing and Tailoring use the same durable-demand bar as
  Leatherworking/Engineering (CORE 1g+ and 25+ sold/day, STRONG 25s+ and 25+ sold/day, VOLUME
  500g+/day); Enchanting uses the Alchemy-style bar (CORE 25s+ and 100+ sold/day, STRONG 10s+ and
  25+ sold/day, VOLUME 1,000g+/day).

**All tabs**

- **Market / day** = buyout × sold/day × (1 − cut). It is pooled across **every realm** in the
  market, so it is a regional ceiling shared by all sellers — not your income.
- **Prices and volumes are pooled across every realm in the US PvP Alliance market**, not specific
  to your realm — AHledger's market data carries no realm. Your live auction house can differ from
  the pooled lowest buyout, especially on thin items where a single player scan moves the quote.
  Volumes are AHledger's estimates (or ForeverEcon's for raw materials), not your sales.
- **No gold-per-hour anywhere.** ForeverEcon explicitly refuses to publish expected value per
  cast because drop rates don't exist publicly, and this board follows that rule. Cooldown crafts
  are deliberately not multiplied by daily cooldown counts.
- **Medians are padded.** The board prices to the *lowest buyout*, which is what actually sells.
- **Prices are a snapshot** of AHledger's auction scans in copper precision, refreshed server-side
  every ~10 minutes and quietly overlaid in the browser every 5 minutes — not a tick-by-tick
  auction-house feed. The source's own coverage is partial and can lag between player scans.
- **Mats cost** uses the cheaper of AHledger's bulk reagent buy price (average of the cheapest
  20 units, or the cheapest quarter when fewer than 80 are listed) and the static NPC vendor buy
  price for vendor-sold reagents; output and "sell mats" values use the item market price.

## Attribution

Prices belong to [AHledger](https://ahledger.com), with cross-checks and raw-material sales
estimates via [ForeverEcon](https://foreverecon.com) and listing/trend data from
[AltBank](https://altbank-ah.com). This is an unofficial guild tool, not affiliated with or
endorsed by Blizzard Entertainment. If any source's author asks you to stop reading it, stop —
and ask for a feed instead.
