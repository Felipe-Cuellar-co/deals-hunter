"""Markdown report of the latest scan (reports/latest.md)."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from .deals import cop
from .models import Deal, Offer, WatchItem

TOP_N = 15


def _cell(text: str) -> str:
    return (text or "").replace("|", "/").replace("\n", " ")


def build(
    now: datetime,
    items: list[WatchItem],
    offers: list[Offer],
    deals: list[Deal],
    new_alerts: list[Deal],
    store_status: dict[str, str],
) -> str:
    local = now.astimezone(ZoneInfo("America/Bogota"))
    out = [f"# Deals Hunter — {local:%Y-%m-%d %H:%M} (hora Colombia)", ""]

    out += ["## Alertas nuevas en este escaneo", ""]
    if new_alerts:
        for d in new_alerts:
            o = d.offer
            mark = "✅" if d.verified else "⚠️"
            out.append(f"- {mark} **[{_cell(o.title)}]({o.url})** — {cop(o.price)} en {o.store_name}  ")
            out.append("  " + "; ".join(d.reasons) + (f"; {o.note}" if o.note else ""))
    else:
        out.append("Ninguna.")
    out.append("")

    deal_by_key = {d.offer.key: d for d in deals}
    for item in items:
        mine = sorted((o for o in offers if o.item_id == item.id), key=lambda o: o.price)
        out += [f"## {item.name}", ""]
        if not mine:
            out += ["Sin resultados en las tiendas escaneadas.", ""]
            continue
        out.append(f"{len(mine)} productos seguidos. Los {min(TOP_N, len(mine))} más baratos:")
        out += ["", "| Precio | Antes (tienda) | Mediana 30d | Producto | Tienda | Oferta |",
                "|---:|---:|---:|---|---|---|"]
        for o in mine[:TOP_N]:
            d = deal_by_key.get(o.key)
            flag = ("✅ " if d.verified else "⚠️ ") + d.reasons[0] if d else ""
            out.append(
                f"| {cop(o.price)} | {cop(o.list_price)} | {cop(d.median) if d and d.median else '—'} "
                f"| [{_cell(o.title)[:70]}]({o.url}) | {o.store_name} | {_cell(flag)} |"
            )
        out.append("")

    out += ["## Estado de las tiendas", "", "| Tienda | Estado |", "|---|---|"]
    out += [f"| {name} | {status} |" for name, status in store_status.items()]
    out += ["", "✅ = respaldada por historial propio o precio objetivo · "
                "⚠️ = descuento anunciado por la tienda, sin verificar", ""]
    return "\n".join(out)
