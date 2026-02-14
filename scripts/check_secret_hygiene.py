from __future__ import annotations

import re
import subprocess
from pathlib import Path

PLACEHOLDERS = {
    "",
    "replace_me",
    "changeme",
    "example",
    "example_value",
    "your_value_here",
    "<redacted>",
    "redacted",
    "none",
    "null",
}

SENSITIVE_ASSIGNMENT_KEYS = {
    "BINANCE_API_KEY",
    "BINANCE_API_SECRET",
    "DISCORD_BOT_TOKEN",
    "EMAIL_IMAP_PASSWORD",
    "IBKR_PASSWORD",
}

IGNORED_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".pdf",
    ".zip",
    ".unitypackage",
    ".dll",
    ".so",
    ".dylib",
    ".exe",
    ".bin",
}

SECRET_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]


def _tracked_files() -> list[Path]:
    raw = subprocess.check_output(["git", "ls-files", "-z"], text=False)
    paths = [Path(item.decode("utf-8")) for item in raw.split(b"\0") if item]
    return paths


def _is_placeholder(value: str) -> bool:
    candidate = value.strip().strip('"').strip("'").strip().lower()
    return candidate in PLACEHOLDERS or candidate.startswith("${")


def _validate_assignments(path: Path, text: str, issues: list[str]) -> None:
    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key in SENSITIVE_ASSIGNMENT_KEYS and not _is_placeholder(value):
            issues.append(f"{path}:{lineno} sensitive assignment for {key}")


def _validate_patterns(path: Path, text: str, issues: list[str]) -> None:
    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        for pattern in SECRET_PATTERNS:
            if pattern.search(line):
                issues.append(f"{path}:{lineno} matched secret pattern: {pattern.pattern}")


def main() -> int:
    tracked = _tracked_files()
    issues: list[str] = []

    if Path("config/runtime.env") in tracked:
        issues.append("config/runtime.env is tracked; it must remain git-ignored")

    for path in tracked:
        if path.suffix.lower() in IGNORED_SUFFIXES:
            continue
        if path.name == "runtime.env":
            issues.append(f"{path} is tracked; runtime env files must not be committed")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        _validate_assignments(path, text, issues)
        _validate_patterns(path, text, issues)

    if issues:
        print("secret_hygiene_fail")
        for issue in issues:
            print(issue)
        return 1

    print("secret_hygiene_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
