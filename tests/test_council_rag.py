from engine_py.council.council import CouncilEngine
from engine_py.council.rag_store import RAGStore


def test_rag_query_hits(tmp_path) -> None:
    store = RAGStore(tmp_path / "rag1")
    store.add_document("d1", "risk drawdown and operations")
    hits = store.query("risk operations")
    assert hits


def test_council_emits_events(tmp_path) -> None:
    store = RAGStore(tmp_path / "rag2")
    store.add_document("d2", "risk drawdown operations")
    council = CouncilEngine()
    events, minutes, decision = council.daily_meeting(step=10, moodix_score=0.4, rag_store=store)
    assert len(events) == 2
    assert "COUNCIL_MEETING" in {evt["type"] for evt in events}
    assert "Council Minutes" in minutes
    assert decision.confidence > 0
