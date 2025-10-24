from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Mapping, Optional, Sequence

from .client import Client, LogEvent


@dataclass
class LoopResult:
    tick: int
    observation: Dict[str, object]
    action: Dict[str, object]
    events: List[LogEvent]


class AgentLoop:
    """Simple synchronous loop that ties observations, policy actions, and log streaming together."""

    def __init__(
        self,
        client: Client,
        agent_id: str,
        policy: Callable[[Dict[str, object]], Mapping[str, object] | "ActionLike"],
        *,
        log_kinds: Optional[List[str]] = None,
        log_handler: Optional[Callable[[LogEvent], None]] = None,
        verify_interval: int = 50,
        timeout: float = 10.0,
        follower_factory: Optional[
            Callable[[str | None], "FollowerLike"]
        ] = None,
        max_log_events: int = 32,
    ) -> None:
        self.client = client
        self.agent_id = agent_id
        self.policy = policy
        self.log_handler = log_handler
        self.max_log_events = max_log_events
        self._timeout = timeout
        self._log_kinds = log_kinds
        self._verify_interval = verify_interval
        self._follower = (
            follower_factory(after=None)
            if follower_factory is not None
            else client.log_follower(
                after=None,
                kinds=log_kinds,
                timeout=timeout,
                verify_interval=verify_interval,
            )
        )

    def step(self) -> LoopResult:
        observation = self.client.observe()
        action_payload = self._prepare_action(self.policy(observation))
        self.client.act(self.agent_id, action_payload)
        tick = self.client.tick()
        events = self._drain_events()
        if self.log_handler:
            for event in events:
                self.log_handler(event)
        return LoopResult(
            tick=tick,
            observation=observation,
            action=action_payload,
            events=events,
        )


    def _drain_events(self) -> List[LogEvent]:
        follower = self._follower
        if hasattr(follower, "drain"):
            return list(follower.drain(self.max_log_events))
        events = []
        for idx, event in enumerate(follower.follow()):  # type: ignore[attr-defined]
            events.append(event)
            if idx + 1 >= self.max_log_events:
                break
        return events

    @staticmethod
    def _prepare_action(action: Mapping[str, object] | "ActionLike") -> Dict[str, object]:
        if hasattr(action, "model_dump"):
            return dict(action.model_dump(by_alias=True))
        if isinstance(action, Mapping):
            return dict(action)
        raise TypeError("policy must return a mapping or pydantic model with model_dump()")

    @staticmethod
    async def _maybe_await(fn: Callable[[LogEvent], Any], event: LogEvent) -> None:
        result = fn(event)
        if asyncio.iscoroutine(result):
            await result


AsyncPolicy = Callable[[Dict[str, object]], Awaitable[Mapping[str, object] | "ActionLike"]]
AsyncLogHandler = Callable[[LogEvent], Awaitable[None] | None]


class AsyncAgentLoop:
    def __init__(
        self,
        client: Client,
        agent_id: str,
        policy: AsyncPolicy,
        *,
        log_kinds: Optional[List[str]] = None,
        log_handler: Optional[AsyncLogHandler] = None,
        verify_interval: int = 50,
        timeout: float = 10.0,
        follower_factory: Optional[Callable[[str | None], "FollowerLike"]] = None,
        max_log_events: int = 32,
    ) -> None:
        self.client = client
        self.agent_id = agent_id
        self.policy = policy
        self.log_handler = log_handler
        self.max_log_events = max_log_events
        self._timeout = timeout
        self._verify_interval = verify_interval
        self._follower = (
            follower_factory(after=None)
            if follower_factory is not None
            else client.log_follower(
                after=None,
                kinds=log_kinds,
                timeout=timeout,
                verify_interval=verify_interval,
            )
        )

    async def step(self) -> LoopResult:
        observation = await asyncio.to_thread(self.client.observe)
        action_raw = await self.policy(observation)
        action_payload = AgentLoop._prepare_action(action_raw)
        await asyncio.to_thread(self.client.act, self.agent_id, action_payload)
        tick = await asyncio.to_thread(self.client.tick)
        events = await asyncio.to_thread(self._follower.drain, self.max_log_events)
        if self.log_handler:
            for event in events:
                await AgentLoop._maybe_await(self.log_handler, event)
        return LoopResult(
            tick=tick,
            observation=observation,
            action=action_payload,
            events=events,
        )


BatchPolicy = Callable[[Dict[str, Dict[str, object]]], Awaitable[Mapping[str, Mapping[str, object] | "ActionLike"]]]
BatchLogHandler = Callable[[str | None, List[LogEvent]], Awaitable[None] | None]


@dataclass
class BatchLoopResult:
    tick: int
    observations: Dict[str, Dict[str, object]]
    actions: Dict[str, Dict[str, object]]
    events_by_agent: Dict[str | None, List[LogEvent]]


class AsyncBatchAgentLoop:
    def __init__(
        self,
        client: Client,
        agent_ids: Sequence[str],
        policy: BatchPolicy,
        *,
        log_kinds: Optional[List[str]] = None,
        log_handler: Optional[BatchLogHandler] = None,
        verify_interval: int = 50,
        timeout: float = 10.0,
        follower_factory: Optional[Callable[[str | None], "FollowerLike"]] = None,
        max_log_events: int = 128,
        include_world: bool = False,
    ) -> None:
        self.client = client
        self.agent_ids = list(agent_ids)
        self.policy = policy
        self.log_handler = log_handler
        self.max_log_events = max_log_events
        self._timeout = timeout
        self._include_world = include_world
        self._follower = (
            follower_factory(after=None)
            if follower_factory is not None
            else client.log_follower(
                after=None,
                kinds=log_kinds,
                timeout=timeout,
                verify_interval=verify_interval,
            )
        )

    async def step(self) -> BatchLoopResult:
        batch = await asyncio.to_thread(
            self.client.observe_batch,
            self.agent_ids,
            include_world=self._include_world,
            timeout=self._timeout,
        )
        obs_entries = batch.get("observations", {})
        obs_map: Dict[str, Dict[str, object]] = {}
        missing: list[str] = []
        for aid in self.agent_ids:
            entry = obs_entries.get(aid)
            if entry is None:
                missing.append(f"{aid}:missing")
                continue
            if not entry.get("ok", False):
                missing.append(f"{aid}:{entry.get('error')}")
                continue
            obs_map[aid] = entry["observation"]
        if missing:
            raise RuntimeError(f"observe_batch missing agents: {', '.join(missing)}")

        actions_raw = await self.policy(obs_map)
        action_map: Dict[str, Dict[str, object]] = {}
        for aid, raw in actions_raw.items():
            action_map[aid] = AgentLoop._prepare_action(raw)

        await asyncio.gather(
            *[
                asyncio.to_thread(self.client.act, aid, action_map[aid])
                for aid in action_map
            ]
        )

        tick = await asyncio.to_thread(self.client.tick)
        events = await asyncio.to_thread(self._follower.drain, self.max_log_events)
        grouped: Dict[str | None, List[LogEvent]] = {aid: [] for aid in self.agent_ids}
        grouped[None] = []
        for event in events:
            key = event.actor if event.actor in grouped else None
            grouped.setdefault(key, []).append(event)

        if self.log_handler:
            for key, evs in grouped.items():
                if evs:
                    await AsyncBatchAgentLoop._maybe_await_batch(self.log_handler, key, evs)

        return BatchLoopResult(
            tick=tick,
            observations=obs_map,
            actions=action_map,
            events_by_agent=grouped,
        )

    @staticmethod
    async def _maybe_await_batch(fn: BatchLogHandler, agent_id: str | None, events: List[LogEvent]) -> None:
        result = fn(agent_id, events)
        if asyncio.iscoroutine(result):
            await result


class FollowerLike:
    def drain(self, limit: int) -> List[LogEvent]:
        raise NotImplementedError

    def follow(self):
        raise NotImplementedError


class ActionLike:
    def model_dump(self, *, by_alias: bool) -> Mapping[str, object]:
        raise NotImplementedError
