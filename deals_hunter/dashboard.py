"""Export the scan history as the data files behind the Deals Hunter dashboard.

Reads only what the repo already records:
  - data/history/*.csv and data/products.json  -> observations.json
  - reports/latest.md at every commit that changed it, plus the working copy
                                               -> runs.json, store_runs.json, alerts.json
Each file is JSON {rows, meta}; meta carries this module's source so the dashboard can show it.
"""
from __future__ import annotations

import csv
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

COT = timezone(timedelta(hours=-5))
# Short labels the dashboard page uses for each watchlist id.
LABELS = {"tv": "Televisor", "ps5": "PlayStation 5", "gta6": "GTA VI"}


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          text=True, encoding="utf-8", check=True).stdout


def observations(root: Path, labels: dict[str, str]) -> list[dict]:
    products = json.loads((root / "data" / "products.json").read_text(encoding="utf-8"))
    rows = []
    for path in sorted((root / "data" / "history").glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                ts = datetime.fromisoformat(r["ts"])
                p = products.get(r["key"], {})
                rows.append({
                    "ts": ts.isoformat(timespec="seconds"),
                    # UTC, because storage writes one row per product per UTC day.
                    "day": ts.astimezone(timezone.utc).date().isoformat(),
                    "key": r["key"],
                    "item": labels.get(r["item"], r["item"]),
                    "store": p.get("store", r["key"].split(":")[0]),
                    "brand": (p.get("brand") or "").title(),
                    "title": p.get("title", r["key"]),
                    "url": p.get("url", ""),
                    "price": int(r["price"]),
                    "list_price": int(r["list_price"]) if r["list_price"] else None,
                })
    return rows


def parse_report(text: str, headings: dict[str, str], url_item: dict[str, str]) -> tuple[dict, list, list]:
    """One scan's report -> (run row, store rows, alert rows). headings maps section title -> column."""
    m = re.search(r"# Deals Hunter — (\d{4}-\d\d-\d\d \d\d:\d\d)", text)
    local = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M").replace(tzinfo=COT)
    run = local.isoformat(timespec="minutes")
    row: dict = {"run": run, "day": local.date().isoformat()}
    for head, label in headings.items():
        mm = re.search(rf"## {re.escape(head)}\n\n(\d+) productos seguidos", text)
        row[label] = int(mm.group(1)) if mm else None

    stores, ok, failed, total = [], 0, 0, 0
    block = text.split("## Estado de las tiendas", 1)[-1]
    for store, status in re.findall(r"^\| ([^|]+?) \| ([^|]+?) \|$", block, re.M):
        if store == "Tienda" or set(store) <= {"-"}:
            continue
        mm = re.match(r"ok · (\d+) productos", status)
        if status == "desactivada":
            state, n = "off", None
        elif mm:
            state, n = "ok", int(mm.group(1))
            ok, total = ok + 1, total + n
        else:
            state, n = "failed", None
            failed += 1
        stores.append({"run": run, "store": store, "state": state, "products": n, "detail": status})

    alerts = []
    block = text.split("## Alertas nuevas en este escaneo", 1)[-1].split("\n## ", 1)[0]
    for title, url, price, store, why in re.findall(
            r"^- \S+ \*\*\[(.+?)\]\((.+?)\)\*\* — \$([\d.]+) en (.+?)\s*\n\s+(.+)$", block, re.M):
        alerts.append({"run": run, "item": url_item.get(url, ""), "title": title, "url": url,
                       "price": int(price.replace(".", "")), "store": store, "reason": why.strip()})
    row.update({"stores_ok": ok, "stores_failed": failed, "store_products": total,
                "alerts": len(alerts)})
    return row, stores, alerts


def scans(root: Path, headings: dict[str, str], url_item: dict[str, str]) -> tuple[list, list, list]:
    # Every commit that changed the report holds one scan (some local scans were committed
    # together with code changes); the working copy adds an uncommitted scan, if any.
    commits = _git(root, "log", "--reverse", "--format=%H", "--", "reports/latest.md").split()
    texts = [_git(root, "show", f"{h}:reports/latest.md") for h in commits]
    latest = root / "reports" / "latest.md"
    if latest.exists():
        texts.append(latest.read_text(encoding="utf-8"))
    runs, store_runs, alerts, seen = [], [], [], set()
    for text in texts:
        row, stores, found = parse_report(text, headings, url_item)
        if row["run"] in seen:
            continue
        seen.add(row["run"])
        runs.append(row)
        store_runs += stores
        alerts += found
    return runs, store_runs, alerts


def export(root: Path, out: Path) -> dict[str, int]:
    watch = yaml.safe_load((root / "config" / "watchlist.yaml").read_text(encoding="utf-8"))
    labels = {i["id"]: LABELS.get(i["id"], i["name"]) for i in watch["items"]}
    headings = {i["name"]: i["id"] for i in watch["items"]}
    products = json.loads((root / "data" / "products.json").read_text(encoding="utf-8"))
    url_item = {p["url"]: labels.get(p["item"], p["item"]) for p in products.values()}

    obs = observations(root, labels)
    runs, store_runs, alerts = scans(root, headings, url_item)

    code = {"label": "deals_hunter/dashboard.py", "value": Path(__file__).read_text(encoding="utf-8"),
            "type": "code", "lang": "python"}
    reports = "reports/latest.md at each commit that changed it, plus the working copy"
    out.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name, rows, src in [
        ("observations", obs, "data/history/*.csv + data/products.json"),
        ("runs", runs, reports),
        ("store_runs", store_runs, reports),
        ("alerts", alerts, reports),
    ]:
        (out / f"{name}.json").write_text(
            json.dumps({"rows": rows, "meta": [code, {"label": "Input", "value": src}]}, ensure_ascii=False),
            encoding="utf-8")
        counts[name] = len(rows)
    return counts
