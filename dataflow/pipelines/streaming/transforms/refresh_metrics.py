"""Content-free timing and count metrics for matching refreshes."""

from __future__ import annotations

import time

import apache_beam as beam
from apache_beam.metrics import Metrics

from .refresh_write import REFRESH_WINDOW_FIELD


class ObserveRefreshDoFn(beam.DoFn):
    """Pass through records while counting work and timestamp age.

    At ingress the Beam timestamp is the Pub/Sub publish time. After grouping
    it is a window-derived timestamp, not an individual answer timestamp.
    These are infrastructure metrics, not user-facing latency measurements.
    """
    def __init__(self, stage):
        self.count = Metrics.counter("matching_refresh", stage + "_count")
        self.age = Metrics.distribution("matching_refresh", stage + "_timestamp_age_ms")

    def process(self, element, timestamp=beam.DoFn.TimestampParam):
        self.count.inc()
        self.age.update(max(0, int((time.time() - float(timestamp)) * 1000)))
        yield element


class StampRefreshWindowDoFn(beam.DoFn):
    """Attach the closing boundary as a monotonic final-refresh ordering token."""
    def process(self, element, window=beam.DoFn.WindowParam):
        yield {**element, REFRESH_WINDOW_FIELD: int(window.end.micros)}
