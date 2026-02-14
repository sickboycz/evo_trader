from __future__ import annotations

import argparse
from pathlib import Path

from engine_py.export.smoke_artifacts import export_smoke_artifacts


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate deterministic replay smoke artifacts.")
    parser.add_argument("--out", default="outputs/smoke_replay", help="Output directory path")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--ticks", type=int, default=32)
    args = parser.parse_args()

    out_dir = export_smoke_artifacts(Path(args.out), seed=args.seed, ticks=args.ticks)
    print(f"artifacts_written={out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
