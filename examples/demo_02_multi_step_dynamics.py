"""DEMO 02 — multi-step dynamics of compute and logistics markets."""
from __future__ import annotations

from mycelium_core import AdapterBinding, ComputeAdapter, Core, LogisticsAdapter, Simulation


def main() -> None:
    core = Core(alpha=0.55, beta=0.10)
    core.add_node(
        "provider",
        resource=100.0,
        attributes={
            "desired_compute": 25.0,
            "desired_capacity": 22.0,
            "transit_time": 1.0,
            "efficiency": 1.2,
        },
    )
    core.add_node(
        "consumer",
        resource=12.0,
        attributes={
            "desired_compute": 72.0,
            "desired_capacity": 48.0,
            "transit_time": 1.8,
            "efficiency": 1.0,
            "priority": 1.3,
        },
    )
    core.add_edge("provider", "consumer", conductivity=0.018)

    simulation = Simulation(
        core,
        [
            AdapterBinding("compute", ComputeAdapter(), utility_weight=0.6),
            AdapterBinding("logistics", LogisticsAdapter(), utility_weight=0.4),
        ],
        dt=0.03,
    )

    for _ in range(6):
        result = simulation.step()
        compute = result.adapter_metrics["compute"]
        logistics = result.adapter_metrics["logistics"]
        print(
            f"step={result.core.step} total={result.core.total_resource:.2f} "
            f"compute_price={compute['compute_price']:.3f} "
            f"logistics_price={logistics['logistics_price']:.3f}"
        )
        print(
            "  resources: "
            + ", ".join(f"{node_id}={node.resource:.2f}" for node_id, node in core.nodes.items())
        )
        print(
            "  utilities: "
            + ", ".join(f"{node_id}={node.utility:.3f}" for node_id, node in core.nodes.items())
        )


if __name__ == "__main__":
    main()
