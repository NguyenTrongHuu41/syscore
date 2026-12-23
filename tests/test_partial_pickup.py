import unittest
from decimal import Decimal as D
from unittest.mock import Mock

from fastapi import HTTPException
from pydantic import ValidationError

from app.api import StopDone, complete_stop
from app.pickup import allocate


class PartialPickupTests(unittest.TestCase):
    def setUp(self):
        self.order = dict(order_id=5, order_code="DH-0005", version=3, status="Đang lấy hàng", load_status="Chờ bốc",
                          weight_kg=D('10'), volume_m3=D('2.37'), quantity=D('3'), freight_price=D('1001'), other_revenue=D('11'))
        self.stop = dict(stop_id=3, trip_id=1, order_id=5, driver_user=7, trip_status="Đang vận chuyển",
                         stop_type="Lấy hàng", sequence_no=2, result=None)
        self.conn = Mock()
        self.conn.execute.side_effect = self.query
        self.writes = []

    def query(self, sql, args=()):
        self.assertEqual(sql.count('%s'), len(args))
        row = None
        if sql.startswith('SELECT s.*'):
            row = self.stop
        elif sql.startswith('SELECT o.*'):
            row = self.order
        elif sql.startswith('SELECT status'):
            row = self.order
        elif not sql.startswith('SELECT'):
            self.writes.append((sql, args))
            if sql.startswith('INSERT INTO Orders'):
                row = dict(order_id=8, order_code=args[0])
            if sql.startswith('UPDATE Trip_Stops SET actual_arrival'):
                self.stop['result'] = args[0]
        result = Mock()
        result.fetchone.return_value = row
        return result

    def complete(self, **fields):
        return complete_stop(3, StopDone(**fields), {'user_id': 7}, self.conn)

    def test_split_preserves_totals_and_keeps_delivery_active_on_retry(self):
        fields = dict(result='Một phần', picked_weight_kg='3.35', fail_reason='Chưa đủ hàng')
        response = self.complete(**fields)
        self.assertEqual(response['remaining_weight_kg'], D('6.65'))
        self.assertEqual(response['remainder_order_id'], 8)
        child = next(args for sql, args in self.writes if sql.startswith('INSERT INTO Orders'))
        parent = next(args for sql, args in self.writes if sql.startswith('UPDATE Orders SET original'))
        self.assertEqual(parent[:5], (D('3.35'), D('.79'), 1, 335, 4))
        self.assertEqual(child[1:6], (2, D('6.65'), D('1.58'), 666, 7))
        self.assertFalse(any('is_active=false' in sql or 'actual_revenue=' in sql for sql, _ in self.writes))
        self.assertTrue(any("load_status='Đã bốc'" in sql for sql, _ in self.writes))
        count = len(self.writes)
        with self.assertRaises(HTTPException) as error:
            self.complete(**fields)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(len(self.writes), count)

    def test_invalid_weight_or_wrong_stop_does_not_write(self):
        for value in (0, -1, 10, 12, '1.001', 'NaN', True, None):
            with self.subTest(value=value), self.assertRaises((ValidationError, HTTPException)):
                self.complete(result='Một phần', picked_weight_kg=value, fail_reason='Thiếu hàng')
        with self.assertRaises(HTTPException):
            self.complete(result='Một phần', delivered_weight_kg=3, fail_reason='Thiếu hàng')
        with self.assertRaises(HTTPException):
            self.complete(result='Một phần', picked_weight_kg=3, fail_reason=' ')
        with self.assertRaises(HTTPException):
            self.complete(result='Thành công', picked_weight_kg=3)
        self.assertFalse(self.writes)

    def test_small_volume_and_nullable_freight(self):
        self.order.update(volume_m3=D('.02'), quantity=D('1'), freight_price=None)
        picked, rest = allocate(self.order, D('.01'))
        self.assertEqual(picked['volume_m3'], rest['volume_m3'])
        self.assertEqual(picked['quantity'] + rest['quantity'], 1)
        self.assertIsNone(rest['freight_price'])
        self.order['volume_m3'] = D('.01')
        with self.assertRaises(HTTPException):
            allocate(self.order, D('2'))

    def test_delivery_cannot_exceed_picked_weight_and_uses_only_split_revenue(self):
        self.order.update(allocate(self.order, D('3.35'))[0], status='Đang giao hàng', load_status='Đã bốc')
        self.stop['stop_type'] = 'Giao hàng'
        with self.assertRaises(HTTPException):
            self.complete(result='Một phần', delivered_weight_kg=4, fail_reason='Thiếu hàng')
        self.complete(result='Thành công')
        revenue = next(args[0] for sql, args in self.writes if 'actual_revenue=' in sql)
        self.assertEqual(revenue, 339)
