from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence

import yaml

from ..base import AgentPolicy, AgentProfile, Observation, inventory_to_map


@dataclass
class CraftRecipe:
    inputs: Dict[str, int]
    output_qty: int = 1


@dataclass
class TraderConfig:
    resource_priority: Sequence[str]
    reserve_levels: Dict[str, int]
    quote_currency: str = "COIN"
    quote_quantity: int = 1
    quote_spread: float = 0.15
    crafting: Dict[str, CraftRecipe] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "TraderConfig":
        cfg = data.get("trader", data)
        resource_priority = [str(item) for item in cfg.get("resource_priority", [])]
        reserve_levels = {
            str(key): int(value) for key, value in (cfg.get("reserve_levels") or {}).items()
        }
        quote_currency = str(cfg.get("quote_currency", "COIN"))
        quote_quantity = max(1, int(cfg.get("quote_quantity", 1)))
        quote_spread = float(cfg.get("quote_spread", 0.15))
        crafting_raw = cfg.get("crafting") or {}
        crafting: Dict[str, CraftRecipe] = {}
        for item, recipe in crafting_raw.items():
            if not isinstance(recipe, Mapping):
                continue
            inputs = {
                str(res): int(qty)
                for res, qty in (recipe.get("inputs") or {}).items()
                if isinstance(qty, (int, float))
            }
            crafting[str(item)] = CraftRecipe(inputs=inputs, output_qty=max(1, int(recipe.get("output_qty", 1))))
        return cls(
            resource_priority=resource_priority,
            reserve_levels=reserve_levels,
            quote_currency=quote_currency,
            quote_quantity=quote_quantity,
            quote_spread=quote_spread,
            crafting=crafting,
        )


def load_trader_config(path: str | Path) -> TraderConfig:
    with open(path, "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    return TraderConfig.from_dict(data)


class TraderPolicy(AgentPolicy):
    def __init__(self, profile: AgentProfile, config: TraderConfig) -> None:
        super().__init__(profile)
        self.config = config

    def decide(self, observation: Observation) -> Mapping[str, object]:
        inventory = inventory_to_map(observation)
        restock_action = self._restock_if_needed(inventory)
        if restock_action:
            return restock_action

        trade_action = self._maybe_quote_trade(inventory, observation)
        if trade_action:
            return trade_action

        craft_action = self._maybe_craft(inventory)
        if craft_action:
            return craft_action

        return {"type": "SPEAK", "msg": "trade:standby"}

    def _restock_if_needed(self, inventory: Mapping[str, int]) -> Optional[Mapping[str, object]]:
        for resource in self.config.resource_priority:
            reserve = self.config.reserve_levels.get(resource, 0)
            if inventory.get(resource, 0) < reserve:
                deficit = reserve - inventory.get(resource, 0)
                qty = max(1, min(deficit, reserve))
                return {"type": "GATHER", "resource": resource, "qty": qty}
        return None

    def _maybe_quote_trade(
        self,
        inventory: Mapping[str, int],
        observation: Observation,
    ) -> Optional[Mapping[str, object]]:
        quotes = self._extract_market_quotes(observation)
        prices = {quote["resource"]: quote["estimated_price"] for quote in quotes}
        best_resource = None
        best_price = 0.0
        available_qty = 0
        for resource in self.config.resource_priority:
            qty = inventory.get(resource, 0) - self.config.reserve_levels.get(resource, 0)
            price = prices.get(resource)
            if qty <= 0 or not isinstance(price, (int, float)):
                continue
            adjusted = float(price) * (1.0 + self.config.quote_spread)
            if adjusted > best_price:
                best_price = adjusted
                best_resource = resource
                available_qty = qty
        if not best_resource:
            return None
        qty = max(1, min(self.config.quote_quantity, available_qty))
        payment = max(1, int(round(best_price * qty)))
        return {
            "type": "TRADE",
            "with": "MARKET",
            "give": [[best_resource, qty]],
            "take": [[self.config.quote_currency, payment]],
        }

    def _maybe_craft(self, inventory: Mapping[str, int]) -> Optional[Mapping[str, object]]:
        for item, recipe in self.config.crafting.items():
            if all(inventory.get(resource, 0) >= qty for resource, qty in recipe.inputs.items()):
                return {"type": "CRAFT", "item": item, "qty": recipe.output_qty}
        return None

    @staticmethod
    def _extract_market_quotes(observation: Observation) -> list[Mapping[str, object]]:
        quotes = observation.get("market_quotes")
        if isinstance(quotes, list):
            normalized = []
            for entry in quotes:
                if not isinstance(entry, Mapping):
                    continue
                resource = entry.get("resource")
                price = entry.get("estimated_price")
                if isinstance(resource, str) and isinstance(price, (int, float)):
                    normalized.append({"resource": resource, "estimated_price": float(price)})
            if normalized:
                return normalized
        market = observation.get("market") or {}
        prices = market.get("prices") or {}
        if isinstance(prices, Mapping):
            return [
                {"resource": str(name), "estimated_price": float(value)}
                for name, value in prices.items()
                if isinstance(value, (int, float))
            ]
        return []
