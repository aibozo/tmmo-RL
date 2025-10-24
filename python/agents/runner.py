from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Dict, List, Mapping, Optional

from python.router.agent_loop import AsyncBatchAgentLoop, BatchLoopResult
from python.router.client import Client

from .base import AgentPolicy, AgentProfile


LoopFactory = Callable[..., AsyncBatchAgentLoop]


class MultiAgentController:
    def __init__(
        self,
        client: Client,
        policies: Mapping[str, AgentPolicy],
        *,
        log_kinds: Optional[List[str]] = None,
        verify_interval: int = 50,
        timeout: float = 10.0,
        loop_factory: Optional[LoopFactory] = None,
    ) -> None:
        self.policies = dict(policies)
        self._adapter = _PolicyAdapter(self.policies)
        factory = loop_factory or AsyncBatchAgentLoop
        self.loop = factory(
            client,
            agent_ids=list(self.policies.keys()),
            policy=self._adapter.batch_decide,
            log_kinds=log_kinds,
            verify_interval=verify_interval,
            timeout=timeout,
        )

    async def step(self) -> BatchLoopResult:
        return await self.loop.step()


class _PolicyAdapter:
    def __init__(self, policies: Mapping[str, AgentPolicy]):
        self.policies = policies

    async def batch_decide(self, observations: Dict[str, Dict[str, object]]) -> Mapping[str, Mapping[str, object]]:
        actions: Dict[str, Mapping[str, object]] = {}
        for agent_id, obs in observations.items():
            policy = self.policies.get(agent_id)
            if policy is None:
                continue
            actions[agent_id] = policy.decide(obs)
        return actions
