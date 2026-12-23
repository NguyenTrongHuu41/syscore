"""In-memory regression tests for optional orders on a mandatory return trip."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app import solver


def instance(deliveries, penalty=0.0):
    # Depot is 100 km away. Location 2 adds a 40 km detour.
    distances = [[0, 100, 60], [100, 0, 80], [60, 80, 0]]
    orders = [dict(pl=0, dl=loc, pf=0, pt=500, df=0, dt=500, ps=0, ds=0,
                   w=1, v=1, rev=rev) for loc, rev in deliveries]
    vehicle = dict(start=0, end=1, t0=0, cap_w=2, cap_v=2, c_km=1, c_min=0,
                   max_orders=2, ok=set(range(len(orders))))
    return solver.Inst(orders, [vehicle], distances, distances,
                       dict(cont=240, brk=15, day=600, rest=720), unserved_penalty=penalty)


class BackhaulProfitTest(unittest.TestCase):
    def test_keep_profitable_order_without_loss_making_detour(self):
        inst = instance([(1, 20), (2, 5)])
        for iterations in (0, 100):
            result = solver.solve(inst, max_iter=iterations, seed=7)
            self.assertEqual(result['best'].routes, [[0, 1]])
            self.assertEqual(result['pool'][0].unserved, {1})

    def test_empty_return_beats_loss(self):
        self.assertEqual(solver.solve(instance([(2, 5)]), max_iter=20)['best'].routes, [[]])

    def test_shared_detour_can_pay_for_itself(self):
        self.assertEqual(solver.initial_solution(instance([(2, 25), (2, 25)])).unserved, set())

    def test_default_planner_still_prioritizes_service(self):
        self.assertEqual(solver.initial_solution(instance([(1, 20), (2, 5)], None)).unserved, set())


if __name__ == '__main__':
    unittest.main()
