"""Small demonstration adapters; none controls a real external system."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Mapping

from .core import SystemSnapshot


@dataclass(frozen=True)
class AdapterOutput:
    """Values produced by an adapter for one immutable core snapshot."""

    utilities: Mapping[str, float]
    source_rates: Mapping[str, float] = field(default_factory=dict)
    metrics: Mapping[str, float] = field(default_factory=dict)


class DemoAdapter:
    """Base contract for sample domain adapters."""

    def evaluate(self, state: SystemSnapshot) -> AdapterOutput:
        raise NotImplementedError


class MarketAdapter(DemoAdapter):
    """A toy resource market with aggregate supply/demand price formation.

    Nodes may set ``desired_resource`` and optional ``quality``/``priority``
    attributes. The adapter reports utility; resource transfer still belongs
    exclusively to Core.
    """

    def __init__(
        self,
        *,
        base_price: float = 1.0,
        price_sensitivity: float = 0.5,
        min_price: float = 1e-6,
    ) -> None:
        if not math.isfinite(base_price) or base_price <= 0:
            raise ValueError("base_price must be finite and positive")
        if not math.isfinite(price_sensitivity) or not 0 <= price_sensitivity <= 0.95:
            raise ValueError("price_sensitivity must be between 0 and 0.95")
        if not math.isfinite(min_price) or min_price <= 0:
            raise ValueError("min_price must be finite and positive")
        self.base_price = base_price
        self.price_sensitivity = price_sensitivity
        self.min_price = min_price
        self.current_price = base_price

    def _price(self, demand: float, supply: float) -> float:
        scale = max(demand + supply, 1.0)
        imbalance = (demand - supply) / scale
        return max(
            self.min_price,
            self.base_price * (1.0 + self.price_sensitivity * imbalance),
        )

    def evaluate(self, state: SystemSnapshot) -> AdapterOutput:
        demand = 0.0
        supply = 0.0
        for node in state.nodes.values():
            desired = max(0.0, node.attributes.get("desired_resource", 0.0))
            demand += max(desired - node.resource, 0.0)
            supply += max(node.resource - desired, 0.0)

        self.current_price = self._price(demand, supply)

        utilities: dict[str, float] = {}
        for node_id, node in state.nodes.items():
            desired = max(0.0, node.attributes.get("desired_resource", 0.0))
            quality = max(0.0, node.attributes.get("quality", 1.0))
            priority = max(0.0, node.attributes.get("priority", 1.0))
            served = min(node.resource, desired)
            utilities[node_id] = served * quality * priority / self.current_price

        return AdapterOutput(
            utilities=utilities,
            metrics={
                "price": self.current_price,
                "demand": demand,
                "supply": supply,
                "imbalance": demand - supply,
            },
        )


class ComputeAdapter(MarketAdapter):
    """Toy compute-resource market.

    Uses ``desired_compute`` and optional ``efficiency``/``priority`` node
    attributes. ``resource`` represents a modeled amount of compute capacity.
    """

    def evaluate(self, state: SystemSnapshot) -> AdapterOutput:
        demand = 0.0
        supply = 0.0
        for node in state.nodes.values():
            desired = max(0.0, node.attributes.get("desired_compute", 0.0))
            demand += max(desired - node.resource, 0.0)
            supply += max(node.resource - desired, 0.0)
        self.current_price = self._price(demand, supply)

        utilities: dict[str, float] = {}
        for node_id, node in state.nodes.items():
            desired = max(0.0, node.attributes.get("desired_compute", 0.0))
            efficiency = max(0.0, node.attributes.get("efficiency", 1.0))
            priority = max(0.0, node.attributes.get("priority", 1.0))
            allocated = min(node.resource, desired)
            utilities[node_id] = allocated * efficiency * priority / self.current_price
        return AdapterOutput(
            utilities=utilities,
            metrics={"compute_price": self.current_price, "compute_demand": demand, "compute_supply": supply},
        )

class LogisticsAdapter(MarketAdapter):
    """Toy logistics-capacity market using time and congestion penalties."""

    def __init__(self, *, congestion_factor: float = 0.1, **kwargs: float) -> None:
        super().__init__(**kwargs)
        if not math.isfinite(congestion_factor) or congestion_factor < 0:
            raise ValueError("congestion_factor must be finite and non-negative")
        self.congestion_factor = congestion_factor

    def evaluate(self, state: SystemSnapshot) -> AdapterOutput:
        demand = supply = 0.0
        for node in state.nodes.values():
            desired = max(0.0, node.attributes.get("desired_capacity", 0.0))
            demand += max(desired - node.resource, 0.0)
            supply += max(node.resource - desired, 0.0)
        self.current_price = self._price(demand, supply)

        utilities: dict[str, float] = {}
        for node_id, node in state.nodes.items():
            desired = max(0.0, node.attributes.get("desired_capacity", 0.0))
            transit_time = max(node.attributes.get("transit_time", 1.0), 1e-6)
            priority = max(0.0, node.attributes.get("priority", 1.0))
            congestion = self.congestion_factor * max(desired - node.resource, 0.0)
            effective = max(node.resource - congestion, 0.0)
            served = min(effective, desired)
            utilities[node_id] = priority * served / (self.current_price * transit_time)
        return AdapterOutput(
            utilities=utilities,
            metrics={"logistics_price": self.current_price, "capacity_demand": demand, "capacity_supply": supply},
        )


class StarlinkAdapter(MarketAdapter):
    """Toy bandwidth-allocation model; it does not connect to Starlink."""

    def __init__(self, *, latency_weight: float = 0.01, **kwargs: float) -> None:
        super().__init__(**kwargs)
        if not math.isfinite(latency_weight) or latency_weight < 0:
            raise ValueError("latency_weight must be finite and non-negative")
        self.latency_weight = latency_weight

    def evaluate(self, state: SystemSnapshot) -> AdapterOutput:
        demand = supply = 0.0
        for node in state.nodes.values():
            desired = max(0.0, node.attributes.get("desired_bandwidth", 0.0))
            demand += max(desired - node.resource, 0.0)
            supply += max(node.resource - desired, 0.0)
        self.current_price = self._price(demand, supply)

        utilities: dict[str, float] = {}
        for node_id, node in state.nodes.items():
            desired = max(0.0, node.attributes.get("desired_bandwidth", 0.0))
            latency = max(0.0, node.attributes.get("latency_ms", 50.0))
            priority = max(0.0, node.attributes.get("priority", 1.0))
            latency_factor = 1.0 / (1.0 + self.latency_weight * latency)
            allocated = min(node.resource, desired)
            utilities[node_id] = allocated * priority * latency_factor / self.current_price
        return AdapterOutput(
            utilities=utilities,
            metrics={"bandwidth_price": self.current_price, "bandwidth_demand": demand, "bandwidth_supply": supply},
        )


class EducationAdapter(MarketAdapter):
    """Toy allocation model for course/teacher capacity and learning demand."""

    def __init__(
        self,
        *,
        quality_weight: float = 1.2,
        motivation_weight: float = 1.0,
        **kwargs: float,
    ) -> None:
        super().__init__(**kwargs)
        if quality_weight < 0 or motivation_weight < 0:
            raise ValueError("quality and motivation weights must be non-negative")
        self.quality_weight = quality_weight
        self.motivation_weight = motivation_weight

    def evaluate(self, state: SystemSnapshot) -> AdapterOutput:
        demand = supply = 0.0
        for node in state.nodes.values():
            desired = max(0.0, node.attributes.get("desired_load", 0.0))
            demand += max(desired - node.resource, 0.0)
            supply += max(node.resource - desired, 0.0)
        self.current_price = self._price(demand, supply)

        utilities: dict[str, float] = {}
        for node_id, node in state.nodes.items():
            desired = max(0.0, node.attributes.get("desired_load", 0.0))
            quality = min(max(node.attributes.get("quality", 0.5), 0.0), 1.0)
            motivation = min(max(node.attributes.get("motivation", 0.5), 0.0), 1.0)
            priority = max(0.0, node.attributes.get("priority", 1.0))
            allocated = min(node.resource, desired)
            learning = allocated * (1 + self.quality_weight * quality) * (
                1 + self.motivation_weight * motivation
            )
            utilities[node_id] = learning * priority / self.current_price
        return AdapterOutput(
            utilities=utilities,
            metrics={"education_price": self.current_price, "learning_demand": demand, "learning_supply": supply},
        )
