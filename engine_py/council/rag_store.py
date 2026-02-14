from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RAGDocument:
    doc_id: str
    text: str
    metadata: dict


class RAGStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _doc_path(self, doc_id: str) -> Path:
        safe = re.sub(r"[^a-zA-Z0-9_.-]", "_", doc_id)
        return self.root / f"{safe}.json"

    def add_document(self, doc_id: str, text: str, metadata: dict | None = None) -> None:
        payload = {"doc_id": doc_id, "text": text, "metadata": metadata or {}}
        self._doc_path(doc_id).write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")

    def list_documents(self) -> list[RAGDocument]:
        docs: list[RAGDocument] = []
        for path in sorted(self.root.glob("*.json")):
            payload = json.loads(path.read_text(encoding="utf-8"))
            docs.append(RAGDocument(doc_id=payload["doc_id"], text=payload["text"], metadata=payload["metadata"]))
        return docs

    def query(self, query: str, top_k: int = 3) -> list[RAGDocument]:
        q_tokens = {token for token in re.findall(r"[a-zA-Z0-9_]+", query.lower()) if token}
        ranked: list[tuple[int, RAGDocument]] = []
        for doc in self.list_documents():
            d_tokens = set(re.findall(r"[a-zA-Z0-9_]+", doc.text.lower()))
            score = len(q_tokens & d_tokens)
            ranked.append((score, doc))

        ranked.sort(key=lambda item: (item[0], item[1].doc_id), reverse=True)
        return [doc for score, doc in ranked[:top_k] if score > 0]

    def ingest_artifacts(self, artifact_dir: Path) -> None:
        minutes = artifact_dir / "council_minutes.md"
        digest = artifact_dir / "digest.json"
        if minutes.exists():
            self.add_document("minutes_latest", minutes.read_text(encoding="utf-8"), {"source": str(minutes)})
        if digest.exists():
            self.add_document("digest_latest", digest.read_text(encoding="utf-8"), {"source": str(digest)})
