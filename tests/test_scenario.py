import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scenario


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        self.base = scenario.ROOT / '.data' / ('test-scenario-' + uuid4().hex)
        self.base.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.base)
        base = patch.object(scenario, 'BASE', self.base)
        base.start()
        self.addCleanup(base.stop)

    def test_rejects_aliases_and_unowned_directories(self):
        for name in ('', '.', '..', '../test', r'..\pgdata', 'CASE', 'a b', 'a' * 33):
            with self.assertRaises(ValueError):
                scenario.scenario_path(name)
        other = self.base / 'demo-other'
        other.mkdir()
        with self.assertRaises(ValueError):
            scenario.prepare('other')
        self.assertFalse(list(other.iterdir()))

    def test_ignores_operating_configuration_and_reopens_own_key(self):
        with patch.dict(os.environ, dict.fromkeys(('DATABASE_URL', 'ADMIN_DATABASE_URL', 'PGHOSTADDR',
                            'JWT_SECRET', 'ENC_KEY', 'GEOCODER_URL', 'OSRM_URL', 'UPLOAD_DIR'), 'forbidden')):
            first = scenario.prepare('a')
            key = os.environ['ENC_KEY']
            self.assertNotIn('forbidden', os.environ.values())
            self.assertEqual(os.environ['OSRM_URL'], '')
            self.assertEqual(Path(os.environ['UPLOAD_DIR']), first / 'uploads')
            self.assertNotEqual(first, scenario.prepare('b'))
            self.assertNotEqual(key, os.environ['ENC_KEY'])
            self.assertEqual(first, scenario.prepare('a'))
            self.assertEqual(key, os.environ['ENC_KEY'])

    @unittest.skipUnless(os.getenv('VT_TEST_SCENARIO') == '1', 'Opt-in embedded PostgreSQL')
    def test_local_demo_identity_and_report(self):
        code = '''
import datetime, io, sys, scenario, openpyxl
from fastapi.testclient import TestClient
scenario.BASE = scenario.Path(sys.argv[1])
app = scenario.application('fixture')
with TestClient(app) as client:
    login = client.post('/api/auth/login', json={'username': 'quanly', 'password': 'Demo@123'})
    assert login.status_code == 200, login.text
    client.headers['Authorization'] = 'Bearer ' + login.json()['token']
    assert client.get('/api/me').json()['scenario'] == 'fixture'
    orders = client.get('/api/orders')
    assert orders.status_code == 200, orders.text
    assert orders.headers['X-VT-Scenario'] == 'fixture'
    assert orders.headers['X-VT-Source'] == 'simulated'
    today = datetime.date.today().isoformat()
    params = dict(indicators='COST', date_from=today, date_to=today)
    report = client.get('/api/reports/run', params=params)
    assert report.status_code == 200, report.text
    assert 'fixture' in report.json()['notes'][0]
    export = client.get('/api/reports/export', params=params)
    assert export.status_code == 200, export.text
    title = openpyxl.load_workbook(io.BytesIO(export.content)).active['A1'].value
    assert 'GIẢ LẬP' in title and 'fixture' in title
app.state.scenario_guard.close()
'''
        subprocess.run([sys.executable, '-X', 'utf8', '-c', code, str(self.base)],
                       cwd=scenario.ROOT, check=True, timeout=120,
                       env={**os.environ, 'DATABASE_URL': 'invalid', 'PGHOSTADDR': 'invalid'})
