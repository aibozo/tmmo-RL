from __future__ import annotations

import asyncio

from python.router.agent_loop import BatchLoopResult

from python.agents.base import AgentProfile
from python.agents.policies import ForagerPolicy
from python.agents.runner import MultiAgentController


class FakeLoop:
    def __init__(self, _client, agent_ids, policy, **_kwargs):
        self.agent_ids = agent_ids
        self.policy = policy
        self.calls = 0

    async def step(self) -> BatchLoopResult:
        self.calls += 1
        observations = {aid: {"agent_id": aid, "inventory": []} for aid in self.agent_ids}
        actions = await self.policy(observations)
        return BatchLoopResult(
            tick=self.calls,
            observations=observations,
            actions=actions,
            events_by_agent={None: []},
        )


class DummyClient:
    pass


def test_multi_agent_controller_batches_policies():
    profile_a = AgentProfile(agent_id="A0")
    profile_b = AgentProfile(agent_id="A1")
    policies = {
        "A0": ForagerPolicy(profile_a),
        "A1": ForagerPolicy(profile_b),
    }

    controller = MultiAgentController(
        DummyClient(),
        policies,
        loop_factory=FakeLoop,
    )

    result = asyncio.run(controller.step())
    assert set(result.actions.keys()) == {"A0", "A1"}
    assert result.tick == 1
