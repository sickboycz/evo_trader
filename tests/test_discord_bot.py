from pathlib import Path

from sidecars.discord.bot import DiscordCouncilBot


def test_discord_offline_ask_blocked(tmp_path: Path) -> None:
    bot = DiscordCouncilBot("http://127.0.0.1:1", mode="replay", audit_path=tmp_path / "audit.ndjson")
    result = bot.handle_command(actor="u1", command_line="/ask hello")
    assert result["error"] == "disabled_in_offline_mode"
    assert (tmp_path / "audit.ndjson").exists()
