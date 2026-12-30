"""Bounded, content-free counterfactual learning for refresh intervals.

These estimates compare FIXED event-time windows, not actual API spend,
watermark lag, matchmaking success, or user-facing latency. All arms divide
a minute, so occupancy can be combined with a small bit mask per user/minute.
"""

from __future__ import annotations

INTERVALS = (2, 5, 10, 15, 30, 60)
REFERENCE_INTERVAL = 15
MINUTE_SECONDS = 60
REPORT_SECONDS = 900
HISTORY_SECONDS = 24 * 3600
MICROS = 1_000_000


def empty_minute():
    return {
        "events": 0,
        "arms": {i: {"mask": 0, "wait_us": 0, "max_wait_us": 0} for i in INTERVALS},
    }


def add_minute_event(acc, event_us):
    """Accumulate one timestamp; caller guarantees a common aligned minute."""
    acc["events"] += 1
    for interval in INTERVALS:
        arm = acc["arms"][interval]
        width = interval * MICROS
        bucket = (event_us % (MINUTE_SECONDS * MICROS)) // width
        wait = width - event_us % width
        arm["mask"] |= 1 << bucket
        arm["wait_us"] += wait
        arm["max_wait_us"] = max(arm["max_wait_us"], wait)
    return acc


def merge_minutes(accumulators):
    merged = empty_minute()
    for acc in accumulators:
        merged["events"] += acc["events"]
        for interval in INTERVALS:
            arm, incoming = merged["arms"][interval], acc["arms"][interval]
            arm["mask"] |= incoming["mask"]
            arm["wait_us"] += incoming["wait_us"]
            arm["max_wait_us"] = max(arm["max_wait_us"], incoming["max_wait_us"])
    return merged


def finish_minute(acc):
    """Discard occupancy and user keys before aggregating across users."""
    return {
        "events": acc["events"],
        "arms": {
            i: {
                "refreshes": arm["mask"].bit_count(),
                "wait_us": arm["wait_us"],
                "max_wait_us": arm["max_wait_us"],
            }
            for i, arm in acc["arms"].items()
        },
    }


def empty_report():
    return {
        "events": 0,
        "arms": {
            i: {"refreshes": 0, "wait_us": 0, "max_wait_us": 0} for i in INTERVALS
        },
    }


def merge_reports(reports):
    merged = empty_report()
    for report in reports:
        merged["events"] += report["events"]
        for interval in INTERVALS:
            arm, incoming = merged["arms"][interval], report["arms"][interval]
            arm["refreshes"] += incoming["refreshes"]
            arm["wait_us"] += incoming["wait_us"]
            arm["max_wait_us"] = max(arm["max_wait_us"], incoming["max_wait_us"])
    return merged


def add_report(history, end_us, report):
    """Keep at most 24 hours of unique aligned report windows; ignore retries."""
    history = dict(history)
    latest_end = max([end_us, *history.keys()])
    cutoff = latest_end - HISTORY_SECONDS * MICROS
    if end_us <= cutoff or end_us in history:
        return history, False
    history[end_us] = report
    return {k: v for k, v in history.items() if k > cutoff}, True


def recommend_interval(
    report, *, min_events=100, refresh_penalty_seconds=15.0,
    max_queue_wait_seconds=30, min_improvement=0.05,
):
    """Learn a shared recommendation; conservative baseline until enough data.

    Proxy loss per observed update = (estimated queue wait in seconds +
    penalty * number of occupied refresh windows) / observed updates.
    The penalty is a configurable modelling assumption, not measured dollars.
    Max queue wait refers to fixed-window delay only, not completion latency.
    """
    if min_events < 1 or refresh_penalty_seconds < 0 or max_queue_wait_seconds < REFERENCE_INTERVAL:
        raise ValueError("Invalid refresh-policy bounds")
    if not 0 <= min_improvement < 1:
        raise ValueError("min_improvement must be in [0, 1)")
    events = report["events"]
    if events < min_events:
        return {
            "recommended_interval_seconds": REFERENCE_INTERVAL,
            "sample_count": events,
            "reason": "insufficient_samples",
            "arms": {},
        }

    arms = {}
    for interval, arm in report["arms"].items():
        queue_wait = arm["wait_us"] / MICROS
        worst_wait = arm["max_wait_us"] / MICROS
        arms[interval] = {
            "estimated_refreshes": arm["refreshes"],
            "mean_queue_wait_seconds": queue_wait / events,
            "max_queue_wait_seconds": worst_wait,
            "loss": (queue_wait + refresh_penalty_seconds * arm["refreshes"]) / events,
            "eligible": worst_wait <= max_queue_wait_seconds,
        }
    eligible = [interval for interval in INTERVALS if arms[interval]["eligible"]]
    best = min(eligible, key=lambda interval: (arms[interval]["loss"], interval))
    baseline_loss = arms[REFERENCE_INTERVAL]["loss"]
    improvement = (
        (baseline_loss - arms[best]["loss"]) / baseline_loss if baseline_loss else 0.0
    )
    recommended = best if improvement >= min_improvement else REFERENCE_INTERVAL
    return {
        "recommended_interval_seconds": recommended,
        "sample_count": events,
        "reason": "learned_from_observations" if recommended != REFERENCE_INTERVAL else "retain_baseline",
        "estimated_relative_improvement": improvement,
        "arms": arms,
    }
