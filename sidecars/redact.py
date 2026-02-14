from __future__ import annotations

from typing import Any

SENSITIVE_KEYWORDS = ("secret", "token", "password", "api_key", "apikey")


def redact_value(value: Any, keep_tail: int = 4) -> str:
    text = str(value)
    if text == "":
        return ""
    if len(text) <= keep_tail:
        return "***"
    return "***" + text[-keep_tail:]


def is_sensitive_key(key: str) -> bool:
    key_lc = key.lower()
    return any(keyword in key_lc for keyword in SENSITIVE_KEYWORDS)


def redact_mapping(payload: dict[str, Any]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for key, value in payload.items():
        if is_sensitive_key(key):
            output[key] = redact_value(value)
        else:
            output[key] = value
    return output


def redact_with_values(text: str, secrets: list[str]) -> str:
    redacted = text
    for secret in secrets:
        value = str(secret).strip()
        if value:
            redacted = redacted.replace(value, redact_value(value))
    return redacted
