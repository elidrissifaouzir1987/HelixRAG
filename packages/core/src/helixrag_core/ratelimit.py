"""Limiteur fenêtre glissante en mémoire (FR-013, R5).

Suffisant en mono-instance labo ; l'interface reste triviale à rebrancher sur
Redis quand on scalera.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque

from helixrag_core.errors import RateLimitedError


class SlidingWindowLimiter:
    def __init__(self, max_events: int, window_seconds: float) -> None:
        self.max_events = max_events
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        """Enregistre une tentative ; lève RateLimitedError au-delà du plafond."""
        now = time.monotonic()
        events = self._events[key]
        cutoff = now - self.window_seconds
        while events and events[0] <= cutoff:
            events.popleft()
        if len(events) >= self.max_events:
            raise RateLimitedError()
        events.append(now)

    def reset(self) -> None:
        self._events.clear()
