---
description: Add a product to the watchlist and tune its filters
argument-hint: <product> [target price]
---

Add "$ARGUMENTS" to `config/watchlist.yaml` following the field comments at the top of
that file.

1. Pick a short `id`, two or three `queries`, `include_any` phrases, and a `min_price`
   that rules out accessories. Set `target_price` only if I gave one.
2. Run `python -m deals_hunter scan --dry-run --item <id>` and inspect the results.
3. Tighten `exclude`, `include_all` or `min_price` until only the real product remains,
   re-running the dry run each time.
4. Show me the final block and the five cheapest offers found.
