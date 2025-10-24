from __future__ import annotations

from pathlib import Path

from python.agents.base import AgentProfile
from python.agents.policies import CarePlan, CaregiverPolicy, DependentSpec, load_care_plan


def build_policy(**kwargs) -> CaregiverPolicy:
    plan = CarePlan(
        dependents=[
            DependentSpec(
                agent_id="INFANT_A",
                drive_thresholds={"hunger": 0.6, "thirst": 0.5},
                gather_qty=3,
                escort_radius=2,
            )
        ],
        status_interval=kwargs.get("status_interval", 5),
    )
    return CaregiverPolicy(AgentProfile(agent_id="CG-0"), plan)


def test_caregiver_gathers_when_resource_missing():
    policy = build_policy()
    observation = {
        "inventory": {"FOOD": 0},
        "dependents": [{"agent_id": "INFANT_A", "drives": {"hunger": 0.2}}],
        "position": {"x": 0, "y": 0},
    }
    action = policy.decide(observation)
    assert action["type"] == "GATHER"
    assert action["resource"] == "FOOD"
    assert action["qty"] == 3


def test_caregiver_speaks_when_inventory_ready():
    policy = build_policy()
    observation = {
        "inventory": {"FOOD": 5},
        "nearby_agents": [{"agent_id": "INFANT_A", "drives": {"hunger": 0.2}, "position": {"x": 0, "y": 1}}],
        "position": {"x": 0, "y": 0},
    }
    action = policy.decide(observation)
    assert action["type"] == "SPEAK"
    assert action["to"] == "INFANT_A"
    assert action["msg"].startswith("care:INFANT_A:hunger:")


def test_caregiver_status_broadcast_interval():
    plan = CarePlan(
        dependents=[
            DependentSpec(agent_id="INFANT_A", drive_thresholds={"hunger": 0.1}),
        ],
        status_interval=1,
    )
    policy = CaregiverPolicy(AgentProfile(agent_id="CG-0"), plan)
    observation = {
        "inventory": {},
        "dependents": [{"agent_id": "INFANT_A", "drives": {"hunger": 0.8}}],
        "position": {"x": 0, "y": 0},
    }
    action = policy.decide(observation)
    assert action["type"] == "SPEAK"
    assert "care-status:" in action["msg"]


def test_load_care_plan_from_yaml():
    repo_root = Path(__file__).resolve().parents[3]
    path = repo_root / "configs/agents/caregiver.yaml"
    plan = load_care_plan(path)
    assert len(plan.dependents) >= 1
    assert plan.status_interval > 0


def test_caregiver_reads_nearby_agents():
    policy = build_policy()
    observation = {
        "inventory": {"FOOD": 0},
        "nearby_agents": [
            {
                "agent_id": "INFANT_A",
                "position": {"x": 1, "y": 0},
                "drives": {"hunger": 0.1, "thirst": 0.6},
            }
        ],
        "position": {"x": 0, "y": 0},
    }
    action = policy.decide(observation)
    assert action["type"] == "GATHER"
    assert action["resource"] == "FOOD"
