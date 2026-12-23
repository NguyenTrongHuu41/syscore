import datetime as dt
import unittest
from unittest.mock import patch

from backend.app import logic


class RouteTests(unittest.TestCase):
    def test_empty_distance_before_between_and_after_orders(self):
        a, b = [dict(order_id=i, weight_kg=i * 10, volume_m3=1) for i in (1, 2)]
        legs = [(i, i + 1, k, 1) for i, k in enumerate([2, 10, 3, 11, 4])]
        for orders, expected in [([a, a, b, b], (20, -1)), ([a, b, a, b], (30, 2))]:
            plan = [dict(stop_type='Lấy hàng' if o not in orders[:i] else 'Giao hàng', order=o)
                    for i, o in enumerate(orders)] + [dict(stop_type='Kết thúc', order=None)]
            self.assertEqual(logic.route_metrics(dict(legs=legs, plan=plan), 8), expected)

    def test_manual_route_can_unload_before_next_pickup(self):
        now = dt.datetime(2026, 1, 1, tzinfo=logic.hos.LOCAL)
        limit = now + dt.timedelta(hours=9)
        orders = [dict(order_id=i, pickup_location_id=1, delivery_location_id=2,
                       pickup_from=now, pickup_to=limit, delivery_from=now, delivery_to=limit,
                       weight_kg=700, volume_m3=4, pickup_service_min=1, delivery_service_min=1)
                  for i in range(5)]
        with patch.object(logic.hos, 'params', return_value=dict(cont=240, brk=15, day=600, rest=720)), \
             patch.object(logic, 'distance', side_effect=lambda _, a, b: (abs(a-b), abs(a-b))):
            for n in (2, 5):
                for capacity in [(1000, 50), (5000, 5)]:
                    route = logic.best_sequence(None, 1, orders[:n], now, capacity=capacity)
                    self.assertEqual([s['location_id'] for s in route['plan']], [1, 2] * n)
            self.assertIsNone(logic.best_sequence(None, 1, orders, now, capacity=(699, 5)))

    def test_manual_routes_respect_time_windows(self):
        now = dt.datetime(2026, 1, 1, tzinfo=logic.hos.LOCAL)
        limit = now + dt.timedelta(hours=9)
        orders = [dict(order_id=i, pickup_location_id=2*i-1, delivery_location_id=2*i,
                       pickup_from=now, pickup_to=limit, delivery_from=now, delivery_to=limit,
                       pickup_service_min=1, delivery_service_min=1) for i in range(1, 9)]
        with patch.object(logic.hos, 'params', return_value=dict(cont=240, brk=15, day=600, rest=720)), \
             patch.object(logic, 'distance', side_effect=lambda _, a, b: (abs(a-b), abs(a-b))):
            for n in range(5, 9):
                route = logic.best_sequence(None, 0, orders[:n], now)
                self.assertEqual([s['location_id'] for s in route['plan']], list(range(1, 2*n+1)))
            orders[-1]['delivery_to'] = now + dt.timedelta(minutes=1)
            self.assertIsNone(logic.best_sequence(None, 0, orders, now))
