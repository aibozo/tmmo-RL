from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Mapping, MutableMapping, Optional

Observation = Dict[str, object]


@dataclass
class AgentProfile:
    agent_id: str
    persona: str = "forager"
    goals: Dict[str, float] = field(default_factory=dict)
    metadata: Dict[str, object] = field(default_factory=dict)


class AgentPolicy:
    def __init__(self, profile: AgentProfile):
        self.profile = profile

    def decide(self, observation: Observation) -> Mapping[str, object]:
        raise NotImplementedError

    def update(self, result: Mapping[str, object]) -> None:
        _ = result


def inventory_to_map(observation: Observation) -> MutableMapping[str, int]:
    raw = observation.get("inventory") or []
    inventory: Dict[str, int] = {}
    if isinstance(raw, Mapping):
        for key, value in raw.items():
            try:
                inventory[str(key)] = int(value)
            except (TypeError, ValueError):
                continue
    else:
        for entry in raw:  # type: ignore[assignment]
            if isinstance(entry, (list, tuple)) and len(entry) == 2:
                name, qty = entry
                try:
                    inventory[str(name)] = int(qty)
                except (TypeError, ValueError):
                    continue
    return inventory
