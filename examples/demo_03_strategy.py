"""DEMO 03 — bounded strategy-driven demand adaptation."""
from __future__ import annotations

import math

from mycelium_core import AdapterBinding, ComputeAdapter, Core, LogisticsAdapter, Simulation


class AdaptiveDemandStrategy:
    """Toy controller that adapts demand to changes in combined utility.

    The tanh response and small learning rate bound each update, avoiding the
    unbounded multiplicative changes in the original pseudocode draft.
    """

    def __init__(self, learning_rate: float = 0.04) -> None:
        if not math.isfinite(learning_rate) or not 0.0 <= learning_rate <= 0.25:
            raise ValueError("learning_rate must be finite and between 0 and 0.25")
        self.learning_rate = learning_rate
        self.trend_sensitivity = 250.0
        self.previous_utility: dict[str, float] = {}

    def update(self, core: Core) -> None:
        for node_id, node in core.nodes.items():
            utility = node.utility
            previous = self.previous_utility.get(node_id, utility)
            trend = (utility - previous) / max(abs(previous), 1.0)
            multiplier = 1.0 + self.learning_rate * math.tanh(
                self.trend_sensitivity * trend
            )
            for key in ("desired_compute", "desired_capacity"):
                node.attributes[key] = max(0.0, node.attributes[key] * multiplier)
            self.previous_utility[node_id] = utility


def main() -> None:
    core = Core(alpha=0.5, beta=0.1)
    core.add_node(
        "provider",
        resource=90.0,
        attributes={"desired_compute": 28.0, "desired_capacity": 20.0, "transit_time": 1.0},
    )
    core.add_node(
        "consumer",
        resource=14.0,
        attributes={
            "desired_compute": 68.0,
            "desired_capacity": 42.0,
            "transit_time": 1.6,
            "priority": 1.2,
        },
    )
    core.add_edge("provider", "consumer", conductivity=0.02)

    simulation = Simulation(
        core,
        [
            AdapterBinding("compute", ComputeAdapter(), utility_weight=0.55),
            AdapterBinding("logistics", LogisticsAdapter(), utility_weight=0.45),
        ],
        dt=0.025,
    )
    strategy = AdaptiveDemandStrategy(learning_rate=0.04)

    for _ in range(7):
        result = simulation.step()
        strategy.update(core)
        print(
            f"step={result.core.step} compute_price="
            f"{result.adapter_metrics['compute']['compute_price']:.3f}"
        )
        for node_id, node in core.nodes.items():
            print(
                f"  {node_id}: U={node.utility:.3f}, "
                f"desired_compute={node.attributes['desired_compute']:.3f}, "
                f"desired_capacity={node.attributes['desired_capacity']:.3f}"
            )


if __name__ == "__main__":
    main()
