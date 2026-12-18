"""Toy bandwidth-allocation demo. No connection to the real Starlink network."""
from mycelium_core import AdapterBinding, Core, Simulation, StarlinkAdapter


def main() -> None:
    core = Core(alpha=0.7, beta=0.15)
    core.add_node(
        "region-north",
        resource=80.0,
        attributes={"desired_bandwidth": 60.0, "latency_ms": 35.0, "priority": 1.0},
    )
    core.add_node(
        "region-rural",
        resource=10.0,
        attributes={"desired_bandwidth": 50.0, "latency_ms": 70.0, "priority": 1.4},
    )
    core.add_node(
        "region-south",
        resource=40.0,
        attributes={"desired_bandwidth": 35.0, "latency_ms": 45.0, "priority": 0.9},
    )
    core.add_edge("region-north", "region-rural", conductivity=0.08)
    core.add_edge("region-rural", "region-south", conductivity=0.06)
    core.add_edge("region-north", "region-south", conductivity=0.02)

    simulation = Simulation(
        core,
        [AdapterBinding("bandwidth", StarlinkAdapter(price_sensitivity=0.35))],
        dt=0.02,
    )

    for _ in range(20):
        result = simulation.step()
        metrics = result.adapter_metrics["bandwidth"]
        print(
            f"step={result.core.step:02d} price={metrics['bandwidth_price']:.3f} "
            f"total_bandwidth={result.core.total_resource:.2f} "
            f"max_flow={result.core.max_abs_flow:.3f}"
        )
    print("Final resources:")
    for node_id, node in core.snapshot().nodes.items():
        print(f"  {node_id}: {node.resource:.2f} Mbps-model-units")


if __name__ == "__main__":
    main()
