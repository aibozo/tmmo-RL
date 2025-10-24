from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from python.agents.base import AgentProfile
from python.agents.policies import CaregiverPolicy, ForagerPolicy
from python.agents.scenarios import (
    ScenarioConfigError,
    build_policies_for_scenario,
    controller_from_scenario,
    load_scenario_definition,
)
from python.router.agent_loop import BatchLoopResult


class FakeLoop:
    def __init__(self, _client, agent_ids, policy, **_kwargs):
        self.agent_ids = agent_ids
        self.policy = policy

    async def step(self) -> BatchLoopResult:
        observations = {aid: {"agent_id": aid} for aid in self.agent_ids}
        actions = await self.policy(observations)
        return BatchLoopResult(
            tick=1,
            observations=observations,
            actions=actions,
            events_by_agent={None: []},
        )


class StubClient:
    def __init__(self):
        self._counter = 0
        self.spawn_calls: list[str] = []

    def health(self):
        return True

    def observe(self):
        return {"agent_id": "PRIMARY"}

    def spawn_agent(self, name: str | None = None) -> str:
        self._counter += 1
        agent_id = f"A{self._counter}"
        self.spawn_calls.append(name or agent_id)
        return agent_id


def write_scenario(tmp_path: Path, use_existing: bool = False) -> Path:
    content = [
        "agents:",
        "  caregiver:",
        "    policy: CaregiverPolicy",
        "    config: configs/agents/caregiver.yaml",
    ]
    if use_existing:
        content.append("    use_existing: true")
    content.extend(
        [
            "  gatherer:",
            "    policy: ForagerPolicy",
            "    params:",
            "      target_resource: WOOD",
        ]
    )
    path = tmp_path / "scenario.yaml"
    path.write_text("\n".join(content), encoding="utf-8")
    return path


def test_load_scenario_definition(tmp_path):
    scenario_path = write_scenario(tmp_path)
    definition = load_scenario_definition(scenario_path)
    assert len(definition.agents) == 2
    assert definition.agents[0].policy == "CaregiverPolicy"
    assert definition.agents[1].params["target_resource"] == "WOOD"


def test_build_policies_instantiates_policies(tmp_path):
    scenario_path = write_scenario(tmp_path)
    definition = load_scenario_definition(scenario_path)
    agent_ids = ["A0", "A1"]
    policies = build_policies_for_scenario(definition, agent_ids)
    assert isinstance(policies["A0"], CaregiverPolicy)
    assert isinstance(policies["A1"], ForagerPolicy)


def test_build_policies_requires_matching_ids(tmp_path):
    scenario_path = write_scenario(tmp_path)
    definition = load_scenario_definition(scenario_path)
    with pytest.raises(ScenarioConfigError):
        build_policies_for_scenario(definition, ["A0"])


def test_controller_from_scenario_spawns_agents(tmp_path):
    scenario_path = write_scenario(tmp_path, use_existing=True)
    client = StubClient()
    controller = controller_from_scenario(
        client,
        scenario_path,
        loop_factory=FakeLoop,
    )

    result = asyncio.run(controller.step())
    assert result.tick == 1
    assert set(result.actions.keys()) == set(controller.loop.agent_ids)  # type: ignore[attr-defined]
    assert client.spawn_calls == ["gatherer"]
