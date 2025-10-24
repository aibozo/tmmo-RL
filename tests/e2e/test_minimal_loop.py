import asyncio
import pytest
from python.router.client import Client
from python.router.agent_loop import AgentLoop, AsyncBatchAgentLoop
from python.agents import AgentProfile, MultiAgentController, controller_from_scenario
from python.agents.policies import ForagerPolicy

def test_minimal_loop():
    c = Client()
    try:
        assert c.health()
    except Exception:
        pytest.skip("Server not running; e2e skipped")
        return

    obs = c.observe()
    aid = obs["agent_id"]

    loop = AgentLoop(
        c,
        agent_id=aid,
        policy=lambda observation: {"type": "MOVE", "dir": "E", "steps": 1},
        log_kinds=["move.succeeded", "move.blocked"],
        timeout=10.0,
        verify_interval=0,
        max_log_events=4,
    )
    result = loop.step()
    assert isinstance(result.tick, int)
    assert isinstance(result.events, list)

def test_multi_agent_controller():
    c = Client()
    try:
        assert c.health()
    except Exception:
        pytest.skip("Server not running; e2e skipped")
        return

    primary = c.observe()["agent_id"]
    secondary = c.spawn_agent()

    policies = {
        primary: ForagerPolicy(AgentProfile(agent_id=primary)),
        secondary: ForagerPolicy(AgentProfile(agent_id=secondary)),
    }

    controller = MultiAgentController(
        c,
        policies,
        log_kinds=["move.succeeded", "move.blocked"],
        verify_interval=0,
        timeout=10.0,
        loop_factory=_short_loop_factory,
    )

    result = asyncio.run(controller.step())
    assert set(result.actions.keys()) == set(policies.keys())


def test_observe_batch_contract():
    c = Client()
    try:
        assert c.health()
    except Exception:
        pytest.skip("Server not running; e2e skipped")
        return

    primary = c.observe()["agent_id"]
    secondary = c.spawn_agent()

    payload = c.observe_batch([primary, secondary])
    observations = payload.get("observations", {})
    assert primary in observations and secondary in observations
    assert observations[primary]["ok"] and observations[secondary]["ok"]


def test_caregiver_scenario_controller():
    c = Client()
    try:
        assert c.health()
    except Exception:
        pytest.skip("Server not running; e2e skipped")
        return

    controller = controller_from_scenario(
        c,
        "configs/scenarios/a2_caregiver_loop.yaml",
        log_kinds=["move.succeeded", "move.blocked"],
        verify_interval=0,
        timeout=10.0,
        loop_factory=_short_loop_factory,
    )
    result = asyncio.run(controller.step())
    assert len(result.actions) == len(controller.loop.agent_ids)  # type: ignore[attr-defined]


def test_trader_scenario_controller():
    c = Client()
    try:
        assert c.health()
    except Exception:
        pytest.skip("Server not running; e2e skipped")
        return

    controller = controller_from_scenario(
        c,
        "configs/scenarios/a2_trader_loop.yaml",
        log_kinds=["trade.completed", "move.succeeded"],
        verify_interval=0,
        timeout=10.0,
        loop_factory=_short_loop_factory,
    )
    result = asyncio.run(controller.step())
    assert len(result.actions) == len(controller.loop.agent_ids)  # type: ignore[attr-defined]


def _short_loop_factory(client, agent_ids, policy, **kwargs):
    kwargs.setdefault("max_log_events", 8)
    kwargs.setdefault("verify_interval", 0)
    return AsyncBatchAgentLoop(client, agent_ids, policy, **kwargs)
