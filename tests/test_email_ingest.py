from pathlib import Path

from sidecars.email.ingest import parse_since, run_email_ingest, sanitize_text


def test_sanitize_removes_scripts() -> None:
    text = "<script>bad()</script><p>Hello</p>"
    assert "bad" not in sanitize_text(text)
    assert "Hello" in sanitize_text(text)


def test_parse_since() -> None:
    assert parse_since("24h") == 24
    assert parse_since("2d") == 48


def test_email_ingest_from_eml(tmp_path: Path) -> None:
    out = tmp_path / "digest.json"
    eml = Path("tests/fixtures/sample_digest.eml")
    digest = run_email_ingest(24, out_path=out, eml_path=eml)
    assert out.exists()
    assert "Market moved higher" in digest["summary"]
    assert digest["attachments"]
    assert digest["source_mode"] == "eml"


def test_email_ingest_fallback_status(tmp_path: Path) -> None:
    out = tmp_path / "digest.json"
    digest = run_email_ingest(24, out_path=out, eml_path=None)
    assert out.exists()
    if digest.get("source_mode") == "none":
        assert digest["status"] == "digest_unavailable"
