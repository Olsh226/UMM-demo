"""DEMO 04 — cross-market coupling: logistics constrains compute capacity."""
from __future__ import annotations

from mycelium_core import (
    AdapterBinding,
    AdapterOutput,
    Core,
    DemoAdapter,
    LogisticsAdapter,
    Simulation,
    SystemSnapshot,
)


class LogisticsConstrainedComputeAdapter(DemoAdapter):
    """Toy compute market whose usable capacity is capped by logistics.

    In this scenario Core.resource represents logistics capacity. Compute
    capacity is a separate static node attribute; each logistics unit enables
    at most ``throughput_per_logistics`` units of compute.
    """

    def __init__(
        self,
        *,
        throughput_per_logistics: float = 10.0,
        base_price: float = 1.0,
        price_sensitivity: float = 0.25,
    ) -> None:
        self.throughput_per_logistics = throughput_per_logistics
        self.base_price = base_price
        self.price_sensitivity = price_sensitivity

    def evaluate(self, state: SystemSnapshot) -> AdapterOutput:
        effective: dict[str, float] = {}
        demand = supply = 0.0
        for node_id, node in state.nodes.items():
            desired = max(0.0, node.attributes.get("desired_compute", 0.0))
            compute_capacity = max(0.0, node.attributes.get("compute_capacity", 0.0))
            logistics_limit = node.resource * self.throughput_per_logistics
            available = min(compute_capacity, logistics_limit)
            effective[node_id] = available
            demand += max(desired - available, 0.0)
            supply += max(available - desired, 0.0)

        imbalance = (demand - supply) / max(demand + supply, 1.0)
        price = max(1e-6, self.base_price * (1.0 + self.price_sensitivity * imbalance))
        utilities: dict[str, float] = {}
        for node_id, node in state.nodes.items():
            desired = max(0.0, node.attributes.get("desired_compute", 0.0))
            priority = max(0.0, node.attributes.get("priority", 1.0))
            utilities[node_id] = min(effective[node_id], desired) * priority / price

        return AdapterOutput(
            utilities=utilities,
            metrics={
                "compute_price": price,
                "compute_demand": demand,
                "compute_supply": supply,
                "max_effective_compute": max(effective.values(), default=0.0),
            },
        )


def main() -> None:
    core = Core(alpha=0.6, beta=0.08)
    core.add_node(
        "provider",
        resource=2.0,
        attributes={
            "compute_capacity": 100.0,
            "desired_compute": 32.0,
            "desired_capacity": 4.0,
            "transit_time": 1.0,
        },
    )
    core.add_node(
        "consumer",
        resource=0.8,
        attributes={
            "compute_capacity": 80.0,
            "desired_compute": 68.0,
            "desired_capacity": 5.0,
            "transit_time": 1.5,
            "priority": 1.2,
        },
    )
    core.add_edge("provider", "consumer", conductivity=0.04)

    simulation = Simulation(
        core,
        [
            AdapterBinding("coupled_compute", LogisticsConstrainedComputeAdapter(), utility_weight=0.65),
            AdapterBinding("logistics", LogisticsAdapter(), utility_weight=0.35),
        ],
        dt=0.02,
    )

    for _ in range(5):
        result = simulation.step()
        compute = result.adapter_metrics["coupled_compute"]
        logistics = result.adapter_metrics["logistics"]
        print(
            f"step={result.core.step} compute_price={compute['compute_price']:.3f} "
            f"logistics_price={logistics['logistics_price']:.3f} "
            f"max_effective_compute={compute['max_effective_compute']:.2f}"
        )
        for node_id, node in core.nodes.items():
            effective_compute = min(
                node.attributes["compute_capacity"],
                node.resource * 10.0,
            )
            print(
                f"  {node_id}: logistics={node.resource:.2f}, "
                f"effective_compute={effective_compute:.2f}, U={node.utility:.3f}"
            )


if __name__ == "__main__":
    main()
