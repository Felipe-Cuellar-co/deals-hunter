"""Stores running on VTEX (Éxito, Jumbo, Olímpica, Sony Store...) via the public catalogue API."""
from __future__ import annotations

from urllib.parse import quote

import requests

from ..models import Offer
from .base import Store

PAGE = 50
MAX_OFFSET = 2500  # VTEX hard limit


class VtexStore(Store):
    def search(self, query: str, limit: int) -> list[Offer]:
        base = self.config["base_url"].rstrip("/")
        offers: list[Offer] = []
        for start in range(0, min(limit, MAX_OFFSET), PAGE):
            try:
                # VTEX rejects "+" for spaces, so the query is encoded by hand with %20
                resp = self.client.get(
                    f"{base}/api/catalog_system/pub/products/search"
                    f"?ft={quote(query)}&_from={start}&_to={start + PAGE - 1}"
                )
            except requests.HTTPError as exc:
                # VTEX answers 400 when paging past the last result
                if start and exc.response is not None and exc.response.status_code == 400:
                    break
                raise
            products = resp.json() if resp.content else []
            if not isinstance(products, list) or not products:
                break
            for product in products:
                offer = self._best_offer(product)
                if offer:
                    offers.append(offer)
            if len(products) < PAGE:
                break
        return offers

    def _best_offer(self, product: dict) -> Offer | None:
        """Cheapest in-stock offer among trusted sellers across the product's SKUs."""
        best: Offer | None = None
        for sku in product.get("items", []):
            for seller in sku.get("sellers", []):
                name = seller.get("sellerName", "")
                if not self.is_trusted(name):
                    continue
                co = seller.get("commertialOffer") or {}
                price = int(round(co.get("Price") or 0))
                if price <= 0 or (co.get("AvailableQuantity") or 0) <= 0:
                    continue
                if best and price >= best.price:
                    continue
                list_price = int(round(co.get("ListPrice") or 0))
                best = Offer(
                    store_id=self.id,
                    store_name=self.name,
                    product_id=str(product.get("productId")),
                    title=(product.get("productName") or "").strip(),
                    price=price,
                    list_price=list_price if list_price > price else None,
                    url=product.get("link", ""),
                    seller=name,
                    brand=product.get("brand", "") or "",
                )
        return best
