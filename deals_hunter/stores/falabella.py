"""Falabella Colombia: reads the product data embedded in the public search page."""
from __future__ import annotations

import json
import re

from ..models import Offer
from .base import Store

_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
MAX_PAGES = 4


def _cop(values: list[str] | None) -> int:
    digits = re.sub(r"\D", "", (values or [""])[0])
    return int(digits) if digits else 0


class FalabellaStore(Store):
    def search(self, query: str, limit: int) -> list[Offer]:
        base = self.config["base_url"].rstrip("/")
        offers: list[Offer] = []
        for page in range(1, MAX_PAGES + 1):
            resp = self.client.get(f"{base}/falabella-co/search", params={"Ntt": query, "page": page})
            match = _NEXT_DATA.search(resp.text)
            if not match:
                break
            results = json.loads(match.group(1)).get("props", {}).get("pageProps", {}).get("results") or []
            if not results:
                break
            for raw in results:
                offer = self._parse(raw)
                if offer:
                    offers.append(offer)
            if len(offers) >= limit:
                break
        return offers

    def _parse(self, raw: dict) -> Offer | None:
        seller = raw.get("sellerName") or raw.get("sellerId") or ""
        if not self.is_trusted(seller):
            return None
        open_price, card_price, crossed = 0, 0, 0
        for p in raw.get("prices", []):
            value = _cop(p.get("price"))
            if not value:
                continue
            if p.get("crossed"):
                crossed = max(crossed, value)
            elif p.get("type") == "cmrPrice":
                card_price = value
            else:
                open_price = min(open_price, value) if open_price else value
        price = open_price or card_price
        if not price:
            return None
        note = ""
        if open_price and card_price and card_price < open_price:
            note = f"${card_price:,.0f} con tarjeta CMR".replace(",", ".")
        elif not open_price:
            note = "precio solo con tarjeta CMR"
        return Offer(
            store_id=self.id,
            store_name=self.name,
            product_id=str(raw.get("productId")),
            title=(raw.get("displayName") or "").strip(),
            price=price,
            list_price=crossed if crossed > price else None,
            url=raw.get("url", ""),
            seller=seller,
            brand=raw.get("brand", "") or "",
            note=note,
        )
