"""Price history as plain, git-friendly files.

data/history/YYYY-MM.csv  one row per product per day, plus a row whenever the price changes
data/products.json        latest known details and alert state per product
data/alerts.csv           every alert sent, for the daily summary
"""
from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .models import Offer

FIELDS = ["ts", "key", "item", "price", "list_price"]
ALERT_FIELDS = ["ts", "key", "item", "price", "verified", "reason"]


class History:
    def __init__(self, data_dir: Path, keep_days: int = 120) -> None:
        self.dir = data_dir
        self.history_dir = data_dir / "history"
        self.products_file = data_dir / "products.json"
        self.rows: dict[str, list[tuple[datetime, int]]] = {}
        self.products: dict[str, dict] = {}
        self.alerts_file = data_dir / "alerts.csv"
        self._pending: list[dict] = []
        self._pending_alerts: list[dict] = []
        self._load(keep_days)

    def _load(self, keep_days: int) -> None:
        if self.products_file.exists():
            self.products = json.loads(self.products_file.read_text(encoding="utf-8"))
        cutoff = datetime.now(timezone.utc) - timedelta(days=keep_days)
        for path in sorted(self.history_dir.glob("*.csv")):
            with path.open(encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh):
                    ts = datetime.fromisoformat(row["ts"])
                    if ts >= cutoff:
                        self.rows.setdefault(row["key"], []).append((ts, int(row["price"])))

    def prices(self, key: str, days: int, before: datetime) -> list[tuple[datetime, int]]:
        start = before - timedelta(days=days)
        return [(ts, p) for ts, p in self.rows.get(key, []) if start <= ts < before]

    def record(self, offer: Offer, now: datetime) -> None:
        seen = self.rows.setdefault(offer.key, [])
        if not seen or seen[-1][1] != offer.price or seen[-1][0].date() != now.date():
            seen.append((now, offer.price))
            self._pending.append({
                "ts": now.isoformat(timespec="seconds"),
                "key": offer.key,
                "item": offer.item_id,
                "price": offer.price,
                "list_price": offer.list_price or "",
            })
        product = self.products.setdefault(offer.key, {"first_seen": now.date().isoformat()})
        product.update({
            "item": offer.item_id,
            "store": offer.store_name,
            "title": offer.title,
            "brand": offer.brand,
            "seller": offer.seller,
            "url": offer.url,
            "last_price": offer.price,
            "last_seen": now.date().isoformat(),
        })

    def log_alert(self, offer: Offer, verified: bool, reason: str, now: datetime) -> None:
        self._pending_alerts.append({
            "ts": now.isoformat(timespec="seconds"), "key": offer.key, "item": offer.item_id,
            "price": offer.price, "verified": int(verified), "reason": reason,
        })

    def alerts(self) -> list[dict]:
        if not self.alerts_file.exists():
            return []
        with self.alerts_file.open(encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))

    def save(self, now: datetime) -> None:
        self.history_dir.mkdir(parents=True, exist_ok=True)
        if self._pending_alerts:
            new_file = not self.alerts_file.exists()
            with self.alerts_file.open("a", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=ALERT_FIELDS)
                if new_file:
                    writer.writeheader()
                writer.writerows(self._pending_alerts)
            self._pending_alerts = []
        if self._pending:
            path = self.history_dir / f"{now:%Y-%m}.csv"
            new_file = not path.exists()
            with path.open("a", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=FIELDS)
                if new_file:
                    writer.writeheader()
                writer.writerows(self._pending)
            self._pending = []
        self.products_file.write_text(
            json.dumps(self.products, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
            encoding="utf-8",
        )
