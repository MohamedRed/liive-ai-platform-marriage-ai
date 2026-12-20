"""Automatic, bounded processing-time refresh scheduling.

Late Pub/Sub messages are wakeups for durable Firestore work. Neither the
answer payload nor its event timestamp controls evidence mutation. A user
has one pending timer; later arrivals cannot keep postponing it.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Tuple

import apache_beam as beam
from apache_beam.coders import VarIntCoder
from apache_beam.metrics import Metrics
from apache_beam.transforms.userstate import ReadModifyWriteStateSpec, TimerSpec, TimeDomain, on_timer
from apache_beam.transforms.window import GlobalWindows, TimestampedValue
from apache_beam.utils.timestamp import Timestamp
from google.cloud import firestore

from ..utils.live_refresh_policy import next_deadline_us, valid_interval
from .adaptive_refresh import AnalyzeRefreshTiming
from .live_refresh_store import RefreshStore, snapshot_data
from .live_refresh_worker import LiveRefreshWorker

logger = logging.getLogger(__name__)


def now_us():
    return int(time.time() * 1_000_000)


def retry_delay_seconds(failures):
    return min(300, 5 * 2 ** min(max(failures - 1, 0), 6))


def decode_request(message):
    data = json.loads(message.data.decode("utf-8"))
    user = data.get("user_id")
    kind = data.get("event_type")
    if not isinstance(user, str) or not user.strip() or user.strip() != user or "/" in user or len(user.encode("utf-8")) > 1500 or user in (".", ".."):
        raise ValueError("Invalid refresh user key")
    if kind not in ("qa_answer_updated", "matching_refresh_requested"):
        raise ValueError("Unknown refresh event type")
    attrs = getattr(message, "attributes", None) or {}
    if attrs.get("user_id", user) != user or attrs.get("event_type", kind) != kind:
        raise ValueError("Inconsistent refresh routing")
    if kind == "qa_answer_updated":
        qa = data.get("triggering_qa")
        qid = qa.get("qa_id") if isinstance(qa, dict) else None
        if not isinstance(qid, str) or not qid.strip() or attrs.get("question_id", qid) != qid:
            raise ValueError("Invalid answer routing")
    return user, kind == "matching_refresh_requested"


class DecodeLiveRefreshDoFn(beam.DoFn):
    OUTPUT_ERROR_TAG = "error"

    def process(self, message):
        try:
            yield decode_request(message)
        except (ValueError, AttributeError, TypeError, UnicodeError):
            # Don't reproduce the private payload in the error log/DLQ.
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {
                "operation": "decode_live_refresh", "error_message": "Malformed refresh wakeup",
            })


class PublishLearnedIntervalDoFn(beam.DoFn):
    def __init__(self, project):
        self.project = project

    def setup(self):
        self.store = RefreshStore(firestore.Client(project=self.project))

    def process(self, decision):
        # Automatic application: atomically publish the learned policy.
        # The scheduler reads it on each new pending batch.
        if self.store.publish_policy(decision):
            Metrics.counter("adaptive_refresh_live", "policy_updates").inc()
        yield decision["recommended_interval_seconds"]


class AdaptiveUserRefreshDoFn(beam.DoFn):
    TIMING_TAG = "timing"
    DEADLINE = ReadModifyWriteStateSpec("deadline_us", VarIntCoder())
    FAILURES = ReadModifyWriteStateSpec("failures", VarIntCoder())
    FLUSH = TimerSpec("flush", TimeDomain.REAL_TIME)

    def __init__(self, args):
        self.args = args
        self.started = Metrics.counter("adaptive_refresh_live", "refresh_attempts")
        self.completed = Metrics.counter("adaptive_refresh_live", "completed_refreshes")
        self.failed = Metrics.counter("adaptive_refresh_live", "failed_refreshes")
        self.delay = Metrics.distribution("adaptive_refresh_live", "scheduled_interval_seconds")
        self.duration = Metrics.distribution("adaptive_refresh_live", "refresh_duration_ms")

    def setup(self):
        db = firestore.Client(project=self.args.project)
        self.store = RefreshStore(db, self.args)
        self.worker = LiveRefreshWorker(self.args, db)

    @staticmethod
    def _set_timer(deadline, timer, due_us):
        deadline.write(due_us)
        timer.set(Timestamp(micros=due_us))

    def process(self, element, deadline=beam.DoFn.StateParam(DEADLINE),
                timer=beam.DoFn.TimerParam(FLUSH)):
        user, recovery = element
        if not self.store.wake(user, recovery):
            return
        now = now_us()
        if deadline.read() is None:
            # Firestore read errors fall back to baseline; durable work is
            # already recorded. A missing/stale/unsafe policy cannot stall it.
            try:
                policy = snapshot_data(self.store.policy_ref().get())
                interval = valid_interval(policy, now)
            except Exception:
                interval = valid_interval(None, now)
            self.delay.update(interval)
            self._set_timer(deadline, timer, next_deadline_us(now, interval))
        # Only ordinary verified answer events train the learner. Recovery
        # wakes/retries must not make the estimated activity artificially dense.
        if not recovery and self.store.source(user)["eligible"]:
            yield beam.pvalue.TaggedOutput(
                self.TIMING_TAG, TimestampedValue({"user_id": user}, Timestamp(micros=now))
            )

    @on_timer(FLUSH)
    def on_flush(self, user=beam.DoFn.KeyParam,
                 deadline=beam.DoFn.StateParam(DEADLINE),
                 failures=beam.DoFn.StateParam(FAILURES),
                 timer=beam.DoFn.TimerParam(FLUSH)):
        deadline.clear()
        claim = None
        started = time.monotonic()
        try:
            claim, busy_until = self.store.claim(user)
            if claim is None:
                if busy_until is not None:
                    due = max(now_us() + 1_000_000, int(busy_until.timestamp() * 1_000_000))
                    self._set_timer(deadline, timer, due)
                else:
                    failures.clear()
                return
            self.started.inc()
            result = self.worker.refresh(claim)
            self.completed.inc()
            failures.clear()
            self.duration.update(int((time.monotonic() - started) * 1000))
            yield {"changed": bool(result["changed"])}
        except Exception as exc:
            self.failed.inc()
            count = min((failures.read() or 0) + 1, 7)
            failures.write(count)
            retry = retry_delay_seconds(count)
            if claim is not None:
                try:
                    self.store.release_failed(claim, retry)
                except Exception:
                    # The durable lease expires even if release fails.
                    logger.warning("Adaptive refresh lease release failed")
            # Persist the retry timer before returning. The Firestore recovery
            # job also wakes pending work if this runner/state is replaced.
            self._set_timer(deadline, timer, now_us() + retry * 1_000_000)
            logger.warning("Adaptive refresh deferred; error type=%s", type(exc).__name__)


def build_live_refresh(pcoll, args):
    decoded = (
        pcoll
        | "DecodeAdaptiveWakeups" >> beam.ParDo(DecodeLiveRefreshDoFn()).with_outputs(
            DecodeLiveRefreshDoFn.OUTPUT_ERROR_TAG, main="main"
        )
    )
    scheduled = (
        decoded.main
        | "KeyAdaptiveUsers" >> beam.Map(lambda row: (row[0], row[1])).with_output_types(Tuple[str, bool])
        | "GlobalAdaptiveWakeups" >> beam.WindowInto(GlobalWindows())
        | "RunAdaptiveUserTimers" >> beam.ParDo(AdaptiveUserRefreshDoFn(args)).with_outputs(
            AdaptiveUserRefreshDoFn.TIMING_TAG, main="main"
        )
    )
    (
        scheduled[AdaptiveUserRefreshDoFn.TIMING_TAG]
        | "LearnAutomaticRefreshInterval" >> AnalyzeRefreshTiming()
        | "PublishAutomaticRefreshInterval" >> beam.ParDo(PublishLearnedIntervalDoFn(args.project))
    )
    return scheduled.main, decoded.error
