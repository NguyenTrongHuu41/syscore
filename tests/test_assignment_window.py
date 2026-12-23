import datetime as dt
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from backend.app import logic


class FakeConn:
    def __init__(self, previous=None, following=None):
        self.rows = [previous, following]

    def execute(self, query, params):
        return FakeResult(self.rows.pop(0))


class FakeResult:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class AssignmentWindowTests(unittest.TestCase):
    def test_checks_both_adjacent_trips_and_rejects_insufficient_travel_time(self):
        start = dt.datetime(2026, 1, 1, 10, tzinfo=dt.timezone.utc)
        end = start + dt.timedelta(hours=2)
        previous = dict(trip_code='P-1', end_location_id=1,
                        planned_end=start - dt.timedelta(minutes=20), actual_end=None)
        following = dict(trip_code='N-1', start_location_id=4,
                         planned_start=end + dt.timedelta(minutes=20), actual_start=None)
        conn = FakeConn(previous, following)
        veh, drv = dict(vehicle_id=10), dict(driver_id=20)

        with patch('backend.app.planner.build_matrix', return_value=({1: 0, 2: 1}, None, [[0, 15], [15, 0]])) as matrix:
            logic._validate_assignment_window(conn, veh, drv, 2, 3, (start, end))
            self.assertEqual(matrix.call_count, 2)

        conn = FakeConn(previous, following)
        with patch('backend.app.planner.build_matrix', return_value=({1: 0, 2: 1}, None, [[0, 25], [25, 0]])):
            with self.assertRaises(HTTPException):
                logic._validate_assignment_window(conn, veh, drv, 2, 3, (start, end))

    def test_missing_adjacent_endpoint_is_rejected_conservatively(self):
        start = dt.datetime(2026, 1, 1, 10, tzinfo=dt.timezone.utc)
        previous = dict(trip_code='P-1', end_location_id=None,
                        planned_end=start - dt.timedelta(minutes=20), actual_end=None)
        with self.assertRaises(HTTPException):
            logic._validate_assignment_window(FakeConn(previous), dict(vehicle_id=1),
                                              dict(driver_id=2), 3, 4,
                                              (start, start + dt.timedelta(hours=1)))
