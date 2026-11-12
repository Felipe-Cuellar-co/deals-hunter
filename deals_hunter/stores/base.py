from __future__ import annotations

from ..http import Client
from ..matching import seller_trusted
from ..models import Offer


class Store:
    """One retailer. Subclasses implement search() and return only trusted-seller offers."""

    def __init__(self, config: dict, client: Client) -> None:
        self.config = config
        self.client = client
        self.id: str = config["id"]
        self.name: str = config.get("name", self.id)
        self.trusted: list[str] = config.get("trusted_sellers", [])

    def is_trusted(self, seller: str) -> bool:
        return seller_trusted(seller, self.trusted)

    def search(self, query: str, limit: int) -> list[Offer]:
        raise NotImplementedError
