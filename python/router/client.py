from __future__ import annotations

from typing import Any, Dict, Iterable, Iterator, Optional

import requests
from pydantic import BaseModel, Field


class Action(BaseModel):
    type: str
    dir: str | None = None
    steps: int | None = None
    resource: str | None = None
    qty: int | None = None
    tool: str | None = None
    item: str | None = None
    building: str | None = None
    x: int | None = None
    y: int | None = None
    give: list[tuple[str, int]] | None = None
    take: list[tuple[str, int]] | None = None
    with_: str | None = Field(None, alias="with")
    to: str | None = None
    msg: str | None = None


class EventLocation(BaseModel):
    x: int
    y: int
    z: int


class LogEvent(BaseModel):
    tick: int
    seq: int
    kind: str
    actor: str | None = None
    target: str | None = None
    location: EventLocation | None = None
    payload: Dict[str, Any]
    hash: str


class LogProof(BaseModel):
    seed: str
    tail_hash: str


class LogPage(BaseModel):
    events: list[LogEvent]
    next: str | None = None
    proof: LogProof


class Client:
    def __init__(self, base_url: str = "http://localhost:8080"):
        self.base_url = base_url.rstrip("/")

    def health(self) -> bool:
        return requests.get(f"{self.base_url}/health", timeout=5).json().get("ok", False)

    def observe(self) -> Dict[str, Any]:
        return requests.get(f"{self.base_url}/observe", timeout=5).json()

    def act(self, agent_id: str, action: Dict[str, Any]) -> Dict[str, Any]:
        payload = {"agent_id": agent_id, "action": action}
        return requests.post(f"{self.base_url}/act", json=payload, timeout=5).json()

    def tick(self) -> int:
        return requests.post(f"{self.base_url}/tick", timeout=5).json()["tick"]

    def observe_agent(self, agent_id: str) -> Dict[str, Any]:
        resp = requests.get(
            f"{self.base_url}/observe",
            params={"agent_id": agent_id},
            timeout=5,
        )
        resp.raise_for_status()
        return resp.json()

    def observe_batch(
        self,
        agent_ids: Iterable[str],
        *,
        include_world: bool = False,
        timeout: float = 5.0,
    ) -> Dict[str, Any]:
        ids = list(agent_ids)
        if not ids:
            raise ValueError("agent_ids must be non-empty")
        if len(dict.fromkeys(ids)) != len(ids):
            raise ValueError("agent_ids must be unique")

        payload: Dict[str, Any] = {"agent_ids": ids}
        if include_world:
            payload["include_world"] = True

        url = f"{self.base_url}/observe_batch"
        resp = requests.post(url, json=payload, timeout=timeout)
        if resp.status_code in (404, 405, 501):
            return self._observe_batch_fallback(ids, include_world=include_world)

        data = resp.json()
        if data.get("error") == "UNIMPLEMENTED":
            return self._observe_batch_fallback(ids, include_world=include_world)

        resp.raise_for_status()
        return data

    def spawn_agent(self, name: str | None = None) -> str:
        payload: Dict[str, Any] = {"name": name} if name is not None else {}
        resp = requests.post(
            f"{self.base_url}/spawn",
            json=payload,
            timeout=5,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["agent_id"]

    def fetch_log(
        self,
        after: str | None = None,
        limit: int | None = None,
        kinds: list[str] | None = None,
        timeout: float = 10.0,
    ) -> LogPage:
        params: Dict[str, Any] = {}
        if after is not None:
            params["after"] = after
        if limit is not None:
            params["limit"] = limit
        if kinds:
            params["kind"] = ",".join(kinds)
        resp = requests.get(
            f"{self.base_url}/log",
            params=params,
            timeout=timeout,
        )
        resp.raise_for_status()
        return LogPage.model_validate(resp.json())

    def stream_logs(
        self,
        *,
        after: str | None = None,
        kinds: list[str] | None = None,
        timeout: float = 10.0,
        max_events: int | None = None,
    ) -> Iterator[LogEvent]:
        params: Dict[str, Any] = {}
        if after is not None:
            params["after"] = after
        if kinds:
            params["kind"] = ",".join(kinds)
        url = f"{self.base_url}/log/stream"
        count = 0
        with requests.get(url, params=params, stream=True, timeout=timeout) as resp:
            resp.raise_for_status()
            for event_type, payload in _iter_sse(resp.iter_lines(decode_unicode=True)):
                if event_type != "log":
                    continue
                event = LogEvent.model_validate_json(payload)
                yield event
                count += 1
                if max_events is not None and count >= max_events:
                    return

    def verify_tail(self, last_hash: str, timeout: float = 10.0) -> bool:
        page = self.fetch_log(after=last_hash, limit=1, timeout=timeout)
        return page.proof.tail_hash == last_hash

    def log_follower(
        self,
        *,
        after: str | None = None,
        kinds: list[str] | None = None,
        timeout: float = 10.0,
        verify_interval: int = 50,
    ) -> "LogFollower":
        from .log_follower import LogFollower

        return LogFollower(
            client=self,
            after=after,
            kinds=kinds,
            timeout=timeout,
            verify_interval=verify_interval,
        )

    def _observe_batch_fallback(
        self,
        agent_ids: list[str],
        *,
        include_world: bool,
    ) -> Dict[str, Any]:
        observations: Dict[str, Dict[str, Any]] = {}
        tick: int | None = None
        for agent_id in agent_ids:
            try:
                obs = self.observe_agent(agent_id)
                observations[agent_id] = {"ok": True, "observation": obs}
                obs_tick = obs.get("tick")
                if isinstance(obs_tick, int):
                    tick = obs_tick if tick is None else max(tick, obs_tick)
            except requests.HTTPError as exc:
                observations[agent_id] = {
                    "ok": False,
                    "error": {"code": "HTTP_ERROR", "message": str(exc)},
                }
        payload: Dict[str, Any] = {
            "tick": tick,
            "max_batch": len(agent_ids),
            "observations": observations,
            "fallback": True,
        }
        if include_world:
            payload["world_delta"] = None
        return payload


def _iter_sse(lines: Iterable[str]) -> Iterator[tuple[str | None, str]]:
    event: Optional[str] = None
    data: list[str] = []
    for raw in lines:
        if raw is None:
            continue
        line = raw.rstrip("\r\n")
        if not line:
            if event and data:
                yield event, "\n".join(data)
            event = None
            data = []
            continue
        if line.startswith(":"):
            continue
        if line.startswith("event:"):
            event = line[len("event:") :].strip()
        elif line.startswith("data:"):
            data.append(line[len("data:") :].strip())
        # ignore id, retry, etc.
