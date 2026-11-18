"""Daily Telegram summary built from the price history already in the repo.

For each watchlist item: how many products are tracked, the cheapest ones right now,
the lowest price ever recorded, and the alerts sent in the last 24 hours.
It only reads data/; it never scans stores itself.
"""
from __future__ import annotations

import html
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .deals import cop
from .models import WatchItem
from .storage import History

BOGOTA = ZoneInfo("America/Bogota")
CURRENT_DAYS = 2   # a product counts as "available now" if seen in the last 2 days
TOP_N = 3
MONTHS = "ene feb mar abr may jun jul ago sep oct nov dic".split()


def _day(d: date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]}"


def _link(title: str, url: str, limit: int = 60) -> str:
    title = title if len(title) <= limit else title[: limit - 1] + "…"
    return f'<a href="{html.escape(url, quote=True)}">{html.escape(title)}</a>'


def build(items: list[WatchItem], history: History, now: datetime) -> str:
    products = history.products
    all_ts = [ts for rows in history.rows.values() for ts, _ in rows]
    last_scan = max(all_ts) if all_ts else None
    fresh_since = (now - timedelta(days=CURRENT_DAYS)).date().isoformat()
    since_24h = now - timedelta(hours=24)
    recent_alerts = [a for a in history.alerts() if datetime.fromisoformat(a["ts"]) >= since_24h]

    local = now.astimezone(BOGOTA)
    out = [f"📊 <b>Deals Hunter · resumen del {_day(local.date())}</b>"]
    if last_scan:
        scan_local = last_scan.astimezone(BOGOTA)
        stores = {p["store"] for p in products.values() if p.get("last_seen", "") >= fresh_since}
        out.append(f"Último escaneo: {_day(scan_local.date())} {scan_local:%H:%M} · "
                   f"{len(stores)} tiendas")
    else:
        out.append("Aún no hay escaneos registrados.")

    for item in items:
        mine = {k: p for k, p in products.items() if p.get("item") == item.id}
        current = sorted((p for p in mine.values() if p.get("last_seen", "") >= fresh_since),
                         key=lambda p: p["last_price"])
        out += ["", f"<b>{html.escape(item.name)}</b> · {len(current)} productos disponibles"]
        if item.target_price:
            out.append(f"🎯 Tu precio objetivo: {cop(item.target_price)}")
        if not current:
            out.append("Sin resultados recientes.")
            continue
        out.append("💰 Mejores precios ahora:")
        for p in current[:TOP_N]:
            out.append(f"  {cop(p['last_price'])} · {_link(p['title'], p['url'])} ({html.escape(p['store'])})")

        lows = [(price, ts, key) for key in mine for ts, price in history.rows.get(key, [])]
        if lows:
            price, ts, key = min(lows)
            p = mine[key]
            still_there = p.get("last_seen", "") >= fresh_since and p.get("last_price") == price
            note = " · sigue a ese precio" if still_there else ""
            out.append(f"📉 Mínimo registrado: {cop(price)} · {html.escape(p['title'][:45])} "
                       f"({html.escape(p['store'])}, {_day(ts.astimezone(BOGOTA).date())}){note}")

        mine_alerts = [a for a in recent_alerts if a["item"] == item.id]
        if mine_alerts:
            out.append("🔥 Ofertas en las últimas 24 h:")
            for a in mine_alerts:
                p = products.get(a["key"], {})
                mark = "✅" if a["verified"] == "1" else "⚠️"
                out.append(f"  {mark} {cop(int(a['price']))} · {_link(p.get('title', a['key']), p.get('url', ''))} "
                           f"— {html.escape(a['reason'])}")
        else:
            out.append("🔥 Ofertas en las últimas 24 h: ninguna")

    out += ["", "✅ verificada con historial propio · ⚠️ descuento anunciado por la tienda"]
    return "\n".join(out)
