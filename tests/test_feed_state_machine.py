from engine_py.feed_quality import (
    FEED_QUALITY_DEGRADED,
    FEED_QUALITY_DOWN,
    FEED_QUALITY_HEALTHY,
    FEED_QUALITY_STALE,
    FeedQualityConfig,
    classify_feed_quality,
)


def test_feed_state_machine_classifies_healthy_degraded_stale_down() -> None:
    cfg = FeedQualityConfig(stale_s=15.0, gap_hard_count_5m=3)

    assert classify_feed_quality(3.0, 0, config=cfg) == FEED_QUALITY_HEALTHY
    assert classify_feed_quality(16.0, 0, config=cfg) == FEED_QUALITY_DEGRADED
    assert classify_feed_quality(5.0, 1, config=cfg) == FEED_QUALITY_DEGRADED
    assert classify_feed_quality(45.0, 0, config=cfg) == FEED_QUALITY_STALE
    assert classify_feed_quality(5.0, 3, config=cfg) == FEED_QUALITY_STALE
    assert classify_feed_quality(1.0, 0, down=True, config=cfg) == FEED_QUALITY_DOWN
