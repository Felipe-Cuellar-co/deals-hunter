"""Decide whether a store listing really is the product on the watchlist."""
from __future__ import annotations

import re
import unicodedata

from .models import Offer, WatchItem

_INCHES = re.compile(r"(\d{2,3})\s*(?:\"|''|”|pulgadas|pulgada|pulg\b|pul\b|in\b|inch)", re.I)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def has_phrase(norm_text: str, phrase: str) -> bool:
    """Whole-word phrase match on already-normalized text."""
    return f" {normalize(phrase)} " in f" {norm_text} "


def screen_inches(title: str) -> int | None:
    sizes = [int(m) for m in _INCHES.findall(title or "") if 19 <= int(m) <= 120]
    return max(sizes) if sizes else None


def matches(item: WatchItem, offer: Offer) -> bool:
    title = normalize(offer.title)
    if item.include_any and not any(has_phrase(title, k) for k in item.include_any):
        return False
    if not all(has_phrase(title, k) for k in item.include_all):
        return False
    if any(has_phrase(title, k) for k in item.exclude):
        return False
    if offer.price < item.min_price:
        return False
    if item.max_price and offer.price > item.max_price:
        return False
    if item.min_inches:
        inches = screen_inches(offer.title)
        if inches is None or inches < item.min_inches:
            return False
    return True


def seller_trusted(seller: str, trusted: list[str]) -> bool:
    name = normalize(seller)
    return any(normalize(t) in name for t in trusted)
