"""Small polite HTTP client: identifies itself, throttles, retries only transient errors."""
from __future__ import annotations

import time

import requests

from . import __version__

try:  # trust the operating system's certificates (needed behind corporate proxies)
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass

USER_AGENT = f"deals-hunter/{__version__} (personal price tracker)"
MIN_INTERVAL = 1.0  # seconds between requests to the same host


class StoreBlocked(Exception):
    """The store refused the request (401/403/429). We do not try to get around it."""


class Client:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
            "Accept-Language": "es-CO,es;q=0.9",
        })
        self._last: dict[str, float] = {}

    def get(self, url: str, **kwargs) -> requests.Response:
        return self.request("GET", url, **kwargs)

    def request(self, method: str, url: str, **kwargs) -> requests.Response:
        host = url.split("/")[2]
        kwargs.setdefault("timeout", 30)
        last_error: Exception | None = None
        for attempt in range(3):
            wait = MIN_INTERVAL - (time.monotonic() - self._last.get(host, 0))
            if wait > 0:
                time.sleep(wait)
            try:
                resp = self.session.request(method, url, **kwargs)
            except requests.RequestException as exc:
                last_error = exc
            else:
                if resp.status_code in (401, 403, 429):
                    raise StoreBlocked(f"HTTP {resp.status_code} from {host}")
                if resp.status_code < 500:
                    resp.raise_for_status()
                    return resp
                last_error = requests.HTTPError(f"HTTP {resp.status_code} from {host}")
            finally:
                self._last[host] = time.monotonic()
            time.sleep(2 * (attempt + 1))
        raise last_error  # type: ignore[misc]
