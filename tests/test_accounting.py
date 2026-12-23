import datetime as dt
import io
import os
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app import accounting, finance, reports


class AccountingTests(unittest.TestCase):
    def setUp(self):
        self.start = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
        self.end = self.start + dt.timedelta(minutes=10)
        self.points = [dict(recorded_at=self.start + dt.timedelta(minutes=i * 5), latitude=0, longitude=i * .01) for i in range(3)]

    def test_gps_interpolates_stop_and_conserves_distance(self):
        track = accounting.gps_track(self.points, self.start, self.end)
        legs = accounting.gps_legs(track, [{'actual_arrival': self.start + dt.timedelta(seconds=150)}, {'actual_arrival': self.end}], self.start, self.end)
        self.assertAlmostEqual(legs[0][0], .56)
        self.assertAlmostEqual(sum(km for km, _ in legs), 2.22)
        self.assertEqual(accounting.gps_legs(track, [{'actual_arrival': None}], self.start, self.end), [])

    def test_sparse_stale_and_impossible_tracks_rejected(self):
        self.assertIsNone(accounting.gps_track(self.points[:2], self.start, self.end))
        self.assertIsNone(accounting.gps_track(self.points, self.start, self.end + dt.timedelta(minutes=20)))
        self.points[1]['longitude'] = 3
        self.assertIsNone(accounting.gps_track(self.points, self.start, self.end))

    def test_finish_fallback_returns_ledger_total_not_estimate(self):
        conn = MagicMock()
        conn.execute.return_value.fetchone.return_value = {'total_distance_km': 25, 'fuel_norm_l_per_100km': 20, 'cost_per_km': 100}
        with patch.object(finance, 'record_route', return_value=None), patch.object(finance, 'cat_ids', return_value={'FUEL': 1, 'DRV': 2, 'WEAR': 3}), patch.object(finance, 'refresh_actual', return_value={'cost': 501}):
            result = finance.close_accounts(conn, {'trip_id': 1, 'actual_start': self.start, 'vehicle_id': 2, 'direction': 'đi'}, self.end, 1)
        self.assertEqual((result['distance_source'], result['distance_km'], result['cost']), ('Ước tính', 25, 501))

    def test_exports_show_unallocated_and_source(self):
        import openpyxl
        rep = {'filters': {'date_from': '2026-01-01', 'date_to': '2026-01-02'}, 'group_label': None, 'group': 'none',
               'columns': [{'code': 'COST', 'name': 'Chi phí', 'unit': 'VND'}], 'rows': [{'key': 'Tổng', 'COST': 100}],
               'notes': ['Ước tính', 'Chưa phân bổ: 50 ₫']}
        ws = openpyxl.load_workbook(io.BytesIO(reports.to_xlsx('Báo cáo', rep))).active
        self.assertTrue(set(rep['notes']).issubset({c.value for c in ws['A']}))
        self.assertTrue(reports.to_pdf('Báo cáo', rep).startswith(b'%PDF'))


@unittest.skipUnless(os.getenv('ACCOUNTING_TEST_DSN'), 'Opt-in PostgreSQL connection for read-only fixture queries')
class ReportSQLTests(unittest.TestCase):
    def test_active_orders_shared_legs_and_missing_data(self):
        import psycopg
        from psycopg.rows import dict_row
        fixture = """WITH trips(trip_id,trip_code,direction,status,actual_start,planned_start,vehicle_id,driver_id) AS
            (VALUES (1,'CD','đi','Hoàn thành',date '2026-01-01',date '2026-01-01',1,1)),
            vehicles(vehicle_id,plate_no,max_payload_kg,vehicle_type_id) AS (VALUES(1,'XE',5000,1)),
            vehicle_types(vehicle_type_id,name) AS (VALUES(1,'A')),drivers(driver_id,full_name) AS (VALUES(1,'D')),
            economic_results(trip_id,nature,total_cost,revenue) AS (VALUES(1,'Thực tế',115::numeric,500)),
            routes(trip_id,route_id,route_type,total_distance_km) AS (VALUES(1,1,'Thực tế',30)),
            result_vehicles(result_id,backhaul_trip_id) AS (VALUES(1,0)),optimization_results(result_id,empty_km_saved) AS (VALUES(1,0)),
            trip_orders(trip_id,order_id,is_active,actual_revenue) AS (VALUES(1,1,true,100),(1,2,true,400),(1,3,false,800)),
            orders(order_id,customer_id,weight_kg,delivery_to,freight_price,other_revenue) AS
             (VALUES(1,10,1000,now(),200,0),(2,20,2000,now(),400,0),(3,10,1000,now(),800,0)),
            trip_stops(trip_id,order_id,stop_type,result,sequence_no,picked_weight_kg,actual_arrival) AS
             (VALUES(1,1,'Lấy hàng','Thành công',2,1000,now()),(1,2,'Lấy hàng','Thành công',3,2000,now()),
              (1,1,'Giao hàng','Một phần',4,NULL,now()),(1,2,'Giao hàng','Thành công',5,NULL,now())),
            route_details(route_id,sequence_no,distance_km) AS (VALUES(1,2,10::numeric),(1,3,10),(1,4,10)),
            costs(trip_id,customer_id,amount,nature) AS (VALUES(1,10,15::numeric,'Thực tế'),(1,NULL,100,'Thực tế')), """
        day = dt.date(2026, 1, 1)
        with psycopg.connect(os.environ['ACCOUNTING_TEST_DSN'], row_factory=dict_row) as conn:
            def query(customer, data=fixture):
                cte, args = reports._cte(reports.Filt(date_from=day, date_to=day, customer_id=customer))
                return conn.execute(data + cte.removeprefix('WITH ') + 'SELECT * FROM t', args).fetchone()
            a, b = query(10), query(20)
            self.assertEqual((a['n_orders'], a['a_rev'], a['tonne_km'], a['a_cost']), (1, 100, 20, Decimal('48.33')))
            self.assertEqual(a['a_cost'] + b['a_cost'], 115)
            missing = query(10, fixture.replace(',(1,4,10)', ''))
            self.assertEqual((missing['a_cost'], missing['unallocated_cost']), (15, 100))


if __name__ == '__main__':
    unittest.main()
