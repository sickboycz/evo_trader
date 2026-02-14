from __future__ import annotations

import argparse
import email
import imaplib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import Message
from pathlib import Path


@dataclass(frozen=True)
class AttachmentMeta:
    filename: str
    content_type: str
    size: int


def sanitize_text(raw: str) -> str:
    cleaned = re.sub(r"<script.*?>.*?</script>", "", raw, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def extract_digest_from_message(msg: Message) -> dict:
    text_chunks: list[str] = []
    attachments: list[AttachmentMeta] = []

    if msg.is_multipart():
        for part in msg.walk():
            content_disposition = part.get_content_disposition()
            content_type = part.get_content_type()
            payload = part.get_payload(decode=True) or b""
            if content_disposition == "attachment":
                attachments.append(
                    AttachmentMeta(
                        filename=part.get_filename() or "attachment.bin",
                        content_type=content_type,
                        size=len(payload),
                    )
                )
            elif content_type in {"text/plain", "text/html"}:
                charset = part.get_content_charset() or "utf-8"
                text_chunks.append(payload.decode(charset, errors="replace"))
    else:
        payload = msg.get_payload(decode=True) or b""
        charset = msg.get_content_charset() or "utf-8"
        text_chunks.append(payload.decode(charset, errors="replace"))

    text = sanitize_text("\n".join(text_chunks))
    return {
        "subject": msg.get("Subject", ""),
        "from": msg.get("From", ""),
        "date": msg.get("Date", ""),
        "summary": text[:3000],
        "attachments": [attachment.__dict__ for attachment in attachments],
    }


def _load_from_eml(path: Path) -> dict:
    msg = email.message_from_bytes(path.read_bytes())
    return extract_digest_from_message(msg)


def _imap_fetch_latest_digest(since_hours: int) -> dict | None:
    host = __import__("os").environ.get("EMAIL_IMAP_HOST")
    user = __import__("os").environ.get("EMAIL_IMAP_USER")
    password = __import__("os").environ.get("EMAIL_IMAP_PASSWORD")
    mailbox = __import__("os").environ.get("EMAIL_IMAP_MAILBOX", "INBOX")

    if not host or not user or not password:
        return None

    since_date = (datetime.now(timezone.utc) - timedelta(hours=since_hours)).strftime("%d-%b-%Y")
    client = imaplib.IMAP4_SSL(host)
    try:
        client.login(user, password)
        client.select(mailbox)
        status, data = client.search(None, f'(SINCE "{since_date}")')
        if status != "OK" or not data or not data[0]:
            return None

        msg_ids = data[0].split()
        latest = msg_ids[-1]
        status, payload = client.fetch(latest, "(RFC822)")
        if status != "OK" or not payload:
            return None

        raw = payload[0][1]
        msg = email.message_from_bytes(raw)
        return extract_digest_from_message(msg)
    finally:
        try:
            client.logout()
        except Exception:
            pass


def run_email_ingest(since_hours: int, out_path: Path, eml_path: Path | None = None) -> dict:
    digest: dict
    if eml_path is not None:
        digest = _load_from_eml(eml_path)
        digest["source_mode"] = "eml"
    else:
        fetched = _imap_fetch_latest_digest(since_hours=since_hours)
        if fetched is not None:
            digest = fetched
            digest["source_mode"] = "imap"
        else:
            digest = {
                "subject": "",
                "from": "",
                "date": "",
                "summary": "",
                "attachments": [],
                "status": "digest_unavailable",
                "source_mode": "none",
            }

    digest["generated_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(digest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return digest


def parse_since(value: str) -> int:
    value = value.strip().lower()
    if value.endswith("h"):
        return int(value[:-1])
    if value.endswith("d"):
        return int(value[:-1]) * 24
    raise ValueError("since value must use h or d suffix, e.g. 24h or 1d")


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest digest email from IMAP or local .eml")
    parser.add_argument("--since", default="24h")
    parser.add_argument("--out", required=True)
    parser.add_argument("--eml")
    args = parser.parse_args()

    since_hours = parse_since(args.since)
    digest = run_email_ingest(since_hours, Path(args.out), Path(args.eml) if args.eml else None)
    print(f"email_ingest_ok summary_len={len(digest.get('summary', ''))} out={args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
