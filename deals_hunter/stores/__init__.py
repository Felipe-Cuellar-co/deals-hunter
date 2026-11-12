from __future__ import annotations

from .base import Store
from .falabella import FalabellaStore
from .mercadolibre import MercadoLibreStore
from .vtex import VtexStore

# To support a new kind of site, write a Store subclass and register it here.
ADAPTERS: dict[str, type[Store]] = {
    "vtex": VtexStore,
    "falabella": FalabellaStore,
    "mercadolibre": MercadoLibreStore,
}


def build(config: dict, client) -> Store:
    kind = config["type"]
    if kind not in ADAPTERS:
        raise ValueError(f"Unknown store type '{kind}' for store '{config.get('id')}'")
    return ADAPTERS[kind](config, client)
