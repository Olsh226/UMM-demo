"""Small deterministic orchestration layer for the reference Core."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

from .adapters import DemoAdapter
from .core import Core, StepResult


@dataclass(frozen=True)
class AdapterBinding:
    name: str
    adapter: DemoAdapter
    utility_weight: float = 1.0


@dataclass(frozen=True)
class SimulationStep:
    core: StepResult
    adapter_metrics: dict[str, dict[str, float]]


class Simulation:
    """Evaluate domain adapters, combine utilities, then advance the Core.

    If multiple adapters are attached, their utilities are added after applying
    their configured weights. This is a demonstration coupling mechanism;
    users should normalize/calibrate values for their own domain.
    """

    def __init__(
        self,
        core: Core,
        adapters: Sequence[AdapterBinding] = (),
        *,
        dt: float = 0.01,
    ) -> None:
        if not math.isfinite(dt) or dt <= 0:
            raise ValueError("dt must be finite and greater than zero")
        names = [binding.name for binding in adapters]
        if len(names) != len(set(names)):
            raise ValueError("adapter names must be unique")
        if any(not math.isfinite(binding.utility_weight) or binding.utility_weight < 0 for binding in adapters):
            raise ValueError("adapter utility weights must be finite and non-negative")
        self.core = core
        self.adapters = tuple(adapters)
        self.dt = float(dt)

    def step(self) -> SimulationStep:
        state = self.core.snapshot()
        utilities = {node_id: 0.0 for node_id in state.nodes}
        source_rates = {node_id: 0.0 for node_id in state.nodes}
        adapter_metrics: dict[str, dict[str, float]] = {}
        any_source_rates = False

        for binding in self.adapters:
            output = binding.adapter.evaluate(state)
            unknown = set(output.utilities) - state.nodes.keys()
            if unknown:
                raise KeyError(f"adapter {binding.name!r} returned unknown nodes: {sorted(unknown)}")
            for node_id, value in output.utilities.items():
                utilities[node_id] += binding.utility_weight * value
            for node_id, rate in output.source_rates.items():
                if node_id not in state.nodes:
                    raise KeyError(f"adapter {binding.name!r} returned an unknown source-rate node")
                source_rates[node_id] += rate
                any_source_rates = True
            adapter_metrics[binding.name] = dict(output.metrics)

        if self.adapters:
            self.core.set_utilities(utilities)
        if any_source_rates:
            self.core.set_source_rates(source_rates)

        result = self.core.step(self.dt)
        return SimulationStep(result, adapter_metrics)

    def run(self, steps: int) -> list[SimulationStep]:
        if not isinstance(steps, int) or steps < 0:
            raise ValueError("steps must be a non-negative integer")
        return [self.step() for _ in range(steps)]
