from __future__ import annotations

from pathlib import Path


FORBIDDEN = ["JsonUtility.ToJson", "raw json", "{\"", "[{"]


def main() -> int:
    root = Path("unity_client/Assets/Scripts/Presenters")
    failures: list[str] = []
    if not root.exists():
        print("presenters_dir_missing")
        return 1

    for path in sorted(root.glob("*.cs")):
        text = path.read_text(encoding="utf-8").lower()
        for needle in FORBIDDEN:
            if needle.lower() in text:
                failures.append(f"{path}: contains forbidden pattern '{needle}'")

    if failures:
        for failure in failures:
            print(f"ERROR: {failure}")
        return 1

    print("unity_presenter_check_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
