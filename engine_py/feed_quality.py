from __future__ import annotations

from dataclasses import dataclass

FEED_QUALITY_HEALTHY = "HEALTHY"
FEED_QUALITY_DEGRADED = "DEGRADED"
FEED_QUALITY_STALE = "STALE"
FEED_QUALITY_DOWN = "DOWN"

FEED_QUALITY_ORDER = {
    FEED_QUALITY_HEALTHY: 0,
    FEED_QUALITY_DEGRADED: 1,
    FEED_QUALITY_STALE: 2,
    FEED_QUALITY_DOWN: 3,
}


@dataclass(frozen=True)
class FeedQualityConfig:
    stale_s: float = 15.0
    gap_hard_count_5m: int = 3

    @property
    def hard_stale_s(self) -> float:
        return max(0.0, 3.0 * self.stale_s)


def classify_feed_quality(
    staleness_s: float | None,
    gaps_detected_5m: int,
    *,
    down: bool = False,
    config: FeedQualityConfig | None = None,
) -> str:
    cfg = config or FeedQualityConfig()
    if down:
        return FEED_QUALITY_DOWN
    if staleness_s is None:
        return FEED_QUALITY_STALE
    if staleness_s >= cfg.hard_stale_s or gaps_detected_5m >= cfg.gap_hard_count_5m:
        return FEED_QUALITY_STALE
    if staleness_s > cfg.stale_s or gaps_detected_5m > 0:
        return FEED_QUALITY_DEGRADED
    return FEED_QUALITY_HEALTHY


def worse_feed_quality(left: str, right: str) -> str:
    left_rank = FEED_QUALITY_ORDER.get(left, FEED_QUALITY_ORDER[FEED_QUALITY_DOWN])
    right_rank = FEED_QUALITY_ORDER.get(right, FEED_QUALITY_ORDER[FEED_QUALITY_DOWN])
    return left if left_rank >= right_rank else right
