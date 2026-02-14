from __future__ import annotations

from pathlib import Path

from engine_py.charter_gate import check_charters


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    failures = check_charters(repo_root)

    if failures:
        for failure in failures:
            print(f"ERROR: {failure}")
        return 1

    print("charter_check_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
