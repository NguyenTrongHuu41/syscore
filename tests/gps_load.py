"""Được gọi sau khi perf.seed xác minh cụm PostgreSQL benchmark."""
import datetime as dt
import json
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import psycopg


def measure(base, login, seconds):
    root = Path(__file__).resolve().parents[1]
    with psycopg.connect(os.environ['ADMIN_DATABASE_URL'], autocommit=True) as db, httpx.Client(base_url=base, timeout=30, trust_env=False) as client:
        if Path(db.execute('SHOW data_directory').fetchone()[0]).resolve() != (root / '.data' / 'benchmark' / 'pgdata').resolve():
            raise RuntimeError('Sai cụm benchmark')
        def post(path, headers, data):
            response = client.post(path, headers=headers, json=data)
            response.raise_for_status()
            return response.json()

        reader = login()
        fleet = login('doixe')
        vehicle = db.execute('SELECT vehicle_id FROM Vehicles ORDER BY vehicle_id LIMIT 1').fetchone()[0]
        post('admin/gps/devices', fleet, {'device_uid': 'PERF-GPS', 'vehicle_id': vehicle})
        key = post('admin/gps/keys', login('admin'), {'label': 'GPS benchmark'})['api_key']
        headers = {'X-Api-Key': key}
        paths = {'dashboard': 10000, 'trips?page=1': 2000, 'orders?page=1&page_size=25': 2000}
        for path in paths:
            client.get(path, headers=reader).raise_for_status()

        def reads(start, duration):
            stats = {path: [] for path in paths}
            while time.monotonic() < start + duration:
                for path in paths:
                    t = time.monotonic()
                    client.get(path, headers=reader).raise_for_status()
                    stats[path].append((time.monotonic() - t) * 1000)
                time.sleep(0.1)
            return {path: {'count': len(samples), 'p95_ms': round(sorted(samples)[math.ceil(len(samples)*.95)-1], 2)} for path, samples in stats.items()}

        baseline = reads(time.monotonic(), min(seconds, 30))
        report = {'scope': 'Loopback, 10.000 đơn, một thiết bị phát lại theo lô, một luồng đọc', 'baseline': baseline, 'runs': []}
        for rate, duration in [(100, seconds), (500, min(seconds, 300)), (1000, min(seconds, 30))]:
            stamp = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=rate//100)
            batch = [{'device_uid': 'PERF-GPS', 'lat': 21.04, 'lon': 105.88, 'speed_kmh': 40} for _ in range(rate//5)]
            accepted = 0
            with ThreadPoolExecutor(1) as pool:
                start = time.monotonic()
                future = pool.submit(reads, start, duration)
                for tick in range(5 * duration):
                    time.sleep(max(0, start + tick / 5 - time.monotonic()))
                    for i, point in enumerate(batch):
                        point['ts'] = (stamp + dt.timedelta(milliseconds=tick*len(batch)+i)).isoformat()
                    result = post('gps/ingest', headers, {'positions': batch})
                    accepted += result['accepted']
                elapsed = max(duration, time.monotonic() - start)
                stats = future.result()
            count, wrong_trip = db.execute('SELECT count(*),count(trip_id) FROM Vehicle_Positions WHERE vehicle_id=%s AND recorded_at>=%s AND recorded_at<%s', (vehicle, stamp, stamp + dt.timedelta(milliseconds=rate*duration))).fetchone()
            for path, s in stats.items():
                s['limit_ms'] = round(min(paths[path], baseline[path]['p95_ms'] * 1.2), 2)
                s['within_limit'] = s['p95_ms'] <= s['limit_ms']
            replay = post('gps/ingest', headers, {'positions': batch})
            ok = accepted == count == rate * duration and not wrong_trip and replay['accepted'] == 0 and len(replay['rejected']) == len(batch)
            row = dict(target=rate, seconds=duration, accepted=accepted, stored=count, per_second=round(accepted/elapsed, 2), integrity=ok, reads=stats, passed=ok and elapsed == duration and all(s['within_limit'] for s in stats.values()))
            print(row, flush=True)
            report['runs'].append(row)
            (root / 'tests' / 'gps_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
            if not ok: raise RuntimeError('Đối soát GPS không khớp')
        if not all(r['passed'] for r in report['runs']): raise SystemExit('Có mức tải không đạt, xem gps_report.json')
