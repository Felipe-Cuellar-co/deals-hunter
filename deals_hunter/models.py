from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class WatchItem:
    id: str
    name: str
    queries: list[str]
    include_any: list[str] = field(default_factory=list)
    include_all: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    min_price: int = 0
    max_price: int | None = None
    target_price: int | None = None
    min_inches: int | None = None
    drop_pct: float | None = None


@dataclass
class Offer:
    store_id: str
    store_name: str
    product_id: str
    title: str
    price: int                      # COP, what anyone can pay today
    url: str
    seller: str = ""
    brand: str = ""
    list_price: int | None = None   # the store's own "before" price
    note: str = ""                  # e.g. cheaper price with a store card
    item_id: str = ""               # watchlist item this offer matched

    @property
    def key(self) -> str:
        return f"{self.store_id}:{self.product_id}"

    @property
    def claimed_discount(self) -> float:
        if self.list_price and self.list_price > self.price:
            return round(100 * (1 - self.price / self.list_price), 1)
        return 0.0


@dataclass
class Deal:
    offer: Offer
    reasons: list[str]
    verified: bool                  # True when backed by our own price history / target
    median: int | None = None
    lowest: int | None = None
