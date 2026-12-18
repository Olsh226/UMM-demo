# UMM Demo — Mycelium Core

A small, domain-agnostic Python reference engine for resource flow over an adaptive graph. This repository is the public UMM demo: it contains the Core and illustrative domain adapters. It is not the later commercial SDK or the complete application project.

## Model

Each node has a non-negative resource `R`, a non-negative domain utility `U`, an optional external resource rate `S`, and domain-specific attributes. Each directed edge has a non-negative conductivity `C` and a signed flow `F`.

For an edge `i -> j`, the signed flow is:

```text
F_ij = C_ij * (U_i - U_j)
```

A positive value transfers resource from `i` to `j`; a negative value transfers it the other way. Per step, Core calculates all flows from the same snapshot, applies transfers and external rates, then adapts conductivity:

```text
C_next = (C + dt * alpha * abs(F)) / (1 + dt * beta)
```

This is a semi-implicit form of the specified reinforcement/decay equation. Outgoing flow is proportionally limited when needed, preserving non-negative resources without silently deleting resource through clipping. In the absence of external rates, total resource is conserved to floating-point tolerance.

Core does not decide what a node or resource represents. Adapters compute utility and optional external rates. If multiple adapters are combined, their weighted utilities are summed; calibration of those values is the integrator's responsibility.

## Included demo adapters

- `MarketAdapter`: simple aggregate supply/demand price and served-resource utility.
- `ComputeAdapter`: capacity, efficiency, demand and priority.
- `LogisticsAdapter`: capacity, transit time and congestion.
- `StarlinkAdapter`: an abstract bandwidth-allocation example with latency and priority.
- `EducationAdapter`: a toy allocation model with quality and motivation.

These are educational adapters, not validated economic models. The Starlink adapter does not connect to, configure, or control a real network. The same applies to all external systems: this package has no network integrations.

## Quick start

```python
from mycelium_core import AdapterBinding, Core, Simulation, StarlinkAdapter

core = Core(alpha=0.7, beta=0.15)
core.add_node(
    "north", resource=80,
    attributes={"desired_bandwidth": 60, "latency_ms": 35, "priority": 1.0},
)
core.add_node(
    "rural", resource=10,
    attributes={"desired_bandwidth": 50, "latency_ms": 70, "priority": 1.4},
)
core.add_edge("north", "rural", conductivity=0.08)

sim = Simulation(
    core,
    [AdapterBinding("bandwidth", StarlinkAdapter())],
    dt=0.02,
)
for result in sim.run(steps=20):
    print(result.core.total_resource, result.adapter_metrics)
```

Run the standalone example from the repository root:

```bash
PYTHONPATH=src python examples/starlink_demo.py
```

## UMM demo scenarios

The four `DEMO 01–04` documents in the separate UMM archive describe these scenarios using pseudocode and interface placeholders. The following runnable Python examples adapt those ideas to the Core and adapter API in this repository; they are illustrative, not production models:

- `demo_01_end_to_end.py`: market, compute, logistics, and bounded demand strategy.
- `demo_02_multi_step_dynamics.py`: six simulation steps with resource, utility, and price output.
- `demo_03_strategy.py`: bounded strategy-driven adaptation of compute and logistics demand.
- `demo_04_cross_market.py`: logistics capacity limits the effective compute capacity.

Run all four from the repository root:

```bash
for demo in examples/demo_0{1,2,3,4}_*.py; do
  PYTHONPATH=src python "$demo"
done
```

Run tests using only the Python standard library:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## Package layout

```text
src/mycelium_core/   Core, adapters, and simulation loop
examples/            Runnable toy scenarios
tests/               Invariant and adapter tests
```

## Deliberate first-release scope

This first repository is a reference implementation, not a production runtime. It provides the resource-flow core and demonstration adapters; it does not yet implement automatic node/edge growth or pruning, body/fruiting-body detection, distributed execution, visualization, persistence, live exchange execution, or external integrations. Those features must not be inferred from the conceptual documents in the separate UMM archive.

## License

This project is licensed under the MIT License; see [`LICENSE`](LICENSE). The license applies to this repository's code and materials, not to any separate UMM archive or project unless explicitly stated there.
