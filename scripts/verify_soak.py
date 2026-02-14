from __future__ import annotations

import argparse
import subprocess
import time


def main() -> int:
    parser = argparse.ArgumentParser(description="Run command repeatedly for soak checks")
    parser.add_argument("--iterations", type=int, default=15)
    parser.add_argument("--cmd", default="make runtime_tests")
    args = parser.parse_args()

    failures = 0
    started = time.time()
    for i in range(1, args.iterations + 1):
        result = subprocess.run(args.cmd, shell=True)
        if result.returncode != 0:
            failures += 1
            print(f"soak_iter={i} status=fail")
        else:
            print(f"soak_iter={i} status=ok")

    elapsed = time.time() - started
    print(f"soak_done iterations={args.iterations} failures={failures} elapsed_sec={elapsed:.2f}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
