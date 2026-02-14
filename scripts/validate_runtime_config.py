from __future__ import annotations

import argparse
import os
from pathlib import Path

REQUIRED_KEYS = [
    "EMAIL_IMAP_HOST",
    "EMAIL_IMAP_USER",
    "EMAIL_IMAP_PASSWORD",
    "DISCORD_BOT_TOKEN",
    "DISCORD_GUILD_ID",
    "DISCORD_CHANNEL_ID",
    "IBKR_HOST",
    "IBKR_PORT",
    "IBKR_CLIENT_ID",
    "BINANCE_API_KEY",
    "BINANCE_API_SECRET",
]

PROFILE_REQUIRED_KEYS = {
    "full": REQUIRED_KEYS,
    "binance-only": ["BINANCE_API_KEY", "BINANCE_API_SECRET"],
}


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key and key not in os.environ:
            os.environ[key] = value


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate runtime credential/config env values")
    parser.add_argument("--env-file", default="config/runtime.env")
    parser.add_argument("--strict", action="store_true", help="exit non-zero if any required key is missing")
    parser.add_argument("--profile", default="binance-only", choices=["binance-only", "full"])
    args = parser.parse_args()

    load_env_file(Path(args.env_file))

    missing: list[str] = []
    for key in PROFILE_REQUIRED_KEYS[args.profile]:
        value = os.environ.get(key, "").strip()
        if value == "" or value.lower() in {"replace_me", "changeme"}:
            missing.append(key)

    if missing:
        print("runtime_config_missing=" + ",".join(missing))
        return 1 if args.strict else 0

    print("runtime_config_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
