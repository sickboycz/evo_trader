from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sidecars.binance.config import BinanceConfig


PRIVATE_PATH_PREFIXES = (
    "/api/v3/account",
    "/api/v3/order",
)


class PolicyViolationError(RuntimeError):
    pass


@dataclass(frozen=True)
class HttpResult:
    status: int
    payload: dict[str, Any] | list[Any]


class BinanceRestClient:
    def __init__(self, config: BinanceConfig) -> None:
        self.config = config

    def _assert_public_only(self, path: str) -> None:
        if self.config.venue_mode != "market_data_only":
            return
        if any(path.startswith(prefix) for prefix in PRIVATE_PATH_PREFIXES):
            raise PolicyViolationError(f"private endpoint blocked by policy: {path}")

    def _request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> HttpResult:
        self._assert_public_only(path)

        payload = dict(params or {})
        last_exc: Exception | None = None

        for attempt in range(self.config.max_retries + 1):
            try:
                url = f"{self.config.api_base_url}{path}"
                data: bytes | None = None

                if method.upper() == "GET":
                    if payload:
                        url += "?" + urlencode(sorted((str(k), str(v)) for k, v in payload.items()))
                else:
                    data = urlencode(sorted((str(k), str(v)) for k, v in payload.items())).encode("utf-8")

                req = Request(url=url, data=data, method=method.upper(), headers={"Content-Type": "application/x-www-form-urlencoded"})
                with urlopen(req, timeout=self.config.timeout_sec) as response:
                    status = getattr(response, "status", 200)
                    raw = response.read().decode("utf-8")
                    parsed = json.loads(raw) if raw else {}
                    return HttpResult(status=status, payload=parsed)

            except HTTPError as exc:
                last_exc = exc
                if exc.code == 429 or 500 <= exc.code < 600:
                    retry_after = exc.headers.get("Retry-After", "") if exc.headers is not None else ""
                    if retry_after.isdigit():
                        time.sleep(max(0, int(retry_after)))
                    else:
                        self._sleep_backoff(attempt)
                    continue
                detail = exc.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"binance_http_error status={exc.code} detail={detail[:320]}") from exc
            except (URLError, TimeoutError) as exc:
                last_exc = exc
                self._sleep_backoff(attempt)
                continue
            except Exception as exc:
                last_exc = exc
                self._sleep_backoff(attempt)
                continue

        raise RuntimeError(f"binance_request_failed path={path} retries={self.config.max_retries} err={last_exc}")

    def _sleep_backoff(self, attempt: int) -> None:
        capped = min(attempt, 6)
        base = self.config.backoff_base_sec * (2**capped)
        jitter = random.uniform(0.0, base * 0.25)
        time.sleep(base + jitter)

    def get_server_time(self) -> dict[str, Any]:
        return self._request("GET", "/api/v3/time").payload  # type: ignore[return-value]

    def get_exchange_info(self) -> dict[str, Any]:
        return self._request("GET", "/api/v3/exchangeInfo").payload  # type: ignore[return-value]
