"""Opt-in shadow analysis; never changes live scheduling or calls external AI."""

from __future__ import annotations

import json
import logging
from typing import Tuple

import apache_beam as beam
from apache_beam.coders import PickleCoder
from apache_beam.metrics import Metrics
from apache_beam.transforms.userstate import ReadModifyWriteStateSpec
from apache_beam.transforms.window import FixedWindows, GlobalWindows

from ..utils.refresh_policy import (
    MINUTE_SECONDS, REPORT_SECONDS, empty_minute, add_minute_event,
    merge_minutes, finish_minute, empty_report, merge_reports,
    add_report, recommend_interval,
)

logger = logging.getLogger(__name__)


def key_timing_event(element, timestamp=beam.DoFn.TimestampParam) -> Tuple[str, int]:
    # The only per-user data used is the transient grouping key and timestamp.
    return str(element["user_id"]), int(timestamp.micros)


class MinuteReplayCombineFn(beam.CombineFn):
    def create_accumulator(self):
        return empty_minute()

    def add_input(self, acc, event_us):
        return add_minute_event(acc, event_us)

    def merge_accumulators(self, accumulators):
        return merge_minutes(accumulators)

    def extract_output(self, acc):
        return finish_minute(acc)


class AggregateTimingCombineFn(beam.CombineFn):
    def create_accumulator(self):
        return empty_report()

    def add_input(self, acc, report):
        return merge_reports((acc, report))

    def merge_accumulators(self, accumulators):
        return merge_reports(accumulators)

    def extract_output(self, acc):
        return acc


def key_shared_report(report, window=beam.DoFn.WindowParam) -> Tuple[str, dict]:
    return "shared-policy", {"end_us": int(window.end.micros), "report": report}


class LearnShadowIntervalDoFn(beam.DoFn):
    """Persist rolling aggregate observations in runner-managed keyed state."""

    REPORT_HISTORY = ReadModifyWriteStateSpec("report_history", PickleCoder())

    def __init__(self, min_events=100, refresh_penalty_seconds=15.0):
        self.min_events = min_events
        self.refresh_penalty_seconds = refresh_penalty_seconds
        self.recommendations = Metrics.distribution(
            "adaptive_refresh_shadow", "recommended_interval_seconds"
        )
        self.samples = Metrics.distribution("adaptive_refresh_shadow", "sample_count")
        self.reports = Metrics.counter("adaptive_refresh_shadow", "reports_evaluated")

    def process(self, element, history=beam.DoFn.StateParam(REPORT_HISTORY)):
        _, observation = element
        reports, changed = add_report(
            history.read() or {}, observation["end_us"], observation["report"]
        )
        if not changed:
            return
        history.write(reports)
        decision = recommend_interval(
            merge_reports(reports.values()),
            min_events=self.min_events,
            refresh_penalty_seconds=self.refresh_penalty_seconds,
        )
        decision["report_end_us"] = max(reports)
        decision["mode"] = "shadow"
        self.recommendations.update(decision["recommended_interval_seconds"])
        self.samples.update(decision["sample_count"])
        self.reports.inc()
        # Aggregate counts/estimates only; never log identities or interview text.
        logger.info("matching_interval_shadow %s", json.dumps(decision, sort_keys=True))
        yield decision


@beam.ptransform_fn
def AnalyzeRefreshTiming(pcoll, min_events=100, refresh_penalty_seconds=15.0):
    """Replay six candidate intervals against the same verified arrival stream."""
    reports = (
        pcoll
        | "TimingKeysOnly" >> beam.Map(key_timing_event).with_output_types(Tuple[str, int])
        | "TimingMinuteWindows" >> beam.WindowInto(FixedWindows(MINUTE_SECONDS), allowed_lateness=0)
        | "ReplayPerUserMinute" >> beam.CombinePerKey(MinuteReplayCombineFn())
        | "DropUserTimingKeys" >> beam.Values()
        | "TimingReportWindows" >> beam.WindowInto(FixedWindows(REPORT_SECONDS), allowed_lateness=0)
        | "AggregateTimingReports" >> beam.CombineGlobally(AggregateTimingCombineFn()).without_defaults()
        | "KeySharedTimingReports" >> beam.Map(key_shared_report).with_output_types(Tuple[str, dict])
    )
    return (
        reports
        | "RollingPolicyStateWindow" >> beam.WindowInto(GlobalWindows())
        | "LearnSharedInterval" >> beam.ParDo(LearnShadowIntervalDoFn(
            min_events=min_events,
            refresh_penalty_seconds=refresh_penalty_seconds,
        ))
    )
