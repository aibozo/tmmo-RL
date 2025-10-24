# Minimal PettingZoo-like adapter (interface stub).
from __future__ import annotations
from typing import Dict, List, Any

class ParallelEnv:
    metadata = {"name": "osrlmmo-v0"}

    def __init__(self, client):
        self.client = client
        self.agents: List[str] = []

    def reset(self) -> Dict[str, Any]:
        obs = self.client.observe()
        self.agents = [obs.get("agent_id")]
        return {self.agents[0]: obs}

    def step(self, actions: Dict[str, Any]):
        aid = self.agents[0]
        if aid in actions:
            self.client.act(aid, actions[aid])
        tick = self.client.tick()
        obs = self.client.observe()
        rewards = {aid: 0.0}
        dones = {aid: False}
        infos = {aid: {"tick": tick}}
        return {aid: obs}, rewards, dones, infos
