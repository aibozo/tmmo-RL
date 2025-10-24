from __future__ import annotations

from pathlib import Path

from python.agents.base import AgentProfile
from python.agents.policies import TraderConfig, TraderPolicy, load_trader_config


def make_config(**overrides) -> TraderConfig:
    cfg = TraderConfig.from_dict(
        {
            "trader": {
                "resource_priority": ["WOOD", "PLANK"],
                "reserve_levels": {"WOOD": 5, "PLANK": 2},
                "quote_currency": "COIN",
                "quote_quantity": 2,
                "quote_spread": 0.1,
                "crafting": {
                    "PLANK": {
                        "inputs": {"WOOD": 2},
                        "output_qty": 1,
                    }
                },
            }
        }
    )
    for key, value in overrides.items():
        setattr(cfg, key, value)
    return cfg


def test_trader_restock_action_when_below_reserve():
    policy = TraderPolicy(AgentProfile(agent_id="TR-0"), make_config())
    observation = {"inventory": {"WOOD": 1}}
    action = policy.decide(observation)
    assert action["type"] == "GATHER"
    assert action["resource"] == "WOOD"


def test_trader_posts_trade_when_prices_high():
    policy = TraderPolicy(AgentProfile(agent_id="TR-0"), make_config())
    observation = {
        "inventory": {"WOOD": 10, "PLANK": 3},
        "market_quotes": [
            {"resource": "WOOD", "estimated_price": 3.0, "stock": 10, "location": {"x": 0, "y": 0}}
        ],
    }
    action = policy.decide(observation)
    assert action["type"] == "TRADE"
    assert action["with"] == "MARKET"
    assert action["give"][0][0] == "WOOD"
    assert action["take"][0][0] == "COIN"


def test_trader_crafts_when_no_market_signal():
    policy = TraderPolicy(AgentProfile(agent_id="TR-0"), make_config())
    observation = {"inventory": {"WOOD": 6, "PLANK": 2}, "market_quotes": []}
    action = policy.decide(observation)
    assert action["type"] == "CRAFT"
    assert action["item"] == "PLANK"


def test_trader_falls_back_to_legacy_market_field():
    policy = TraderPolicy(AgentProfile(agent_id="TR-0"), make_config())
    observation = {"inventory": {"WOOD": 10, "PLANK": 3}, "market": {"prices": {"WOOD": 2.5}}}
    action = policy.decide(observation)
    assert action["type"] == "TRADE"


def test_load_trader_config_from_yaml():
    repo_root = Path(__file__).resolve().parents[3]
    path = repo_root / "configs/agents/trader.yaml"
    config = load_trader_config(path)
    assert "WOOD" in config.reserve_levels
    assert config.resource_priority
