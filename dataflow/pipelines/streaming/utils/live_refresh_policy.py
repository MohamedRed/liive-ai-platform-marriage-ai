"""Hard runtime constraints for automatic application of a learned interval."""

from __future__ import annotations

import math

BASELINE_SECONDS = 15
ALLOWED_SECONDS = (2, 5, 10, 15, 30)
MIN_SAMPLES = 100
MAX_REPORT_AGE_SECONDS = 1800


def valid_interval(policy, now_us):
    """Reject stale, untrusted, under-sampled or out-of-bound recommendations."""
    if not isinstance(policy, dict):
        return BASELINE_SECONDS
    interval = policy.get("recommended_interval_seconds")
    report_end = policy.get("report_end_us")
    samples = policy.get("sample_count")
    improvement = policy.get("estimated_relative_improvement", 0)
    if (
        type(interval) is not int or interval not in ALLOWED_SECONDS
        or type(report_end) is not int or not 0 <= now_us - report_end <= MAX_REPORT_AGE_SECONDS * 1_000_000
        or type(samples) is not int or samples < MIN_SAMPLES
        or isinstance(improvement, bool) or not isinstance(improvement, (float, int))
        or not math.isfinite(improvement)
        or (interval != BASELINE_SECONDS and improvement < 0.05)
    ):
        return BASELINE_SECONDS
    return interval


def next_deadline_us(now_us, interval, pending_deadline=None):
    """Align to the selected interval; additional arrivals never extend a wait."""
    if pending_deadline is not None:
        return pending_deadline
    if type(interval) is not int or interval not in ALLOWED_SECONDS:
        interval = BASELINE_SECONDS
    width = interval * 1_000_000
    return (now_us // width + 1) * width
