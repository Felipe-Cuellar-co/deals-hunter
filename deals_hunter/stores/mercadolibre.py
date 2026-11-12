"""MercadoLibre Colombia through its official API.

MercadoLibre blocks anonymous access, so this needs your own free developer app
(https://developers.mercadolibre.com.co) with ML_CLIENT_ID and ML_CLIENT_SECRET set
as environment variables. Only listings from official brand stores are kept.

EXPERIMENTAL: written against the public API docs but not yet tested with real
credentials. MercadoLibre has been restricting the search endpoint for some apps.
"""
from __future__ import annotations

import os

from ..http import StoreBlocked
from ..models import Offer
from .base import Store

API = "https://api.mercadolibre.com"
PAGE = 50


class MercadoLibreStore(Store):
    _token: str | None = None

    def _auth(self) -> dict:
        if not self._token:
            client_id = os.environ.get("ML_CLIENT_ID")
            secret = os.environ.get("ML_CLIENT_SECRET")
            if not client_id or not secret:
                raise StoreBlocked("ML_CLIENT_ID / ML_CLIENT_SECRET not set")
            resp = self.client.request("POST", f"{API}/oauth/token", data={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": secret,
            })
            self._token = resp.json()["access_token"]
        return {"Authorization": f"Bearer {self._token}"}

    def search(self, query: str, limit: int) -> list[Offer]:
        site = self.config.get("site", "MCO")
        official_only = self.config.get("official_stores_only", True)
        offers: list[Offer] = []
        for offset in range(0, limit, PAGE):
            params = {"q": query, "limit": PAGE, "offset": offset, "condition": "new"}
            if official_only:
                params["official_store"] = "all"
            resp = self.client.get(f"{API}/sites/{site}/search", params=params, headers=self._auth())
            results = resp.json().get("results", [])
            for r in results:
                store_name = r.get("official_store_name") or ""
                if official_only and not r.get("official_store_id"):
                    continue
                price = int(round(r.get("price") or 0))
                if price <= 0 or r.get("currency_id") != "COP":
                    continue
                original = int(round(r.get("original_price") or 0))
                offers.append(Offer(
                    store_id=self.id,
                    store_name=self.name,
                    product_id=str(r.get("id")),
                    title=(r.get("title") or "").strip(),
                    price=price,
                    list_price=original if original > price else None,
                    url=r.get("permalink", ""),
                    seller=store_name or "MercadoLibre",
                ))
            if len(results) < PAGE:
                break
        return offers
