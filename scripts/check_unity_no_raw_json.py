from __future__ import annotations

import re
from pathlib import Path


FORBIDDEN = ["JsonUtility.ToJson", "raw json", "{\"", "[{"]
JSON_LIKE_STRING = re.compile(r'"[^"\n]*\{[^"\n]*:[^"\n]*\}[^"\n]*"')
JSON_LIKE_TEXT = re.compile(r"\{\s*\"[^\"]+\"\s*:")


def main() -> int:
    script_roots = [Path("unity_client/Assets/Scripts")]
    prefab_roots = [
        Path("unity_client/Assets/Prefabs"),
        Path("unity_client/Assets/Scenes"),
        Path("unity_client/Assets/Tests/PlayMode"),
    ]
    runtime_text_roots = [
        Path("outputs/unity/playmode_rendered_text.log"),
        Path("outputs/unity/playmode_rendered_text"),
    ]
    failures: list[str] = []
    if not any(root.exists() for root in script_roots):
        print("unity_scripts_dir_missing")
        return 1

    for root in script_roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*.cs")):
            text_raw = path.read_text(encoding="utf-8")
            text = text_raw.lower()
            if path.name == "NoRawJsonUiAudit.cs":
                # Audit utility intentionally contains JSON pattern regexes.
                continue
            for needle in FORBIDDEN:
                if needle.lower() in text:
                    failures.append(f"{path}: contains forbidden pattern '{needle}'")
            if JSON_LIKE_STRING.search(text_raw):
                failures.append(f"{path}: contains json-like string payload")

    for root in prefab_roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            if path.suffix.lower() not in {".prefab", ".unity", ".cs"}:
                continue
            text = path.read_text(encoding="utf-8")
            if JSON_LIKE_TEXT.search(text):
                failures.append(f"{path}: contains json-like serialized text")

    for root in runtime_text_roots:
        if not root.exists():
            continue
        if root.is_file():
            files = [root]
        else:
            files = sorted(root.rglob("*.txt"))
        for path in files:
            text = path.read_text(encoding="utf-8")
            if JSON_LIKE_TEXT.search(text):
                failures.append(f"{path}: playmode rendered text contains json-like payload")

    if failures:
        for failure in failures:
            print(f"ERROR: {failure}")
        return 1

    print("unity_presenter_check_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
