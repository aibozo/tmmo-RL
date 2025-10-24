from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

import yaml

from python.router.client import Client

from .base import AgentPolicy, AgentProfile
from .policies import (
    CaregiverPolicy,
    ForagerPolicy,
    TraderPolicy,
    load_care_plan,
    load_trader_config,
)
from .runner import MultiAgentController


class ScenarioConfigError(ValueError):
    pass


@dataclass
class ScenarioAgentSpec:
    label: str
    policy: str
    persona: Optional[str] = None
    config_path: Optional[Path] = None
    params: Dict[str, Any] = field(default_factory=dict)
    use_existing: bool = False
    spawn_name: Optional[str] = None


@dataclass
class ScenarioDefinition:
    agents: List[ScenarioAgentSpec]
    description: str = ""


def load_scenario_definition(path: str | Path) -> ScenarioDefinition:
    scenario_path = Path(path)
    with open(scenario_path, "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    agents_block = data.get("agents")
    if not isinstance(agents_block, Mapping):
        raise ScenarioConfigError("scenario file must contain an 'agents' mapping")

    agents: List[ScenarioAgentSpec] = []
    for label, entry in agents_block.items():
        if not isinstance(entry, Mapping):
            raise ScenarioConfigError(f"agent '{label}' must be a mapping")
        policy = str(entry.get("policy") or "").strip()
        if not policy:
            raise ScenarioConfigError(f"agent '{label}' missing policy")
        config_path_raw = entry.get("config")
        config_path: Optional[Path] = None
        if config_path_raw:
            config_path = _resolve_config_path(config_path_raw)
        params = dict(entry.get("params") or {})
        persona = entry.get("persona")
        use_existing = bool(entry.get("use_existing", False))
        spawn_name = entry.get("name")
        agents.append(
            ScenarioAgentSpec(
                label=str(label),
                policy=policy,
                persona=str(persona) if persona else None,
                config_path=config_path,
                params=params,
                use_existing=use_existing,
                spawn_name=str(spawn_name) if spawn_name else None,
            )
        )
    description = str(data.get("description") or "").strip()
    return ScenarioDefinition(agents=agents, description=description)


def build_policies_for_scenario(
    definition: ScenarioDefinition,
    agent_ids: Sequence[str],
) -> Dict[str, AgentPolicy]:
    if len(agent_ids) != len(definition.agents):
        raise ScenarioConfigError(
            f"scenario defines {len(definition.agents)} agents but {len(agent_ids)} ids provided"
        )
    policies: Dict[str, AgentPolicy] = {}
    for agent_id, spec in zip(agent_ids, definition.agents):
        profile = AgentProfile(
            agent_id=agent_id,
            persona=spec.persona or spec.label,
            metadata={"scenario_label": spec.label},
        )
        policies[agent_id] = _instantiate_policy(profile, spec)
    return policies


def controller_from_scenario(
    client: Client,
    scenario_path: str | Path,
    *,
    log_kinds: Optional[List[str]] = None,
    verify_interval: int = 25,
    timeout: float = 5.0,
    loop_factory=None,
) -> MultiAgentController:
    definition = load_scenario_definition(scenario_path)
    agent_ids = _acquire_agent_ids(client, definition)
    policies = build_policies_for_scenario(definition, agent_ids)
    return MultiAgentController(
        client,
        policies,
        log_kinds=log_kinds,
        verify_interval=verify_interval,
        timeout=timeout,
        loop_factory=loop_factory,
    )


def _acquire_agent_ids(client: Client, definition: ScenarioDefinition) -> List[str]:
    agent_ids: List[str] = []
    primary_id: Optional[str] = None
    for spec in definition.agents:
        if spec.use_existing:
            if primary_id is None:
                observation = client.observe()
                primary_id = str(observation["agent_id"])
            agent_ids.append(primary_id)
            continue
        name = spec.spawn_name or spec.label
        agent_ids.append(client.spawn_agent(name=name))
    return agent_ids


def _instantiate_policy(profile: AgentProfile, spec: ScenarioAgentSpec) -> AgentPolicy:
    if spec.policy == "ForagerPolicy":
        return ForagerPolicy(profile, **spec.params)
    if spec.policy == "CaregiverPolicy":
        if not spec.config_path:
            raise ScenarioConfigError(f"CaregiverPolicy '{spec.label}' requires a config path")
        plan = load_care_plan(spec.config_path)
        return CaregiverPolicy(profile, plan)
    if spec.policy == "TraderPolicy":
        if not spec.config_path:
            raise ScenarioConfigError(f"TraderPolicy '{spec.label}' requires a config path")
        config = load_trader_config(spec.config_path)
        return TraderPolicy(profile, config)
    raise ScenarioConfigError(f"Unknown policy '{spec.policy}'")


def _resolve_config_path(config_path: str | Path) -> Path:
    path = Path(config_path)
    if not path.is_absolute():
        path = Path.cwd() / path
    resolved = path.resolve()
    if not resolved.exists():
        raise ScenarioConfigError(f"config path '{config_path}' resolved to '{resolved}' but does not exist")
    return resolved
