"""Quãng đường GPS của chuyến và từng chặng, không thay thế chặng thiếu bằng kế hoạch."""
from bisect import bisect_left
from .core import haversine


def gps_track(points, start, end):
    # Phủ ít nhất 90% chuyến, cách mỗi đầu tối đa 5 phút; loại mất tín hiệu và bước nhảy.
    if len(points) < 3 or end <= start:
        return None
    times = [p['recorded_at'] for p in points]
    if not start <= times[0] < times[-1] <= end or times[-1] - times[0] < (end - start) * .9:
        return None
    if max(times[0] - start, end - times[-1]).total_seconds() > 300:
        return None
    distances = [0.0]
    coords = [(float(p['latitude']), float(p['longitude'])) for p in points]
    for i in range(1, len(times)):
        seconds = (times[i] - times[i - 1]).total_seconds()
        km = haversine(coords[i - 1], coords[i])
        if not 0 < seconds <= 600 or km * 3600 > 150 * seconds:
            return None
        distances.append(distances[-1] + km)
    if round(distances[-1], 2) > 0:
        return times, distances


def gps_legs(track, stops, start, end):
    times, distances = track
    last, previous = start, 0
    legs = []
    for stop in stops:
        arrival = stop['actual_arrival']
        if arrival is None or not last <= arrival <= end:
            return []
        i = bisect_left(times, arrival)
        if i == 0:
            km = 0
        elif i == len(times):
            km = distances[-1]
        else:
            fraction = (arrival - times[i - 1]) / (times[i] - times[i - 1])
            km = distances[i - 1] + fraction * (distances[i] - distances[i - 1])
        cumulative = round(km * 100)
        legs.append(((cumulative - previous) / 100, round((arrival - last).total_seconds() / 60)))
        last, previous = arrival, cumulative
    return legs


def record_route(conn, trip, end, minutes):
    tid, start = trip['trip_id'], trip['actual_start']
    points = conn.execute("""SELECT latitude,longitude,recorded_at FROM Vehicle_Positions
        WHERE trip_id=%s AND vehicle_id=%s AND data_source='Thực tế' AND recorded_at BETWEEN %s AND %s
        ORDER BY recorded_at""", (tid, trip['vehicle_id'], start, end)).fetchall()
    track = gps_track(points, start, end)
    if not track:
        return None
    km = round(track[1][-1], 2)
    route = conn.execute("""INSERT INTO Routes(owner_type,trip_id,route_type,total_distance_km,total_duration_min,created_at)
        VALUES('Chuyến',%s,'Thực tế',%s,%s,now()) RETURNING route_id""", (tid, km, minutes)).fetchone()
    stops = conn.execute("""SELECT sequence_no,location_id,actual_arrival,stop_type,order_id FROM Trip_Stops
        WHERE trip_id=%s AND stop_type<>'Xuất phát' ORDER BY sequence_no""", (tid,)).fetchall()
    origin = trip['start_location_id']
    for stop, (distance, duration) in zip(stops, gps_legs(track, stops, start, end)):
        conn.execute("""INSERT INTO Route_Details(route_id,sequence_no,from_location_id,to_location_id,distance_km,duration_min,stop_type,order_id)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""", (route['route_id'], stop['sequence_no'] - 1, origin, stop['location_id'], distance, duration, stop['stop_type'], stop['order_id']))
        origin = stop['location_id']
    return km
