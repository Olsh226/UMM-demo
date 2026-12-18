"""Minimal, domain-agnostic resource-flow core for Mycelium Core.

The core owns only graph state and the update equations. Domain meaning is
provided by adapters; this module has no market, compute, or network logic.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from types import MappingProxyType
from typing import Mapping


class InvariantViolation(ValueError):
    """Raised when an update would violate a core invariant."""


@dataclass
class Node:
    id: str
    resource: float = 0.0
    utility: float = 0.0
    source_rate: float = 0.0
    attributes: dict[str, float] = field(default_factory=dict)


@dataclass
class Edge:
    source: str
    target: str
    conductivity: float = 0.0
    flow: float = 0.0


@dataclass(frozen=True)
class NodeState:
    id: str
    resource: float
    utility: float
    source_rate: float
    attributes: Mapping[str, float]


@dataclass(frozen=True)
class EdgeState:
    source: str
    target: str
    conductivity: float
    flow: float


@dataclass(frozen=True)
class SystemSnapshot:
    step: int
    nodes: Mapping[str, NodeState]
    edges: tuple[EdgeState, ...]

    @property
    def total_resource(self) -> float:
        return sum(node.resource for node in self.nodes.values())


@dataclass(frozen=True)
class StepResult:
    step: int
    total_resource: float
    expected_resource_change: float
    max_abs_flow: float


class Core:
    """A directed graph whose resource moves along utility gradients.

    For edge i -> j, the signed candidate flow is
    ``F_ij = C_ij * (U_i - U_j)``. Positive flow moves resource i to j;
    negative flow moves it in the reverse direction. Conductivity follows a
    semi-implicit form of the specified reinforcement/decay rule:
    ``C' = (C + dt * alpha * abs(F)) / (1 + dt * beta)``.

    The implementation limits outgoing transfers so resources remain
    non-negative without deleting resource through clipping. With no external
    source/sink rates, total resource is conserved to floating-point tolerance.
    """

    def __init__(self, *, alpha: float = 0.5, beta: float = 0.1) -> None:
        self._validate_nonnegative_finite("alpha", alpha)
        self._validate_nonnegative_finite("beta", beta)
        self.alpha = float(alpha)
        self.beta = float(beta)
        self.nodes: dict[str, Node] = {}
        self.edges: dict[tuple[str, str], Edge] = {}
        self.step_index = 0

    @staticmethod
    def _validate_nonnegative_finite(name: str, value: float) -> None:
        if not math.isfinite(value) or value < 0.0:
            raise ValueError(f"{name} must be finite and non-negative")

    def add_node(
        self,
        node_id: str,
        *,
        resource: float = 0.0,
        utility: float = 0.0,
        source_rate: float = 0.0,
        attributes: Mapping[str, float] | None = None,
    ) -> Node:
        if not node_id:
            raise ValueError("node_id must not be empty")
        if node_id in self.nodes:
            raise ValueError(f"node already exists: {node_id}")
        self._validate_nonnegative_finite("resource", resource)
        self._validate_nonnegative_finite("utility", utility)
        if not math.isfinite(source_rate):
            raise ValueError("source_rate must be finite")
        attrs = dict(attributes or {})
        for key, value in attrs.items():
            if not math.isfinite(value):
                raise ValueError(f"attribute {key!r} must be finite")
        node = Node(node_id, float(resource), float(utility), float(source_rate), attrs)
        self.nodes[node_id] = node
        return node

    def add_edge(
        self, source: str, target: str, *, conductivity: float = 0.0
    ) -> Edge:
        if source not in self.nodes or target not in self.nodes:
            raise KeyError("both edge endpoints must already exist")
        if source == target:
            raise ValueError("self-edges are not supported")
        self._validate_nonnegative_finite("conductivity", conductivity)
        key = (source, target)
        if key in self.edges:
            raise ValueError(f"edge already exists: {source!r} -> {target!r}")
        edge = Edge(source, target, float(conductivity))
        self.edges[key] = edge
        return edge

    def set_utilities(self, utilities: Mapping[str, float]) -> None:
        unknown = set(utilities) - self.nodes.keys()
        if unknown:
            raise KeyError(f"utilities reference unknown nodes: {sorted(unknown)}")
        for node_id, utility in utilities.items():
            self._validate_nonnegative_finite(f"utility[{node_id}]", utility)
        for node_id, utility in utilities.items():
            self.nodes[node_id].utility = float(utility)

    def set_source_rates(self, rates: Mapping[str, float]) -> None:
        unknown = set(rates) - self.nodes.keys()
        if unknown:
            raise KeyError(f"source rates reference unknown nodes: {sorted(unknown)}")
        if any(not math.isfinite(rate) for rate in rates.values()):
            raise ValueError("source rates must be finite")
        for node_id, rate in rates.items():
            self.nodes[node_id].source_rate = float(rate)

    def snapshot(self) -> SystemSnapshot:
        nodes = {
            node_id: NodeState(
                id=node.id,
                resource=node.resource,
                utility=node.utility,
                source_rate=node.source_rate,
                attributes=MappingProxyType(dict(node.attributes)),
            )
            for node_id, node in self.nodes.items()
        }
        edges = tuple(
            EdgeState(e.source, e.target, e.conductivity, e.flow)
            for e in self.edges.values()
        )
        return SystemSnapshot(self.step_index, MappingProxyType(nodes), edges)

    def check_invariants(self, *, tolerance: float = 1e-12) -> None:
        for node in self.nodes.values():
            if not math.isfinite(node.resource) or node.resource < -tolerance:
                raise InvariantViolation(f"invalid resource at node {node.id!r}")
            if not math.isfinite(node.utility) or node.utility < -tolerance:
                raise InvariantViolation(f"invalid utility at node {node.id!r}")
            if not math.isfinite(node.source_rate):
                raise InvariantViolation(f"invalid source rate at node {node.id!r}")
        for edge in self.edges.values():
            if edge.source not in self.nodes or edge.target not in self.nodes:
                raise InvariantViolation("edge has a missing endpoint")
            if not math.isfinite(edge.conductivity) or edge.conductivity < -tolerance:
                raise InvariantViolation("invalid edge conductivity")
            if not math.isfinite(edge.flow):
                raise InvariantViolation("invalid edge flow")

    def step(self, dt: float) -> StepResult:
        """Advance the graph by one synchronous Euler resource-flow step."""
        if not math.isfinite(dt) or dt <= 0.0:
            raise ValueError("dt must be finite and greater than zero")
        self.check_invariants()

        # Freeze the state used to calculate all flows, so iteration order does
        # not affect this step.
        resources = {node_id: node.resource for node_id, node in self.nodes.items()}
        utilities = {node_id: node.utility for node_id, node in self.nodes.items()}
        source_rates = {node_id: node.source_rate for node_id, node in self.nodes.items()}
        previous_total = sum(resources.values())

        candidate: dict[tuple[str, str], float] = {}
        outgoing: dict[str, float] = {node_id: 0.0 for node_id in self.nodes}
        for key, edge in self.edges.items():
            flow = edge.conductivity * (utilities[edge.source] - utilities[edge.target])
            if not math.isfinite(flow):
                raise InvariantViolation("flow calculation produced a non-finite value")
            candidate[key] = flow
            origin = edge.source if flow >= 0.0 else edge.target
            outgoing[origin] += abs(flow)

        # Scale all outgoing flows from a node together if their requested
        # amount would exceed that node's available resource during this step.
        scale = {
            node_id: min(1.0, resources[node_id] / (dt * total_out))
            if total_out > 0.0
            else 1.0
            for node_id, total_out in outgoing.items()
        }
        actual: dict[tuple[str, str], float] = {}
        delta: dict[str, float] = {node_id: 0.0 for node_id in self.nodes}
        for key, flow in candidate.items():
            edge = self.edges[key]
            origin = edge.source if flow >= 0.0 else edge.target
            adjusted = flow * scale[origin]
            actual[key] = adjusted
            delta[edge.source] -= adjusted
            delta[edge.target] += adjusted

        new_resources: dict[str, float] = {}
        for node_id in self.nodes:
            new_value = resources[node_id] + dt * (delta[node_id] + source_rates[node_id])
            if new_value < -1e-12 or not math.isfinite(new_value):
                raise InvariantViolation(
                    f"step would make resource at {node_id!r} negative or non-finite"
                )
            new_resources[node_id] = max(0.0, new_value)

        new_conductivities: dict[tuple[str, str], float] = {}
        for key, edge in self.edges.items():
            value = (edge.conductivity + dt * self.alpha * abs(actual[key])) / (
                1.0 + dt * self.beta
            )
            if not math.isfinite(value) or value < 0.0:
                raise InvariantViolation("conductivity update produced an invalid value")
            new_conductivities[key] = value

        expected_change = dt * sum(source_rates.values())
        new_total = sum(new_resources.values())
        if not math.isclose(
            new_total - previous_total,
            expected_change,
            rel_tol=1e-10,
            abs_tol=1e-10,
        ):
            raise InvariantViolation("resource conservation failed for this step")

        # Commit only after every invariant has passed.
        for node_id, value in new_resources.items():
            self.nodes[node_id].resource = value
        for key, edge in self.edges.items():
            edge.flow = actual[key]
            edge.conductivity = new_conductivities[key]
        self.step_index += 1
        self.check_invariants()
        return StepResult(
            step=self.step_index,
            total_resource=new_total,
            expected_resource_change=expected_change,
            max_abs_flow=max((abs(flow) for flow in actual.values()), default=0.0),
        )
