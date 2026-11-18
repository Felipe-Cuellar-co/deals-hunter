# Deals Hunter

Personal price tracker for legitimate Colombian stores. Python 3.12+, deps in `requirements.txt`.

## Commands

- Setup: `python -m venv .venv` then `.venv/Scripts/pip install -r requirements.txt pytest` (Windows) or `.venv/bin/pip ...`
- Scan: `python -m deals_hunter scan` (`--dry-run`, `--item ID`, `--store ID`, `--notify`)
- Tests: `python -m pytest -q`

## How it fits together

- `config/watchlist.yaml` — items to track and deal thresholds. Adding a product is config only.
- `config/stores.yaml` — allowlist of stores, each with `trusted_sellers`.
- `deals_hunter/stores/` — adapters: `vtex.py` (Éxito, Jumbo, Olímpica, Sony, Pepe Ganga,
  Panamericana), `falabella.py`, `mercadolibre.py` (official API, needs credentials, untested).
  New adapter = subclass `Store`, register in `stores/__init__.py`.
- `matching.py` filters listings; `deals.py` decides what is a deal; `storage.py` writes
  `data/history/YYYY-MM.csv` and `data/products.json`; `report.py` writes `reports/latest.md`.
- `.github/workflows/scan.yml` runs the scan every 4 hours and commits `data/` and `reports/`.
- `.github/workflows/daily-summary.yml` sends `summary.py`'s Telegram message daily at 13:00 UTC.
- `data/alerts.csv` logs every alert sent (used by the daily summary).

## Rules

- Only add established, legally registered retailers to `stores.yaml`, and keep only
  first-party sellers. Never weaken the seller filter to get more results.
- Do not work around store blocks (login walls, CAPTCHAs, bot protection, hidden API keys).
  If a store refuses access, leave it unsupported or use its official API.
- Keep the honest User-Agent and the per-host delay in `http.py`.
- VTEX needs `%20` for spaces in `ft=`; `+` returns HTTP 400.
- Prices are integers in COP. Report text is in Spanish.
- `data/` is the price history: never delete or rewrite it.
