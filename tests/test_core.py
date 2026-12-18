import math
import unittest

from mycelium_core import (
    AdapterBinding,
    ComputeAdapter,
    Core,
    InvariantViolation,
    Simulation,
    StarlinkAdapter,
)


class CoreTests(unittest.TestCase):
    def make_pair(self, *, alpha=0.5, beta=0.1):
        core = Core(alpha=alpha, beta=beta)
        core.add_node("a", resource=10.0, utility=3.0)
        core.add_node("b", resource=0.0, utility=1.0)
        core.add_edge("a", "b", conductivity=0.2)
        return core

    def test_resource_is_conserved_without_external_rates(self):
        core = self.make_pair()
        initial = core.snapshot().total_resource
        for _ in range(100):
            core.step(0.01)
        self.assertAlmostEqual(core.snapshot().total_resource, initial, places=10)

    def test_flow_moves_resource_down_utility_gradient(self):
        core = self.make_pair(alpha=0.0, beta=0.0)
        before_a = core.nodes["a"].resource
        before_b = core.nodes["b"].resource
        result = core.step(0.1)
        self.assertLess(core.nodes["a"].resource, before_a)
        self.assertGreater(core.nodes["b"].resource, before_b)
        self.assertGreater(result.max_abs_flow, 0.0)

    def test_outgoing_flow_is_limited_without_negative_resource(self):
        core = self.make_pair(alpha=0.0, beta=0.0)
        core.nodes["a"].resource = 0.01
        core.nodes["a"].utility = 100.0
        core.nodes["b"].utility = 0.0
        initial = core.snapshot().total_resource
        core.step(10.0)
        self.assertGreaterEqual(core.nodes["a"].resource, 0.0)
        self.assertAlmostEqual(core.snapshot().total_resource, initial, places=10)

    def test_external_rate_changes_total_by_expected_amount(self):
        core = self.make_pair()
        core.nodes["b"].resource = 1.0
        core.nodes["a"].source_rate = 2.0
        core.nodes["b"].source_rate = -0.5
        before = core.snapshot().total_resource
        result = core.step(0.2)
        self.assertAlmostEqual(result.total_resource - before, 0.3, places=10)

    def test_conductivity_reinforces_under_flow_and_decays_without_flow(self):
        core = self.make_pair(alpha=0.5, beta=0.1)
        initial = core.edges[("a", "b")].conductivity
        core.step(0.01)
        self.assertGreater(core.edges[("a", "b")].conductivity, initial)

        quiet = Core(alpha=0.0, beta=0.5)
        quiet.add_node("x", utility=1.0)
        quiet.add_node("y", utility=1.0)
        quiet.add_edge("x", "y", conductivity=1.0)
        quiet.step(0.1)
        self.assertLess(quiet.edges[("x", "y")].conductivity, 1.0)

    def test_invalid_dt_and_negative_resource_are_rejected(self):
        core = self.make_pair()
        with self.assertRaises(ValueError):
            core.step(0)
        with self.assertRaises(ValueError):
            core.add_node("bad", resource=-1)

    def test_unsafe_external_sink_is_rejected_atomically(self):
        core = Core()
        core.add_node("x", resource=1.0, source_rate=-2.0)
        before = core.snapshot()
        with self.assertRaises(InvariantViolation):
            core.step(1.0)
        self.assertEqual(core.snapshot().nodes["x"].resource, before.nodes["x"].resource)
        self.assertEqual(core.step_index, 0)

    def test_state_values_remain_finite(self):
        core = self.make_pair()
        result = core.step(0.01)
        self.assertTrue(math.isfinite(result.total_resource))
        core.check_invariants()

    def test_snapshot_is_read_only_and_detached_from_live_state(self):
        core = self.make_pair()
        core.nodes["a"].attributes["tag"] = 1.0
        snapshot = core.snapshot()
        with self.assertRaises(TypeError):
            snapshot.nodes["new"] = snapshot.nodes["a"]
        with self.assertRaises(TypeError):
            snapshot.nodes["a"].attributes["tag"] = 2.0
        core.nodes["a"].attributes["tag"] = 3.0
        self.assertEqual(snapshot.nodes["a"].attributes["tag"], 1.0)


class AdapterTests(unittest.TestCase):
    def test_starlink_demo_adapter_runs_through_simulation(self):
        core = Core()
        core.add_node(
            "provider",
            resource=100,
            attributes={"desired_bandwidth": 20, "latency_ms": 25, "priority": 1.0},
        )
        core.add_node(
            "rural",
            resource=5,
            attributes={"desired_bandwidth": 40, "latency_ms": 80, "priority": 1.5},
        )
        core.add_edge("provider", "rural", conductivity=0.01)
        sim = Simulation(core, [AdapterBinding("starlink", StarlinkAdapter())], dt=0.01)
        result = sim.step()
        self.assertEqual(result.core.step, 1)
        self.assertGreater(result.adapter_metrics["starlink"]["bandwidth_price"], 0)
        core.check_invariants()

    def test_compute_adapter_returns_domain_metrics(self):
        core = Core()
        core.add_node("worker", resource=8, attributes={"desired_compute": 5, "efficiency": 2})
        result = ComputeAdapter().evaluate(core.snapshot())
        self.assertGreaterEqual(result.utilities["worker"], 0)
        self.assertIn("compute_price", result.metrics)

    def test_market_logistics_and_education_adapters_run(self):
        from mycelium_core import EducationAdapter, LogisticsAdapter, MarketAdapter

        core = Core()
        core.add_node(
            "service",
            resource=8,
            attributes={
                "desired_resource": 10,
                "desired_capacity": 10,
                "transit_time": 2,
                "desired_load": 10,
                "quality": 0.8,
                "motivation": 0.7,
            },
        )
        state = core.snapshot()
        for adapter, metric in (
            (MarketAdapter(), "price"),
            (LogisticsAdapter(), "logistics_price"),
            (EducationAdapter(), "education_price"),
        ):
            output = adapter.evaluate(state)
            self.assertGreaterEqual(output.utilities["service"], 0)
            self.assertIn(metric, output.metrics)

    def test_multiple_adapters_can_be_weighted_and_combined(self):
        core = Core()
        core.add_node(
            "n1", resource=20,
            attributes={"desired_bandwidth": 10, "latency_ms": 30,
                  "desired_compute": 15, "efficiency": 1.2},
        )
        core.add_node(
            "n2", resource=5,
            attributes={"desired_bandwidth": 15, "latency_ms": 70,
                  "desired_compute": 12, "efficiency": 0.8},
        )
        core.add_edge("n1", "n2", conductivity=0.02)
        sim = Simulation(
            core,
            [
                AdapterBinding("bw", StarlinkAdapter(), utility_weight=0.5),
                AdapterBinding("compute", ComputeAdapter(), utility_weight=0.5),
            ],
        )
        result = sim.step()
        self.assertEqual(set(result.adapter_metrics), {"bw", "compute"})
        self.assertEqual(result.core.step, 1)


if __name__ == "__main__":
    unittest.main()
