from __future__ import annotations

import random
from typing import Mapping

from ..base import AgentPolicy, AgentProfile, Observation, inventory_to_map


class ForagerPolicy(AgentPolicy):
    def __init__(self, profile: AgentProfile, target_resource: str = "WOOD") -> None:
        super().__init__(profile)
        self.target_resource = target_resource

    def decide(self, observation: Observation) -> Mapping[str, object]:
        inventory = inventory_to_map(observation)
        if inventory.get(self.target_resource, 0) < 5:
            return {
                "type": "GATHER",
                "resource": self.target_resource,
                "qty": 5,
            }
        direction = random.choice(["N", "S", "E", "W"])
        return {
            "type": "MOVE",
            "dir": direction,
            "steps": 1,
        }
