from __future__ import annotations

import asyncio
import types
from typing import Dict, Iterator, List

import pytest

from python.router.agent_loop import AgentLoop, AsyncAgentLoop, AsyncBatchAgentLoop
from python.router.client import Client, LogEvent
from python.router.log_follower import TailMismatch


class DummyStreamResponse:
    def __init__(self, lines: List[str]):
        self.lines = lines
        self.status_code = 200

    def raise_for_status(self) -> None:
        return None

    def iter_lines(self, decode_unicode: bool = False):
        for line in self.lines:
            yield line if decode_unicode else line.encode()

    def __enter__(self) -> "DummyStreamResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:  # type: ignore[override]
        return None


class DummyJsonResponse:
    def __init__(self, payload: dict):
        self.payload = payload
        self.status_code = 200

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self.payload


def test_health():
    c = Client()
    try:
        ok = c.health()
    except Exception:
        pytest.skip("Server not running; health check skipped")
        return
    assert isinstance(ok, bool)


def test_client_observe_batch_falls_back(monkeypatch):
    class DummyResp:
        status_code = 404

        def json(self):
            return {}

        def raise_for_status(self):
            return None

    def fake_post(*args, **kwargs):  # type: ignore[override]
        return DummyResp()

    calls: List[str] = []

    def fake_observe_agent(self, agent_id: str):
        calls.append(agent_id)
        return {"agent_id": agent_id, "tick": 7}

    monkeypatch.setattr("python.router.client.requests.post", fake_post)
    monkeypatch.setattr(Client, "observe_agent", fake_observe_agent, raising=False)

    client = Client(base_url="http://example.com")
    payload = client.observe_batch(["a0", "a1"])
    assert payload["fallback"] is True
    assert set(payload["observations"].keys()) == {"a0", "a1"}
    assert calls == ["a0", "a1"]


def test_client_observe_batch_success(monkeypatch):
    response_payload = {
        "tick": 1,
        "max_batch": 2,
        "observations": {
            "a0": {"ok": True, "observation": {"agent_id": "a0"}},
            "a1": {"ok": False, "error": {"code": "AGENT_NOT_FOUND"}},
        },
    }

    class DummyResp:
        status_code = 200

        def json(self):
            return response_payload

        def raise_for_status(self):
            return None

    def fake_post(*args, **kwargs):  # type: ignore[override]
        return DummyResp()

    monkeypatch.setattr("python.router.client.requests.post", fake_post)
    client = Client(base_url="http://example.com")
    payload = client.observe_batch(["a0", "a1"])
    assert payload == response_payload


def test_stream_logs_and_tail_verification(monkeypatch):
    lines = [
        "id: h1",
        "event: log",
        'data: {"tick":0,"seq":0,"kind":"move.succeeded","actor":"a0","location":{"x":0,"y":0,"z":0},"payload":{"dir":"E"},"hash":"h1"}',
        "",
        "event: keepalive",
        "data: ping",
        "",
        "id: h2",
        "event: log",
        'data: {"tick":0,"seq":1,"kind":"move.succeeded","actor":"a1","location":{"x":1,"y":0,"z":0},"payload":{"dir":"E"},"hash":"h2"}',
        "",
    ]

    def fake_get(url, *_, **__):  # type: ignore[override]
        if url.endswith("/log/stream"):
            return DummyStreamResponse(lines)
        if url.endswith("/log"):
            return DummyJsonResponse(
                {"events": [], "next": None, "proof": {"seed": "0000000000000000", "tail_hash": "h2"}}
            )
        raise AssertionError(f"unexpected URL {url}")

    monkeypatch.setattr("python.router.client.requests.get", fake_get)
    client = Client(base_url="http://example.com")

    events = list(client.stream_logs(max_events=2))
    assert [event.hash for event in events] == ["h1", "h2"]
    assert client.verify_tail("h2")


def test_log_follower_verifies_tail(monkeypatch):
    client = Client(base_url="http://example.com")
    events = [
        LogEvent(tick=0, seq=0, kind="move", payload={}, hash="h1"),
        LogEvent(tick=0, seq=1, kind="move", payload={}, hash="h2"),
    ]

    def fake_stream_logs(self, *, after=None, kinds=None, timeout=10.0, max_events=None) -> Iterator[LogEvent]:
        yield from events

    def fake_verify_tail(self, last_hash, timeout=10.0):
        return last_hash == "h2"

    client.stream_logs = types.MethodType(fake_stream_logs, client)
    client.verify_tail = types.MethodType(fake_verify_tail, client)

    follower = client.log_follower(verify_interval=2)
    hashes = [event.hash for event in follower.drain(2)]
    assert hashes == ["h1", "h2"]


def test_log_follower_detects_tail_mismatch(monkeypatch):
    client = Client(base_url="http://example.com")
    events = [
        LogEvent(tick=0, seq=0, kind="move", payload={}, hash="h1"),
    ]

    def fake_stream_logs(self, *, after=None, kinds=None, timeout=10.0, max_events=None) -> Iterator[LogEvent]:
        yield from events

    def fake_verify_tail(_self, last_hash, timeout=10.0):
        return False

    client.stream_logs = types.MethodType(fake_stream_logs, client)
    client.verify_tail = types.MethodType(fake_verify_tail, client)

    follower = client.log_follower(verify_interval=1)
    with pytest.raises(TailMismatch):
        follower.drain(1)


def test_agent_loop_step_handles_logs():
    events = [
        LogEvent(tick=0, seq=0, kind="move.succeeded", payload={}, hash="h1"),
        LogEvent(tick=0, seq=1, kind="move.succeeded", payload={}, hash="h2"),
    ]

    class StubFollower:
        def __init__(self):
            self.calls = 0

        def drain(self, limit: int) -> List[LogEvent]:
            self.calls += 1
            return events[:limit]

    class StubClient(Client):
        def __init__(self):
            super().__init__("http://example.com")
            self._observations = [{"agent_id": "agent-0"}]
            self._tick = 0
            self.actions = []

        def observe(self):
            return dict(self._observations[-1])

        def act(self, agent_id: str, action: dict):
            self.actions.append((agent_id, action))
            return {"ok": True}

        def tick(self):
            self._tick += 1
            return self._tick

    client = StubClient()
    follower = StubFollower()
    captured = []

    loop = AgentLoop(
        client,
        agent_id="agent-0",
        policy=lambda obs: {"type": "MOVE", "dir": "E", "steps": 1},
        log_handler=captured.append,
        follower_factory=lambda after: follower,
        max_log_events=4,
    )

    result = loop.step()
    assert result.tick == 1
    assert follower.calls == 1
    assert client.actions[-1][1]["dir"] == "E"
    assert captured == events
    assert result.events == events


def test_async_agent_loop_step_handles_logs():
    events = [
        LogEvent(tick=0, seq=0, kind="move.succeeded", payload={}, hash="h1"),
    ]

    class StubFollower:
        def drain(self, limit: int) -> List[LogEvent]:
            return events[:limit]

    class StubClient(Client):
        def __init__(self):
            super().__init__("http://example.com")
            self._tick = 0

        def observe(self):
            return {"agent_id": "agent-0"}

        def act(self, agent_id: str, action: dict):
            return {"ok": True}

        def tick(self):
            self._tick += 1
            return self._tick

    async def policy(_: Dict[str, object]):
        return {"type": "MOVE", "dir": "N", "steps": 1}

    handler_calls: List[str] = []

    async def handler(event: LogEvent):
        handler_calls.append(event.hash)

    loop = AsyncAgentLoop(
        StubClient(),
        agent_id="agent-0",
        policy=policy,
        log_handler=handler,
        follower_factory=lambda after: StubFollower(),
        max_log_events=3,
    )

    async def runner():
        result = await loop.step()
        assert result.tick == 1
        assert handler_calls == ["h1"]

    asyncio.run(runner())


def test_async_batch_agent_loop_handles_logs():
    events = [
        LogEvent(tick=0, seq=0, kind="move.succeeded", payload={}, hash="h1", actor="agent-0"),
        LogEvent(tick=0, seq=1, kind="move.blocked", payload={}, hash="h2", actor="agent-1"),
        LogEvent(tick=0, seq=2, kind="tick.end", payload={}, hash="h3"),
    ]

    class StubFollower:
        def drain(self, limit: int) -> List[LogEvent]:
            return events[:limit]

    class StubClient(Client):
        def __init__(self):
            super().__init__("http://example.com")
            self._tick = 0

        def observe_batch(self, agent_ids, *, include_world=False, timeout=5.0):
            return {
                "tick": self._tick,
                "max_batch": len(agent_ids),
                "observations": {
                    aid: {"ok": True, "observation": {"agent_id": aid}}
                    for aid in agent_ids
                },
            }

        def act(self, agent_id: str, action: dict):
            return {"ok": True}

        def tick(self):
            self._tick += 1
            return self._tick

    async def policy(observations: Dict[str, Dict[str, object]]):
        return {
            aid: {"type": "MOVE", "dir": "E", "steps": 1}
            for aid in observations
        }

    calls: List[tuple[str | None, List[str]]] = []

    async def handler(agent_id: str | None, evs: List[LogEvent]):
        calls.append((agent_id, [e.hash for e in evs]))

    loop = AsyncBatchAgentLoop(
        StubClient(),
        agent_ids=["agent-0", "agent-1"],
        policy=policy,
        log_handler=handler,
        follower_factory=lambda after: StubFollower(),
        max_log_events=10,
    )

    result = asyncio.run(loop.step())
    assert result.tick == 1
    assert result.actions.keys() == {"agent-0", "agent-1"}
    assert any(agent_id == "agent-0" for agent_id, _ in calls)
