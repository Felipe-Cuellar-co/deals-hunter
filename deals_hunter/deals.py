"""Deal detection.

A deal is "verified" when it is backed by something we measured ourselves:
  * the price is at or below the target you set, or
  * it dropped well below the product's own 30-day median, or
  * it is a new lowest price after at least a week of tracking.
A store's own "was/now" discount is reported too, but flagged unverified because
"before" prices are often inflated.
"""
from __future__ import annotations

from datetime import datetime
from statistics import median

from .models import Deal, Offer, WatchItem
from .storage import History

MIN_DAYS_FOR_MEDIAN = 7  # fewer days and one day at full list price fakes a "drop"
MIN_DAYS_FOR_LOW = 7
REALERT_FACTOR = 0.97   # alert again only if at least 3% cheaper than the last alert
RESET_FACTOR = 1.05     # forget the alert once the price is 5% above it again


def cop(value: int | float | None) -> str:
    return "—" if value is None else f"${value:,.0f}".replace(",", ".")


def evaluate(offer: Offer, item: WatchItem, history: History, settings: dict, now: datetime) -> Deal | None:
    """Call BEFORE recording the current observation."""
    past = history.prices(offer.key, settings.get("history_days", 30), now)
    days = {ts.date() for ts, _ in past}
    med = int(median(p for _, p in past)) if len(days) >= MIN_DAYS_FOR_MEDIAN else None
    all_past = history.prices(offer.key, 3650, now)
    span = (now - all_past[0][0]).days if all_past else 0
    lowest = min(p for _, p in all_past) if all_past else None

    reasons: list[str] = []
    verified = False
    if item.target_price and offer.price <= item.target_price:
        reasons.append(f"En o bajo tu precio objetivo ({cop(item.target_price)})")
        verified = True
    drop_pct = item.drop_pct or settings.get("drop_pct", 12)
    if med and offer.price <= med * (1 - drop_pct / 100):
        reasons.append(f"{100 * (1 - offer.price / med):.0f}% bajo su mediana de 30 días ({cop(med)})")
        verified = True
    if lowest and span >= MIN_DAYS_FOR_LOW and offer.price < lowest:
        reasons.append(f"Nuevo mínimo histórico (antes {cop(lowest)}, {span} días de seguimiento)")
        verified = True
    if not verified and offer.claimed_discount >= settings.get("claimed_pct", 35):
        reasons.append(
            f"La tienda anuncia -{offer.claimed_discount:.0f}% (antes {cop(offer.list_price)}, sin verificar)"
        )
    if not reasons:
        return None
    return Deal(offer=offer, reasons=reasons, verified=verified, median=med, lowest=lowest)


def should_alert(deal: Deal, history: History) -> bool:
    """Avoid repeating the same alert every scan."""
    alerted = history.products.get(deal.offer.key, {}).get("alerted_price")
    return alerted is None or deal.offer.price <= alerted * REALERT_FACTOR


def mark_alerted(deal: Deal, history: History) -> None:
    history.products[deal.offer.key]["alerted_price"] = deal.offer.price


def reset_stale_alerts(offers: list[Offer], history: History) -> None:
    for offer in offers:
        product = history.products.get(offer.key, {})
        alerted = product.get("alerted_price")
        if alerted and offer.price >= alerted * RESET_FACTOR:
            product.pop("alerted_price")
