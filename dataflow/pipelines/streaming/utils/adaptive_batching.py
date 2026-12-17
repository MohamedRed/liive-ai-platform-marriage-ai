"""Bounded online batch-size learning from actual request performance.

Each worker/operation learns independently; no speculative extra network
calls are needed. Tail batches do not bias estimates. Failures remain errors:
the existing durable retry path is responsible for retry and idempotency.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass


@dataclass
class Arm:
    observations: int = 0
    seconds_per_item: float = 0.0
    failure_rate: float = 0.0


class AdaptiveBatchSize:
    """Explore safe sizes, then prefer measured throughput with failure penalty.

    The largest arm is a hard request cap. The estimates are rolling EWMAs,
    not a claim of a global optimum. A failed request temporarily lowers the
    cap; the controller never swallows an exception or retries itself.
    """

    def __init__(self, sizes, *, sample_min=3, explore_every=12):
        sizes = tuple(sorted(set(sizes)))
        if not sizes or any(type(size) is not int or size < 1 for size in sizes):
            raise ValueError("Positive integer batch sizes required")
        if sample_min < 1 or explore_every < 1:
            raise ValueError("Positive exploration controls required")
        self.sizes = sizes
        self.arms = {size: Arm() for size in sizes}
        self.sample_min = sample_min
        self.explore_every = explore_every
        self.completed = 0
        self.cap = sizes[-1]
        self.cooldown = 0
        self.exploration_cursor = 0

    def choose(self, remaining):
        if type(remaining) is not int or remaining < 1:
            raise ValueError("Positive remaining work required")
        available = [size for size in self.sizes if size <= self.cap]
        # Avoid extra requests to explore on a short tail.
        if remaining < self.cap:
            return min(remaining, self.cap)
        unsampled = [size for size in available if self.arms[size].observations < self.sample_min]
        if unsampled:
            # Begin at the existing maximum, then compare alternatives.
            return min(unsampled, key=lambda size: (self.arms[size].observations, -size))
        if not self.cooldown and self.completed and self.completed % self.explore_every == 0:
            size = available[self.exploration_cursor % len(available)]
            self.exploration_cursor += 1
            return size
        def loss(size):
            arm = self.arms[size]
            # Prefer throughput but penalize a history of errors.
            return arm.seconds_per_item * (1.0 + 10.0 * arm.failure_rate)
        return min(available, key=lambda size: (loss(size), -size))

    def observe(self, size, seconds, success):
        if type(size) is not int or not 1 <= size <= self.sizes[-1]:
            raise ValueError("Invalid observed batch size")
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Invalid request duration")
        self.completed += 1
        if size in self.arms:
            arm = self.arms[size]
            # A failure is a reliability observation, not a throughput win.
            alpha = 0.25
            arm.failure_rate = ((1 - alpha) * arm.failure_rate
                                + alpha * (0 if success else 1))
            if success:
                measured = max(seconds, 1e-6) / size
                arm.seconds_per_item = (measured if not arm.observations else
                                        (1 - alpha) * arm.seconds_per_item + alpha * measured)
                arm.observations += 1
        if not success:
            self.cap = max((arm for arm in self.sizes if arm < size), default=self.sizes[0])
            self.cooldown = 3
        elif self.cooldown:
            self.cooldown -= 1
            if not self.cooldown:
                self.cap = self.sizes[-1]

    def execute(self, items, request, *, metrics=None):
        """Yield actual request results and batches; never reissue failed work."""
        offset = 0
        while offset < len(items):
            size = self.choose(len(items) - offset)
            batch = items[offset:offset + size]
            start = time.perf_counter()
            try:
                result = request(batch)
            except Exception:
                self.observe(len(batch), time.perf_counter() - start, False)
                if metrics is not None:
                    metrics(len(batch), False)
                raise
            self.observe(len(batch), time.perf_counter() - start, True)
            if metrics is not None:
                metrics(len(batch), True)
            yield batch, result
            offset += len(batch)
