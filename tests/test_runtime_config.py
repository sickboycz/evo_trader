from pathlib import Path

from scripts.validate_runtime_config import load_env_file


def test_load_env_file(tmp_path: Path, monkeypatch) -> None:
    env_path = tmp_path / "runtime.env"
    env_path.write_text(
        "EMAIL_IMAP_HOST=imap.example.com\n"
        "EMAIL_IMAP_USER=user@example.com\n"
        "DISCORD_BOT_TOKEN=abc\n",
        encoding="utf-8",
    )

    monkeypatch.delenv("EMAIL_IMAP_HOST", raising=False)
    monkeypatch.delenv("EMAIL_IMAP_USER", raising=False)
    monkeypatch.delenv("DISCORD_BOT_TOKEN", raising=False)

    load_env_file(env_path)

    assert __import__("os").environ["EMAIL_IMAP_HOST"] == "imap.example.com"
    assert __import__("os").environ["EMAIL_IMAP_USER"] == "user@example.com"
    assert __import__("os").environ["DISCORD_BOT_TOKEN"] == "abc"
