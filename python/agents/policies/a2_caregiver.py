from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional, Sequence, Tuple

import yaml

from ..base import AgentPolicy, AgentProfile, Observation, inventory_to_map


@dataclass
class DependentSpec:
    agent_id: str
    drive_thresholds: Dict[str, float]
    rendezvous: Tuple[int, int] = (0, 0)
    escort_radius: int = 3
    gather_qty: int = 2


@dataclass
class CarePlan:
    dependents: Sequence[DependentSpec]
    drive_resource_map: Dict[str, str] = field(
        default_factory=lambda: {"hunger": "FOOD", "thirst": "WATER", "temperature": "FUEL"}
    )
    status_interval: int = 10

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CarePlan":
        plan = data.get("care_plan", data)
        drive_map = dict(plan.get("drive_resource_map") or {})
        interval = int(plan.get("status_interval", 10))
        dependents_raw = plan.get("dependents") or []
        dependents: list[DependentSpec] = []
        for entry in dependents_raw:
            if not isinstance(entry, Mapping):
                continue
            agent_id = str(entry.get("agent_id"))
            if not agent_id:
                continue
            drives = {
                str(k): float(v)
                for k, v in (entry.get("drive_thresholds") or {}).items()
                if isinstance(v, (int, float))
            }
            rendezvous = tuple(entry.get("rendezvous", (0, 0)))
            if len(rendezvous) != 2:
                rendezvous = (0, 0)
            escort_radius = int(entry.get("escort_radius", 3))
            gather_qty = int(entry.get("gather_qty", 2))
            dependents.append(
                DependentSpec(
                    agent_id=agent_id,
                    drive_thresholds=drives,
                    rendezvous=(int(rendezvous[0]), int(rendezvous[1])),
                    escort_radius=max(1, escort_radius),
                    gather_qty=max(1, gather_qty),
                )
            )
        return cls(dependents=dependents, drive_resource_map=drive_map, status_interval=max(1, interval))


def load_care_plan(path: str | Path) -> CarePlan:
    with open(path, "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    return CarePlan.from_dict(data)


class CaregiverPolicy(AgentPolicy):
    def __init__(self, profile: AgentProfile, care_plan: CarePlan) -> None:
        super().__init__(profile)
        self.plan = care_plan
        self._tick = 0

    def decide(self, observation: Observation) -> Mapping[str, object]:
        self._tick += 1
        inventory = inventory_to_map(observation)
        dependents = self._extract_dependents(observation)

        priority = self._find_priority_dependent(dependents)
        if priority:
            spec, drive, value = priority
            resource = self.plan.drive_resource_map.get(drive, "FOOD")
            if inventory.get(resource, 0) >= spec.gather_qty:
                return self._speak_delivery(spec.agent_id, drive, value)
            return {
                "type": "GATHER",
                "resource": resource,
                "qty": spec.gather_qty,
            }

        escort_action = self._escort_if_needed(observation, dependents)
        if escort_action:
            return escort_action

        if self.plan.status_interval and self._tick % self.plan.status_interval == 0:
            msg = self._format_status(dependents)
            if msg:
                return {"type": "SPEAK", "to": "BROADCAST", "msg": msg}

        return {"type": "SPEAK", "to": "BROADCAST", "msg": "care:idle"}

    def _extract_dependents(self, observation: Observation) -> Dict[str, Mapping[str, Any]]:
        indexed: Dict[str, Mapping[str, Any]] = {}
        sources: list[Iterable[Mapping[str, Any]]] = []
        raw_dependents = observation.get("dependents")
        if isinstance(raw_dependents, Iterable):
            sources.append(raw_dependents)  # type: ignore[arg-type]
        nearby = observation.get("nearby_agents")
        if isinstance(nearby, Iterable):
            sources.append(nearby)  # type: ignore[arg-type]

        for source in sources:
            for entry in source:
                agent_id = entry.get("agent_id")
                if isinstance(agent_id, str):
                    indexed[agent_id] = entry
        return indexed

    def _find_priority_dependent(
        self, dependents: Mapping[str, Mapping[str, Any]]
    ) -> Optional[Tuple[DependentSpec, str, float]]:
        for spec in self.plan.dependents:
            info = dependents.get(spec.agent_id, {})
            drives = info.get("drives", {})
            if not isinstance(drives, Mapping):
                continue
            for drive, threshold in spec.drive_thresholds.items():
                value = float(drives.get(drive, 1.0))
                if value < threshold:
                    return spec, drive, value
        return None

    def _escort_if_needed(
        self,
        observation: Observation,
        dependents: Mapping[str, Mapping[str, Any]],
    ) -> Optional[Mapping[str, object]]:
        caretaker_pos = self._extract_point(observation.get("position"))
        if caretaker_pos is None:
            return None
        for spec in self.plan.dependents:
            dependent = dependents.get(spec.agent_id)
            if not dependent:
                continue
            dep_pos = self._extract_point(dependent.get("position"))
            if dep_pos is None:
                continue
            if self._manhattan(caretaker_pos, dep_pos) > spec.escort_radius:
                direction = self._direction_towards(caretaker_pos, dep_pos)
                if direction:
                    return {"type": "MOVE", "dir": direction, "steps": 1}
        return None

    @staticmethod
    def _extract_point(value: Any) -> Optional[Tuple[int, int]]:
        if isinstance(value, Mapping):
            x = value.get("x")
            y = value.get("y")
            if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                return int(x), int(y)
        return None

    @staticmethod
    def _manhattan(a: Tuple[int, int], b: Tuple[int, int]) -> int:
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def _direction_towards(
        origin: Tuple[int, int],
        target: Tuple[int, int],
    ) -> Optional[str]:
        dx = target[0] - origin[0]
        dy = target[1] - origin[1]
        if abs(dx) >= abs(dy) and dx != 0:
            return "E" if dx > 0 else "W"
        if dy != 0:
            return "N" if dy > 0 else "S"
        return None

    @staticmethod
    def _speak_delivery(agent_id: str, drive: str, value: float) -> Dict[str, object]:
        msg = f"care:{agent_id}:{drive}:{value:.2f}"
        return {"type": "SPEAK", "to": agent_id, "msg": msg}

    def _format_status(self, dependents: Mapping[str, Mapping[str, Any]]) -> Optional[str]:
        segments: list[str] = []
        for spec in self.plan.dependents:
            drives = dependents.get(spec.agent_id, {}).get("drives", {})
            if not isinstance(drives, Mapping):
                continue
            summary = ",".join(
                f"{drive}:{float(drives.get(drive, 1.0)):.2f}"
                for drive in sorted(spec.drive_thresholds.keys())
            )
            segments.append(f"{spec.agent_id}[{summary}]")
        if not segments:
            return None
        return "care-status:" + ";".join(segments)
