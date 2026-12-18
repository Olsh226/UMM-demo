"""DEMO 01 — end-to-end compute, logistics, market, and strategy example.

This executable adaptation uses the public Core and adapters. It is a toy
scenario, not the incomplete placeholder implementation embedded in the source
DOCX specification.
"""
from __future__ import annotations

import math

from mycelium_core import (
    AdapterBinding,
    ComputeAdapter,
    Core,
    LogisticsAdapter,
    MarketAdapter,
    Simulation,
)


class BoundedDemandStrategy:
    """Adjust desired demand slightly when combined utility changes."""

    def __init__(self, learning_rate: float = 0.02) -> None:
        self.learning_rate = learning_rate
        self.trend_sensitivity = 250.0
        self.previous_utility: dict[str, float] = {}

    def update(self, core: Core) -> None:
        for node_id, node in core.nodes.items():
            current_utility = node.utility
            previous = self.previous_utility.get(node_id, current_utility)
            relative_change = (current_utility - previous) / max(abs(previous), 1.0)
            adjustment = self.learning_rate * math.tanh(
                self.trend_sensitivity * relative_change
            )
            for key in ("desired_compute", "desired_capacity", "desired_resource"):
                current = node.attributes.get(key)
                if current is not None:
                    node.attributes[key] = max(0.0, current * (1.0 + adjustment))
            self.previous_utility[node_id] = current_utility


def main() -> None:
    core = Core(alpha=0.45, beta=0.08)
    core.add_node(
        "compute_provider",
        resource=100.0,
        attributes={
            "desired_resource": 30.0,
            "desired_compute": 35.0,
            "desired_capacity": 18.0,
            "transit_time": 1.2,
            "efficiency": 1.3,
        },
    )
    core.add_node(
        "ai_company",
        resource=18.0,
        attributes={
            "desired_resource": 35.0,
            "desired_compute": 75.0,
            "desired_capacity": 32.0,
            "transit_time": 2.0,
            "efficiency": 1.0,
            "priority": 1.2,
        },
    )
    core.add_edge("compute_provider", "ai_company", conductivity=0.025)

    simulation = Simulation(
        core,
        [
            AdapterBinding("market", MarketAdapter(), utility_weight=0.25),
            AdapterBinding("compute", ComputeAdapter(), utility_weight=0.50),
            AdapterBinding("logistics", LogisticsAdapter(), utility_weight=0.25),
        ],
        dt=0.02,
    )
    strategy = BoundedDemandStrategy()

    for _ in range(4):
        result = simulation.step()
        strategy.update(core)
        print(
            f"step={result.core.step} resource={result.core.total_resource:.2f} "
            f"compute_price={result.adapter_metrics['compute']['compute_price']:.3f} "
            f"logistics_price={result.adapter_metrics['logistics']['logistics_price']:.3f}"
        )
        for node_id, node in core.nodes.items():
            print(
                f"  {node_id}: U={node.utility:.3f}, "
                f"desired_compute={node.attributes['desired_compute']:.3f}"
            )


if __name__ == "__main__":
    main()
