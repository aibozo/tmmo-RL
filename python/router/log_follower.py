from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterator, Sequence

from .client import Client, LogEvent


class TailMismatch(RuntimeError):
    """Raised when the server tail hash diverges from the follower cursor."""


@dataclass
class LogFollower:
    client: Client
    after: str | None = None
    kinds: Sequence[str] | None = None
    timeout: float = 10.0
    verify_interval: int = 50
    _seen: int = field(default=0, init=False)

    def follow(self) -> Iterator[LogEvent]:
        kwargs: dict[str, object] = {"after": self.after, "timeout": self.timeout}
        if self.kinds:
            kwargs["kinds"] = list(self.kinds)
        for event in self.client.stream_logs(**kwargs):
            self.after = event.hash
            self._seen += 1
            yield event
            if self.verify_interval and self._seen % self.verify_interval == 0:
                if not self.client.verify_tail(self.after, timeout=self.timeout):
                    raise TailMismatch(f"tail hash diverged after {self.after}")

    def run(self, handler: Callable[[LogEvent], None]) -> None:
        for event in self.follow():
            handler(event)

    def drain(self, limit: int) -> list[LogEvent]:
        events: list[LogEvent] = []
        kwargs: dict[str, object] = {"after": self.after, "timeout": self.timeout, "max_events": limit}
        if self.kinds:
            kwargs["kinds"] = list(self.kinds)
        for event in self.client.stream_logs(**kwargs):
            self.after = event.hash
            self._seen += 1
            events.append(event)
            if self.verify_interval and self._seen % self.verify_interval == 0:
                if not self.client.verify_tail(self.after, timeout=self.timeout):
                    raise TailMismatch(f"tail hash diverged after {self.after}")
        return events
