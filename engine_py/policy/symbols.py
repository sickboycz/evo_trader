from __future__ import annotations

DEFAULT_STABLE_QUOTES: tuple[str, ...] = ("USDT", "USDC", "FDUSD", "TUSD", "BUSD", "DAI")
DEFAULT_BASE_ALLOWLIST: tuple[str, ...] = ("BTC",)
DEFAULT_MULTISYMBOL_ALLOWLIST: tuple[str, ...] = ("BTC", "ETH")


def normalize_symbol(raw: str) -> str:
    symbol = (raw or "").strip().upper()
    if not symbol:
        raise ValueError("TRADING_SYMBOL is required")
    if not symbol.isalnum():
        raise ValueError("TRADING_SYMBOL must be alphanumeric (example: BTCUSDT)")
    return symbol


def parse_stable_quotes(raw: str | None) -> tuple[str, ...]:
    value = (raw or "").strip()
    if not value:
        return DEFAULT_STABLE_QUOTES

    items: list[str] = []
    for piece in value.split(","):
        quote = piece.strip().upper()
        if not quote:
            continue
        if not quote.isalpha():
            raise ValueError(f"invalid stablecoin quote: {quote}")
        if quote not in items:
            items.append(quote)

    if not items:
        raise ValueError("STABLECOIN_QUOTES must include at least one symbol")
    return tuple(items)


def split_symbol(symbol: str, stable_quotes: tuple[str, ...] = DEFAULT_STABLE_QUOTES) -> tuple[str, str]:
    normalized = normalize_symbol(symbol)
    ordered_quotes = sorted((quote.upper() for quote in stable_quotes), key=len, reverse=True)
    for quote in ordered_quotes:
        if normalized.endswith(quote) and len(normalized) > len(quote):
            base = normalized[: -len(quote)]
            return base, quote
    raise ValueError(
        f"TRADING_SYMBOL must end with one of stable quotes: {','.join(ordered_quotes)}"
    )


def validate_btc_stable_symbol(symbol: str, stable_quotes: tuple[str, ...] = DEFAULT_STABLE_QUOTES) -> tuple[str, str]:
    base, quote = split_symbol(symbol, stable_quotes=stable_quotes)
    if base != "BTC":
        raise ValueError(f"TRADING_SYMBOL base must be BTC for this cycle (got {base}{quote})")
    return base, quote


def validate_stable_symbol_with_allowlist(
    symbol: str,
    stable_quotes: tuple[str, ...] = DEFAULT_STABLE_QUOTES,
    base_allowlist: tuple[str, ...] = DEFAULT_MULTISYMBOL_ALLOWLIST,
) -> tuple[str, str]:
    base, quote = split_symbol(symbol, stable_quotes=stable_quotes)
    allowed = {item.strip().upper() for item in base_allowlist if item and item.strip()}
    if base not in allowed:
        raise ValueError(f"symbol base must be in allowlist ({','.join(sorted(allowed))})")
    return base, quote


def parse_symbol_list(
    raw: str | None,
    *,
    stable_quotes: tuple[str, ...] = DEFAULT_STABLE_QUOTES,
    base_allowlist: tuple[str, ...] = DEFAULT_MULTISYMBOL_ALLOWLIST,
) -> tuple[str, ...]:
    value = (raw or "").strip()
    if not value:
        return ()
    items: list[str] = []
    for piece in value.split(","):
        symbol = normalize_symbol(piece)
        validate_stable_symbol_with_allowlist(symbol, stable_quotes=stable_quotes, base_allowlist=base_allowlist)
        if symbol not in items:
            items.append(symbol)
    return tuple(items)
