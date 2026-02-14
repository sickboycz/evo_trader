from __future__ import annotations

import hashlib
import hmac
import json
import random
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sidecars.binance.config import BinanceConfig
from sidecars.redact import redact_value, redact_with_values


@dataclass(frozen=True)
class HttpResult:
    status: int
    payload: dict[str, Any] | list[Any]


def canonical_query(params: dict[str, Any]) -> str:
    items = sorted((str(key), str(value)) for key, value in params.items())
    return urlencode(items)


def hmac_sha256_hex(secret: str, query_string: str) -> str:
    return hmac.new(secret.encode("utf-8"), query_string.encode("utf-8"), hashlib.sha256).hexdigest()


class BinanceRestClient:
    def __init__(self, config: BinanceConfig) -> None:
        self.config = config

    def _signed_params(self, params: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = dict(params or {})
        payload.setdefault("recvWindow", self.config.recv_window_ms)
        payload["timestamp"] = int(time.time() * 1000)
        query = canonical_query(payload)
        payload["signature"] = hmac_sha256_hex(self.config.api_secret, query)
        return payload

    def _request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        signed: bool = False,
        require_api_key: bool = False,
    ) -> HttpResult:
        if require_api_key and not self.config.api_key:
            raise ValueError("missing BINANCE_API_KEY")
        if signed and not self.config.api_secret:
            raise ValueError("missing BINANCE_API_SECRET")

        payload = self._signed_params(params) if signed else dict(params or {})
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        if require_api_key:
            headers["X-MBX-APIKEY"] = self.config.api_key

        last_exc: Exception | None = None
        for attempt in range(self.config.max_retries + 1):
            try:
                url = f"{self.config.api_base_url}{path}"
                data: bytes | None = None
                if method.upper() == "GET":
                    if payload:
                        url += "?" + canonical_query(payload)
                else:
                    data = canonical_query(payload).encode("utf-8")

                req = Request(url=url, data=data, method=method.upper(), headers=headers)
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
                detail = redact_with_values(detail, [self.config.api_key, self.config.api_secret])
                raise RuntimeError(f"binance_http_error status={exc.code} detail={detail[:400]}") from exc
            except (URLError, TimeoutError) as exc:
                last_exc = exc
                self._sleep_backoff(attempt)
                continue
            except Exception as exc:
                last_exc = exc
                self._sleep_backoff(attempt)
                continue

        api_key_suffix = redact_value(self.config.api_key)
        raise RuntimeError(
            f"binance_request_failed path={path} retries={self.config.max_retries} api_key={api_key_suffix} err={last_exc}"
        )

    def _sleep_backoff(self, attempt: int) -> None:
        capped = min(attempt, 6)
        base = self.config.backoff_base_sec * (2**capped)
        jitter = random.uniform(0.0, base * 0.25)
        time.sleep(base + jitter)

    def get_server_time(self) -> dict[str, Any]:
        return self._request("GET", "/api/v3/time").payload  # type: ignore[return-value]

    def get_exchange_info(self) -> dict[str, Any]:
        return self._request("GET", "/api/v3/exchangeInfo").payload  # type: ignore[return-value]

    def get_account(self) -> dict[str, Any]:
        return self._request("GET", "/api/v3/account", signed=True, require_api_key=True).payload  # type: ignore[return-value]

    def test_order(
        self,
        symbol: str,
        side: str = "BUY",
        order_type: str = "MARKET",
        quantity: str = "0.001",
        **extra: Any,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "quantity": quantity,
        }
        payload.update(extra)
        return self._request("POST", "/api/v3/order/test", params=payload, signed=True, require_api_key=True).payload  # type: ignore[return-value]
