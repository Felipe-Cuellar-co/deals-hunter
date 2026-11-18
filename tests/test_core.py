from datetime import datetime, timedelta, timezone

from deals_hunter import deals
from deals_hunter.matching import matches, normalize, screen_inches, seller_trusted
from deals_hunter.models import Offer, WatchItem
from deals_hunter.storage import History
from deals_hunter.stores.falabella import FalabellaStore
from deals_hunter.stores.vtex import VtexStore

NOW = datetime(2026, 11, 12, 12, tzinfo=timezone.utc)
SETTINGS = {"drop_pct": 12, "claimed_pct": 35, "history_days": 30}

PS5 = WatchItem(id="ps5", name="PS5", queries=["ps5"], include_any=["playstation 5", "ps5"],
                include_all=["consola"], exclude=["control"], min_price=1_500_000)
GTA = WatchItem(id="gta6", name="GTA VI", queries=["gta vi"],
                include_any=["gta vi", "grand theft auto vi"], min_price=150_000)
TV = WatchItem(id="tv", name="TV", queries=["tv"], include_any=["televisor"], min_inches=50)


def offer(title, price, list_price=None, pid="1"):
    return Offer("s", "Store", pid, title, price, "http://x", list_price=list_price, item_id="ps5")


def test_normalize_strips_accents_and_symbols():
    assert normalize("Consola PlayStation 5® Edición") == "consola playstation 5 edicion"


def test_matching_rules():
    assert matches(PS5, offer("Consola PlayStation 5® Slim 1TB", 2_900_000))
    assert not matches(PS5, offer("Control PS5 DualSense", 2_900_000))       # excluded word
    assert not matches(PS5, offer("Juego PS5 FC 26", 2_900_000))             # not a console
    assert not matches(PS5, offer("Consola PS5 Slim", 319_990))              # too cheap to be real
    assert matches(GTA, offer("Juego PS5 Grand Theft Auto VI", 369_900))
    assert not matches(GTA, offer("GTA Vice City Definitive", 369_900))      # whole words only
    assert not matches(GTA, offer("Grand Theft Auto V Premium", 369_900))


def test_screen_size_filter():
    assert screen_inches('Televisor Samsung 55" QLED') == 55
    assert screen_inches("Televisor LG 65 pulgadas 4K") == 65
    assert matches(TV, offer("Televisor TCL 50 Pulgadas", 1_000_000))
    assert not matches(TV, offer("Televisor Kalley 32 pulgadas HD", 1_000_000))
    assert not matches(TV, offer("Televisor sin medida", 1_000_000))


def test_seller_trust():
    assert seller_trusted("Sony B2C Colombia", ["sony"])
    assert seller_trusted("Éxito", ["exito"])
    assert not seller_trusted("tienda dingo", ["exito"])


def test_vtex_ignores_third_party_and_out_of_stock():
    store = VtexStore({"id": "exito", "base_url": "https://x", "trusted_sellers": ["exito"]}, None)

    def seller(name, price, qty=5):
        return {"sellerName": name, "commertialOffer": {"Price": price, "ListPrice": 3_500_000,
                                                        "AvailableQuantity": qty}}
    product = {"productId": "9", "productName": "Consola PS5", "link": "https://x/p", "brand": "SONY",
               "items": [{"sellers": [seller("tienda dingo", 319_990), seller("Éxito", 2_999_900),
                                      seller("Éxito", 2_500_000, qty=0)]}]}
    best = store._best_offer(product)
    assert best.price == 2_999_900 and best.seller == "Éxito" and best.list_price == 3_500_000
    product["items"][0]["sellers"] = [seller("tienda dingo", 319_990)]
    assert store._best_offer(product) is None


def test_falabella_price_parsing():
    store = FalabellaStore({"id": "falabella", "base_url": "https://x", "trusted_sellers": ["falabella"]}, None)
    raw = {"productId": "7", "displayName": "TV 58", "url": "https://x/7", "sellerId": "FALABELLA_COLOMBIA",
           "prices": [{"type": "cmrPrice", "crossed": False, "price": ["1.799.900"]},
                      {"type": "internetPrice", "crossed": False, "price": ["1.899.900"]},
                      {"type": "normalPrice", "crossed": True, "price": ["3.299.900"]}]}
    o = store._parse(raw)
    assert (o.price, o.list_price) == (1_899_900, 3_299_900) and "CMR" in o.note
    assert store._parse({**raw, "sellerId": "OTRO_VENDEDOR"}) is None


def seeded_history(tmp_path, prices):
    h = History(tmp_path)
    for days_ago, price in prices:
        h.record(offer("Consola PS5", price), NOW - timedelta(days=days_ago))
    return h


def test_drop_below_median_is_verified(tmp_path):
    h = seeded_history(tmp_path, [(d, 3_000_000) for d in range(9, 2, -1)])
    assert deals.evaluate(offer("Consola PS5", 3_000_000), PS5, h, SETTINGS, NOW) is None
    deal = deals.evaluate(offer("Consola PS5", 2_500_000), PS5, h, SETTINGS, NOW)
    assert deal.verified and deal.median == 3_000_000


def test_new_all_time_low_needs_a_week(tmp_path):
    h = seeded_history(tmp_path, [(10, 3_000_000), (2, 2_950_000)])
    deal = deals.evaluate(offer("Consola PS5", 2_900_000), PS5, h, SETTINGS, NOW)
    assert deal and deal.verified and "mínimo" in deal.reasons[0]


def test_target_price_and_claimed_discount(tmp_path):
    h = History(tmp_path)
    target = WatchItem(**{**PS5.__dict__, "target_price": 2_600_000})
    assert deals.evaluate(offer("Consola PS5", 2_600_000), target, h, SETTINGS, NOW).verified
    claimed = deals.evaluate(offer("Consola PS5", 2_000_000, list_price=4_000_000), PS5, h, SETTINGS, NOW)
    assert claimed and not claimed.verified


def test_alerts_are_not_repeated(tmp_path):
    h = seeded_history(tmp_path, [(d, 3_000_000) for d in range(9, 2, -1)])
    o = offer("Consola PS5", 2_500_000)
    deal = deals.evaluate(o, PS5, h, SETTINGS, NOW)
    h.record(o, NOW)
    assert deals.should_alert(deal, h)
    deals.mark_alerted(deal, h)
    assert not deals.should_alert(deal, h)
    cheaper = deals.evaluate(offer("Consola PS5", 2_300_000), PS5, h, SETTINGS, NOW + timedelta(hours=4))
    assert deals.should_alert(cheaper, h)
    deals.reset_stale_alerts([offer("Consola PS5", 3_000_000)], h)
    assert deals.should_alert(deal, h)


def test_history_roundtrip(tmp_path):
    h = History(tmp_path)
    o = offer("Consola PS5", 3_000_000)
    h.record(o, NOW - timedelta(hours=8))
    h.record(o, NOW - timedelta(hours=4))        # same day, same price: no new row
    h.record(offer("Consola PS5", 2_800_000), NOW)
    h.save(NOW)
    again = History(tmp_path)
    assert [p for _, p in again.rows["s:1"]] == [3_000_000, 2_800_000]
    assert again.products["s:1"]["last_price"] == 2_800_000


def test_dashboard_parses_a_scan_report():
    from deals_hunter.dashboard import parse_report

    text = (
        "# Deals Hunter — 2026-11-14 06:31 (hora Colombia)\n\n"
        "## Alertas nuevas en este escaneo\n\n"
        "- ✅ **[TV Hyundai 55](https://example.com/tv/p)** — $1.430.751 en Olímpica  \n"
        "  51% bajo su mediana de 30 días ($2.919.900)\n\n"
        "## Televisor\n\n134 productos seguidos. Los 15 más baratos:\n\n"
        "## Estado de las tiendas\n\n| Tienda | Estado |\n|---|---|\n"
        "| Éxito | bloqueada (HTTP 403 from www.exito.com) |\n"
        "| Jumbo | ok · 62 productos |\n"
        "| MercadoLibre (tiendas oficiales) | desactivada |\n"
    )
    run, stores, alerts = parse_report(text, {"Televisor": "Televisor"}, {"https://example.com/tv/p": "Televisor"})
    assert run["run"] == "2026-11-14T06:31-05:00"
    assert run["Televisor"] == 134
    assert (run["stores_ok"], run["stores_failed"], run["store_products"], run["alerts"]) == (1, 1, 62, 1)
    assert [s["state"] for s in stores] == ["failed", "ok", "off"]
    assert alerts[0]["price"] == 1430751 and alerts[0]["store"] == "Olímpica"
    assert alerts[0]["reason"].startswith("51% bajo")


def test_daily_summary(tmp_path):
    from deals_hunter import summary

    h = History(tmp_path)
    old = offer("Consola PS5 Slim", 3_000_000, pid="1")
    old.item_id = "ps5"
    h.record(old, NOW - timedelta(days=5))
    cheap = offer("Consola PS5 <Digital>", 2_500_000, pid="2")
    cheap.item_id = "ps5"
    h.record(cheap, NOW - timedelta(hours=3))
    h.record(offer("Consola PS5 Slim", 2_900_000, pid="1"), NOW - timedelta(hours=3))
    h.log_alert(cheap, True, "17% bajo su mediana", NOW - timedelta(hours=3))
    h.save(NOW)
    text = summary.build([PS5, GTA], History(tmp_path), NOW)
    assert "2 productos disponibles" in text
    assert text.index("$2.500.000") < text.index("$2.900.000")      # cheapest first
    assert "&lt;Digital&gt;" in text                                 # HTML-escaped for Telegram
    assert "✅ $2.500.000" in text and "17% bajo su mediana" in text  # alert in last 24 h
    assert "Mínimo registrado: $2.500.000" in text
    assert "GTA VI</b> · 0 productos" in text and "Sin resultados recientes" in text
