# Deals Hunter 🇨🇴

Tracks prices of the things you want to buy across legitimate Colombian stores, keeps a
price history, and alerts you when a price is genuinely good.

Currently watching: **Televisores (50"+)**, **PlayStation 5** and **GTA VI**. Add anything
else by editing [config/watchlist.yaml](config/watchlist.yaml).

Latest results: [reports/latest.md](reports/latest.md)

## How it works

1. Every 4 hours a GitHub Actions job searches each store for each watchlist item.
2. Listings are filtered so only the real product remains (no accessories, no lookalikes,
   no prices too low to be real).
3. Prices are appended to `data/history/` and committed to the repo.
4. A deal alert fires only when it is **verified** by the tracker's own data:
   - price at or below the `target_price` you set, or
   - at least 12% below that product's own 30-day median, or
   - a new all-time low after a week or more of tracking.

The median needs 7 days of history for a product before it is used.

Store-announced discounts ("antes $X") are shown in the report marked ⚠️ but do not alert:
nearly every TV claims −50%, so they mean little on their own.

> Alerts get useful after a few days, once there is history to compare against. To get
> alerts from day one, set a `target_price` on the item.

## Stores

| Store | Status |
|---|---|
| Éxito, Jumbo, Olímpica, Sony Store, Pepe Ganga, Panamericana | ✅ working |
| Falabella | ✅ working |
| MercadoLibre | ⚙️ optional, needs your own API credentials (see below), untested |
| Alkosto, Ktronix, Alkomprar | ❌ not supported yet (no public search endpoint) |
| Amazon | ❌ not supported (blocks automated access; would need Amazon's Product Advertising API) |

**Safety:** only stores listed in [config/stores.yaml](config/stores.yaml) are scanned, all
established retailers. Inside each store, offers from third-party marketplace sellers are
discarded: only products sold by the store itself (`trusted_sellers`) are kept. The tool
identifies itself honestly, waits between requests, and stops when a store refuses access.

## Run it locally

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # macOS/Linux: .venv/bin/pip
.venv/Scripts/python -m deals_hunter scan
```

Useful options: `--dry-run` (print, save nothing), `--item ps5`, `--store exito`,
`--notify` (send alerts). Tests: `python -m pytest`.

Dashboard data: `python -m deals_hunter dashboard-data` writes `build/dashboard/*.json`
(price history, every scan's store status and alerts, read from `data/` and the report in
each commit). Those are the files attached to the dashboard artifact; upload them again to
refresh it.

## Run it daily on GitHub (free)

1. Create a **private** repository on your personal GitHub account and push this project.
2. In the repo: **Settings → Actions → General → Workflow permissions → Read and write**.
3. Done. The `Scan deals` workflow runs every 4 hours; start it by hand from the Actions tab.

Alerts:

- **GitHub issue** (no setup): each batch of new deals opens an issue labelled `deal`.
  GitHub emails you if you watch the repo.
- **Telegram** (optional): create a bot with @BotFather, then run
  `python -m deals_hunter telegram-setup` in a terminal. It asks for the token (hidden),
  finds your chat, sends a test message and saves the `TELEGRAM_BOT_TOKEN` and
  `TELEGRAM_CHAT_ID` repository secrets. To check GitHub can reach Telegram: Actions →
  Scan deals → Run workflow → tick "Only send a Telegram test message".

### Daily summary on Telegram

Every day at about 8:00 a.m. (Colombia) the `Daily summary` workflow sends one Telegram
message with, for each watchlist item: how many products are available, the three
cheapest right now, the lowest price ever recorded, and the alerts from the last 24 hours.
It reads the stored history only. Preview it with `python -m deals_hunter daily-summary`,
or send one now from Actions → Daily summary → Run workflow.

### MercadoLibre (optional)

MercadoLibre requires authentication. Create a free app at
<https://developers.mercadolibre.com.co>, add the secrets `ML_CLIENT_ID` and
`ML_CLIENT_SECRET`, and set `enabled: true` for `mercadolibre` in `config/stores.yaml`.
Only listings from official brand stores are kept. This adapter has not been tested with
real credentials yet.

## Add something to watch

Add a block to `config/watchlist.yaml`:

```yaml
  - id: airpods
    name: AirPods Pro
    queries: ["airpods pro"]
    include_any: ["airpods pro"]
    exclude: ["estuche", "funda", "replica"]
    min_price: 600000
    target_price: 850000
```

Then check it with `python -m deals_hunter scan --dry-run --item airpods` and tune
`exclude` / `min_price` until only real products show up.

## Use it with Claude Code

Open the folder in Claude Code. [CLAUDE.md](CLAUDE.md) explains the project, and two
commands are included:

- `/scan` — run a scan and summarise the best prices
- `/watch <product>` — add a product to the watchlist and tune its filters

## Project layout

```
config/watchlist.yaml   what to hunt for
config/stores.yaml      allowlisted stores and trusted sellers
deals_hunter/stores/    one adapter per kind of store site
deals_hunter/deals.py   deal rules
data/                   price history (written by scans)
reports/latest.md       latest report
```
