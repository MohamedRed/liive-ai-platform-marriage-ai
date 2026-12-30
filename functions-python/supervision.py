"""In-memory supervision for four independent rooms. No media storage."""
import time


class PresenceGate:
    """No forwarding before all four active seats, or after any interruption."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.ends_at = clock() + 15 * 60
        self.valid_until = 0
        self.ready = False
        self.closed = False

    def stop(self, *_):
        self.closed = True

    def renew(self, started_at):
        now = self.clock()
        if (self.closed or started_at > now or now >= self.ends_at or
                now >= started_at + 5 or (self.valid_until and now >= self.valid_until)):
            self.stop()
            return
        self.valid_until = min(self.ends_at, started_at + 5)

    def allow(self, active_slots):
        now = self.clock()
        if self.closed or now >= self.ends_at or (self.valid_until and now >= self.valid_until):
            self.stop()
            return False
        if sorted(active_slots) != [0, 1, 2, 3] or not self.valid_until:
            if self.ready:
                self.stop()
            return False
        self.ready = True
        return True
