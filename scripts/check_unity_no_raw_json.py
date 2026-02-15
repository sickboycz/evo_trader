from __future__ import annotations

import re
from pathlib import Path


FORBIDDEN = ["JsonUtility.ToJson", "raw json", "{\"", "[{"]
JSON_LIKE_STRING = re.compile(r'"[^"\n]*\{[^"\n]*:[^"\n]*\}[^"\n]*"')


def main() -> int:
    roots = [
        Path("unity_client/Assets/Scripts/Presenters"),
        Path("unity_client/Assets/Scripts/UI/Status"),
    ]
    failures: list[str] = []
    if not any(root.exists() for root in roots):
        print("unity_scripts_dir_missing")
        return 1

    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*.cs")):
            text_raw = path.read_text(encoding="utf-8")
            text = text_raw.lower()
            for needle in FORBIDDEN:
                if needle.lower() in text:
                    failures.append(f"{path}: contains forbidden pattern '{needle}'")
            if JSON_LIKE_STRING.search(text_raw):
                failures.append(f"{path}: contains json-like string payload")

    if failures:
        for failure in failures:
            print(f"ERROR: {failure}")
        return 1

    print("unity_presenter_check_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
