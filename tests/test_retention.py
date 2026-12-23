import datetime as dt
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException, Response

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app import retention as rt


class SyntheticDB:
    def __init__(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
            CREATE TABLE System_Settings(tenant_id, setting_key, setting_value);
            INSERT INTO System_Settings VALUES (2,'retention_gps_days','90'), (1,'retention_gps_days','7.0');
            CREATE TABLE Vehicle_Positions(tenant_id, position_id, recorded_at, latitude);
            CREATE TABLE Integration_Logs(tenant_id, log_id, requested_at);
            CREATE TABLE Audit_Logs(tenant_id, log_id, logged_at);
        ''')

    def execute(self, sql, args):
        params = tuple(str(x) if isinstance(x, dt.datetime) else x for x in args)
        return self.db.execute(sql.replace('%s', '?'), params)


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.conn = SyntheticDB()
        self.addCleanup(self.conn.db.close)
        self.user = {'tenant_id': 1, 'user_id': 5}
        self.now = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
        clock = patch.object(rt, 'dt', wraps=dt).start()
        self.addCleanup(patch.stopall)
        clock.datetime.now.return_value = self.now
        clock.timedelta = dt.timedelta

    def test_tenant_and_strict_boundary(self):
        for tenant, age in [(2, 100), (1, 7), (1, 8)]:
            self.conn.execute('INSERT INTO Vehicle_Positions VALUES (?, ?, ?, 1)',
                              (tenant, age, self.now - dt.timedelta(days=age)))
        report = rt.retention(Response(), self.user, self.conn)
        self.assertEqual(report['mode'], 'alert_only')
        self.assertEqual([(r['days'], r['overdue'], r['alert']) for r in report['items']],
                         [(1825, 0, False), (180, 0, False), (7, 1, True)])

    @patch.object(rt, 'audit')
    def test_export_is_bounded_scoped_and_non_destructive(self, audit):
        db = self.conn.db
        db.executemany('INSERT INTO Vehicle_Positions VALUES (?, ?, ?, 10)',
                       [(2, 0, '2000-01-01')] + [(1, i, '2020-01-01') for i in range(1, 1002)])
        result = rt.export_metadata('gps', Response(), self.user, self.conn)
        self.assertTrue(result['truncated'])
        self.assertEqual([dict(r) for r in result['records']],
                         [{'id': i, 'recorded_at': '2020-01-01'} for i in range(1, 1001)])
        self.assertEqual(db.execute('SELECT count(*) FROM Vehicle_Positions').fetchone()[0], 1002)
        audit.assert_called_once()

    def test_bad_setting_blocks_export(self):
        self.conn.db.execute("UPDATE System_Settings SET setting_value='0' WHERE tenant_id=1")
        with self.assertRaises(HTTPException) as error:
            rt.export_metadata('gps', Response(), self.user, self.conn)
        self.assertEqual(error.exception.status_code, 409)
