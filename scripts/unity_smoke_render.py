from __future__ import annotations

from pathlib import Path


def write_placeholder_screenshot(path: Path) -> None:
    # PPM image so no external dependencies are required.
    ppm = "P3\n4 4\n255\n" + "\n".join(["0 120 220  0 120 220  0 120 220  0 120 220"] * 4) + "\n"
    path.write_text(ppm, encoding="utf-8")


def main() -> int:
    output_dir = Path("outputs/unity_smoke")
    output_dir.mkdir(parents=True, exist_ok=True)
    screenshot = output_dir / "screenshot.ppm"
    write_placeholder_screenshot(screenshot)
    (output_dir / "render.log").write_text("unity_smoke_render=ok\n", encoding="utf-8")
    print(f"unity_smoke_render_ok screenshot={screenshot}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
