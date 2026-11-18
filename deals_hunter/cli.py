from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import deals as deal_rules
from . import notify, report, stores
from .http import Client, StoreBlocked
from .matching import matches
from .models import Deal, Offer, WatchItem
from .storage import History

ROOT = Path(__file__).resolve().parent.parent


def load_config(root: Path) -> tuple[list[WatchItem], dict, list[dict]]:
    watch = yaml.safe_load((root / "config" / "watchlist.yaml").read_text(encoding="utf-8"))
    store_cfg = yaml.safe_load((root / "config" / "stores.yaml").read_text(encoding="utf-8"))
    items = [WatchItem(**raw) for raw in watch["items"]]
    return items, watch.get("settings", {}), store_cfg["stores"]


def collect(items: list[WatchItem], settings: dict, store_cfgs: list[dict]) -> tuple[list[Offer], dict[str, str]]:
    """Query every store for every item; keep the cheapest matching offer per product."""
    client = Client()
    limit = settings.get("max_results_per_query", 100)
    best: dict[str, Offer] = {}
    status: dict[str, str] = {}
    for cfg in store_cfgs:
        store = stores.build(cfg, client)
        if not cfg.get("enabled", True):
            status[store.name] = "desactivada"
            continue
        found, error = 0, ""
        for item in items:
            for query in item.queries:
                try:
                    results = store.search(query, limit)
                except StoreBlocked as exc:
                    error = f"bloqueada ({exc})"
                    break
                except Exception as exc:  # one broken store must not stop the scan
                    error = f"error ({type(exc).__name__}: {exc})"[:120]
                    break
                for offer in results:
                    if not matches(item, offer):
                        continue
                    offer.item_id = item.id
                    if offer.key not in best or offer.price < best[offer.key].price:
                        found += offer.key not in best
                        best[offer.key] = offer
            if error:
                break
        status[store.name] = error or f"ok · {found} productos"
        print(f"  {store.name}: {status[store.name]}", file=sys.stderr)
    return list(best.values()), status


def cmd_scan(args: argparse.Namespace) -> int:
    root = Path(args.root)
    items, settings, store_cfgs = load_config(root)
    if args.item:
        items = [i for i in items if i.id in args.item]
    if args.store:
        store_cfgs = [s for s in store_cfgs if s["id"] in args.store]
    if not items or not store_cfgs:
        print("Nothing to scan: check --item / --store values.", file=sys.stderr)
        return 2

    now = datetime.now(timezone.utc)
    history = History(root / "data")
    by_id = {i.id: i for i in items}
    offers, status = collect(items, settings, store_cfgs)

    found: list[Deal] = []
    for offer in offers:
        deal = deal_rules.evaluate(offer, by_id[offer.item_id], history, settings, now)
        history.record(offer, now)
        if deal:
            found.append(deal)
    deal_rules.reset_stale_alerts(offers, history)
    found.sort(key=lambda d: (not d.verified, d.offer.price))
    # Store-announced discounts are everywhere, so by default only verified deals alert.
    alert_claimed = settings.get("alert_on_claimed", False)
    new_alerts = [d for d in found
                  if (d.verified or alert_claimed) and deal_rules.should_alert(d, history)]

    text = report.build(now, items, offers, found, new_alerts, status)
    if args.dry_run:
        print(text)
        return 0

    channels = notify.send(new_alerts) if args.notify else []
    for deal in new_alerts:
        deal_rules.mark_alerted(deal, history)
        history.log_alert(deal.offer, deal.verified, "; ".join(deal.reasons), now)
    history.save(now)
    out = root / "reports" / "latest.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(text, encoding="utf-8")

    verified = sum(d.verified for d in found)
    print(f"{len(offers)} productos · {verified} ofertas verificadas · {len(new_alerts)} alertas nuevas"
          + (f" · enviadas por {', '.join(channels)}" if channels else ""))
    for deal in new_alerts:
        print("\n" + notify.format_deal(deal))
    print(f"\nReporte: {out}")
    return 0 if any(s.startswith("ok") for s in status.values()) else 1


def cmd_daily_summary(args: argparse.Namespace) -> int:
    from . import summary

    root = Path(args.root)
    items, _, _ = load_config(root)
    text = summary.build(items, History(root / "data"), datetime.now(timezone.utc))
    if not args.send:
        print(text)
        return 0
    if not notify.telegram_text(text):
        print("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID are not set.", file=sys.stderr)
        return 1
    print("Daily summary sent to Telegram.")
    return 0


def cmd_telegram_setup(args: argparse.Namespace) -> int:
    from . import telegram_setup

    return telegram_setup.run(Path(args.root))


def cmd_notify_test(args: argparse.Namespace) -> int:
    """Send a Telegram test message using TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID."""
    import os

    from . import telegram_setup

    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID are not set.", file=sys.stderr)
        return 1
    telegram_setup.send_test(token, chat, "desde GitHub" if os.environ.get("GITHUB_ACTIONS") else "prueba")
    print("Telegram test message sent.")
    return 0


def cmd_dashboard_data(args: argparse.Namespace) -> int:
    from . import dashboard

    root = Path(args.root)
    out = Path(args.out) if args.out else root / "build" / "dashboard"
    for name, n in dashboard.export(root, out).items():
        print(f"  {name}.json: {n} filas")
    print(f"\nArchivos del dashboard: {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="deals_hunter", description="Price tracker for Colombian stores")
    parser.add_argument("--root", default=str(ROOT), help="project folder holding config/ and data/")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="scan stores, record prices, detect deals")
    scan.add_argument("--item", action="append", help="only this watchlist id (repeatable)")
    scan.add_argument("--store", action="append", help="only this store id (repeatable)")
    scan.add_argument("--notify", action="store_true", help="send alerts (Telegram / GitHub issue)")
    scan.add_argument("--dry-run", action="store_true", help="print the report, save nothing")
    scan.set_defaults(func=cmd_scan)
    sub.add_parser("telegram-setup", help="connect a Telegram bot (interactive)").set_defaults(
        func=cmd_telegram_setup)
    daily = sub.add_parser("daily-summary", help="daily Telegram summary from the stored history")
    daily.add_argument("--send", action="store_true", help="send to Telegram (default: print)")
    daily.set_defaults(func=cmd_daily_summary)
    sub.add_parser("notify-test", help="send a Telegram test message").set_defaults(func=cmd_notify_test)
    dash = sub.add_parser("dashboard-data", help="export scan history as the dashboard's data files")
    dash.add_argument("--out", help="output folder (default: build/dashboard)")
    dash.set_defaults(func=cmd_dashboard_data)
    args = parser.parse_args(argv)
    return args.func(args)
