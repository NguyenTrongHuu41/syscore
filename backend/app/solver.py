"""Bộ tối ưu tuyến cho bài toán lấy–giao hàng có khung giờ, nhiều xe, tải trọng và giờ nghỉ tài xế
(Pickup-and-Delivery Problem with Time Windows – PDPTW).

Thuật toán: ALNS – Adaptive Large Neighbourhood Search (Ropke & Pisinger, Transportation Science 40(4), 2006):
  - Dựng nghiệm đầu bằng chèn regret-2.
  - Phá: ngẫu nhiên / tệ nhất / liên quan (Shaw) / xóa cả tuyến.
  - Sửa: chèn tham lam / regret-2 / regret-3.
  - Chấp nhận bằng mô phỏng luyện kim (simulated annealing), trọng số toán tử tự thích nghi.
Mô-đun này thuần Python (chỉ dùng thư viện chuẩn), không đụng cơ sở dữ liệu; dữ liệu vào là ma trận khoảng cách/thời gian.

Quy ước thời gian: mọi mốc là số phút (float) tính từ một gốc tùy chọn do bên gọi chọn.
Mỗi điểm dừng mã hóa thành số nguyên: 2*k = lấy đơn k, 2*k+1 = giao đơn k.
Mô phỏng giờ nghỉ trùng với logic.simulate (nghỉ 15 phút mỗi 4 giờ lái, nghỉ qua đêm khi hết giờ làm/ngày)."""
import math, random, time


class Inst:
    """orders: list dict {pl,dl (chỉ số địa điểm), pf,pt,df,dt (phút), ps,ds (phút phục vụ), w,v, rev}
    vehicles: list dict {start,end (chỉ số địa điểm), t0, cap_w, cap_v, c_km, c_min, max_orders, ok:set(chỉ số đơn)}
    km, mn: ma trận [i][j]; hp: {cont,brk,day,rest}; objective: 'Lợi nhuận'|'Chi phí'|'Quãng đường'|'Thời gian'."""

    def __init__(self, orders, vehicles, km, mn, hp, objective="Lợi nhuận", unserved_penalty=None):
        self.o, self.v, self.km, self.mn, self.hp = orders, vehicles, km, mn, hp
        self.obj = objective
        self.n, self.m = len(orders), len(vehicles)
        money = objective in ("Lợi nhuận", "Chi phí")
        self.pen_base = unserved_penalty if unserved_penalty is not None else (5_000_000.0 if money else 10_000.0)
        self.pen = [self.pen_base + (o["rev"] if objective == "Lợi nhuận" else 0.0) for o in orders]
        self._memo = {}
        self.backhaul = (objective == "Lợi nhuận" and unserved_penalty == 0 and
                         self.m == 1 and vehicles[0]["end"] is not None)

    # ---- mô phỏng một tuyến: trả (giá trị mục tiêu của tuyến, km, phút làm việc, thời điểm kết thúc) hoặc None ----
    def route_eval(self, vi, route):
        key = (vi, tuple(route))
        r = self._memo.get(key, 0)
        if r != 0: return r
        r = self._eval(vi, route)
        if len(self._memo) > 400_000: self._memo.clear()
        self._memo[key] = r
        return r

    def _eval(self, vi, route):
        V = self.v[vi]; hp = self.hp
        cont, brk, day, rest = hp["cont"], hp["brk"], hp["day"], hp["rest"]
        km_m, mn_m, O = self.km, self.mn, self.o
        cur = V["start"]; t = t0 = V["t0"]; since = 0; worked = 0.0; rests = 0.0; km = 0.0
        w = v = 0.0; cw, cv = V["cap_w"], V["cap_v"]
        for s in route:
            k = s >> 1; o = O[k]
            if s & 1:
                loc, a, b, svc = o["dl"], o["df"], o["dt"], o["ds"]; w -= o["w"]; v -= o["v"]
            else:
                loc, a, b, svc = o["pl"], o["pf"], o["pt"], o["ps"]; w += o["w"]; v += o["v"]
                if w > cw + 1e-9 or v > cv + 1e-9: return None
            m0 = mn_m[cur][loc]; km += km_m[cur][loc]
            nb = max(0, (since + m0 - 1) // cont)
            since = since + m0 - nb * cont
            mins = m0 + nb * brk
            while worked + mins > day:                       # hết giờ làm trong ngày: nghỉ qua đêm
                avail = day - worked if day > worked else 0
                t += avail; mins -= avail; t += rest; rests += rest; worked = 0.0
            t += mins; worked += mins
            if t < a:
                wait = a - t
                if wait >= rest: rests += wait; worked = 0.0; t = a
                else:
                    while worked + wait > day:
                        avail = day - worked if day > worked else 0
                        t += avail; wait -= avail; t += rest; rests += rest; worked = 0.0
                    t += wait; worked += wait
            if t > b: return None
            mins = svc
            while worked + mins > day:
                avail = day - worked if day > worked else 0
                t += avail; mins -= avail; t += rest; rests += rest; worked = 0.0
            t += mins; worked += mins
            cur = loc
            if svc >= brk: since = 0
        fin = V["end"]
        if fin is not None and fin != cur:
            m0 = mn_m[cur][fin]; km += km_m[cur][fin]
            nb = max(0, (since + m0 - 1) // cont)
            mins = m0 + nb * brk
            while worked + mins > day:
                avail = day - worked if day > worked else 0
                t += avail; mins -= avail; t += rest; rests += rest; worked = 0.0
            t += mins; worked += mins
        if t >= V.get('deadline', math.inf) and not inst.backhaul: return None
        work_min = (t - t0) - rests
        if work_min > V.get("budget", 1e18): return None      # hết ngân sách giờ làm trong tuần của tài xế
        if self.obj == "Quãng đường": val = km
        elif self.obj == "Thời gian": val = work_min
        else: val = km * V["c_km"] + work_min * V["c_min"]
        return (val, km, work_min, t)


def _cost(inst, vi, route):
    if not route and not inst.backhaul: return 0.0
    r = inst.route_eval(vi, route)
    return r[0] if r else None


class Solution:
    __slots__ = ("routes", "unserved", "cost", "obj")

    def __init__(self, m):
        self.routes = [[] for _ in range(m)]; self.unserved = set(); self.cost = [0.0] * m; self.obj = 0.0

    def copy(self):
        s = Solution(len(self.routes)); s.routes = [r[:] for r in self.routes]; s.unserved = set(self.unserved)
        s.cost = self.cost[:]; s.obj = self.obj
        return s

    def sig(self):
        return frozenset((vi, frozenset(s >> 1 for s in r)) for vi, r in enumerate(self.routes) if r)


def _objective(inst, sol):
    if inst.backhaul:
        served = {s >> 1 for route in sol.routes for s in route if not s & 1}
        return sum(sol.cost) - sum(inst.o[k]['rev'] for k in served)
    return sum(sol.cost) + sum(inst.pen[k] for k in sol.unserved)


def _best_insertion(inst, sol, vi, k, rng=None, noise=0.0):
    """Vị trí chèn đơn k vào tuyến xe vi rẻ nhất: (delta, i, j) hoặc None."""
    if k not in inst.v[vi]["ok"]: return None
    route = sol.routes[vi]
    if len(route) // 2 >= inst.v[vi]["max_orders"]: return None
    base = sol.cost[vi]; best = None; L = len(route); p, d = 2 * k, 2 * k + 1
    for i in range(L + 1):
        for j in range(i, L + 1):
            new = route[:i] + [p] + route[i:j] + [d] + route[j:]
            r = inst.route_eval(vi, new)
            if r is None:
                continue
            delta = r[0] - base - (inst.o[k]['rev'] if inst.backhaul else 0.0)
            if noise: delta += noise * rng.uniform(-1, 1) * (abs(delta) + 1.0)      # nhiễu để khám phá thứ tự chèn khác
            if best is None or delta < best[0]: best = (delta, i, j)
    return best


def _apply(inst, sol, vi, k, i, j):
    r = sol.routes[vi]
    sol.routes[vi] = r[:i] + [2 * k] + r[i:j] + [2 * k + 1] + r[j:]
    sol.cost[vi] = inst.route_eval(vi, sol.routes[vi])[0]
    sol.unserved.discard(k)


def _trim_backhaul(inst, sol):
    # Tối ưu tập đơn đã chèn; chỉ chấp nhận bỏ đơn làm giảm mục tiêu mạng.
    while sol.routes[0]:
        best_gain, drop = 0.0, None
        for s in sol.routes[0]:
            if s & 1: continue
            k = s >> 1
            rest = [stop for stop in sol.routes[0] if stop >> 1 != k]
            cost = _cost(inst, 0, rest)
            if cost is None: continue
            gain = sol.cost[0] - cost - inst.o[k]['rev']
            if gain > best_gain:
                best_gain, drop = gain, k
        if drop is None:
            break
        _remove(inst, sol, [drop])


def _repair(inst, sol, order_ids, rng, regret, noise=0.0):
    """Chèn lại các đơn chưa phục vụ: regret=1 là tham lam; 2/3 là regret-k."""
    pending = set(order_ids)
    if regret == 0:                                # chèn lần lượt theo thứ tự ngẫu nhiên (khám phá)
        seq = list(pending); rng.shuffle(seq)
        for k in seq:
            best = None
            for vi in range(inst.m):
                b = _best_insertion(inst, sol, vi, k)
                if b and (best is None or b[0] < best[0]): best = (b[0], vi, b[1], b[2])
            if best:
                _apply(inst, sol, best[1], k, best[2], best[3])
                if inst.backhaul: _trim_backhaul(inst, sol)
            else: sol.unserved.add(k)
        sol.obj = _objective(inst, sol); return
    cache = {}                                   # (k,vi) -> best insertion
    dirty = set(range(inst.m))
    while pending:
        cands = []
        for k in list(pending):
            opts = []
            for vi in range(inst.m):
                if noise or (k, vi) not in cache or vi in dirty: cache[(k, vi)] = _best_insertion(inst, sol, vi, k, rng, noise)
                b = cache[(k, vi)]
                if b: opts.append((b[0], vi, b[1], b[2]))
            if not opts:
                pending.discard(k); sol.unserved.add(k); continue
            opts.sort(key=lambda x: x[0])
            if regret == 1: score = -opts[0][0]
            else:
                kk = min(regret, len(opts)); score = sum(opts[q][0] - opts[0][0] for q in range(1, kk))
                if len(opts) < regret: score += 1e12
                score = score - 1e-6 * opts[0][0]
            cands.append((score, k, opts[0]))
        dirty = set()
        if not cands: break
        score, k, (delta, vi, i, j) = max(cands, key=lambda c: c[0])
        _apply(inst, sol, vi, k, i, j)
        if inst.backhaul: _trim_backhaul(inst, sol)
        dirty.add(vi); pending.discard(k)
    for k in pending: sol.unserved.add(k)
    sol.obj = _objective(inst, sol)


# ---------- toán tử phá ----------
def _served(sol): return [(vi, s >> 1) for vi, r in enumerate(sol.routes) for s in r if not s & 1]


def _remove(inst, sol, ks):
    ks = set(ks)
    for vi, r in enumerate(sol.routes):
        if any((s >> 1) in ks for s in r):
            sol.routes[vi] = [s for s in r if (s >> 1) not in ks]
            sol.cost[vi] = _cost(inst, vi, sol.routes[vi]) or 0.0
    sol.unserved |= ks


def d_random(inst, sol, q, rng):
    s = [k for _, k in _served(sol)]; rng.shuffle(s); return s[:q]


def d_worst(inst, sol, q, rng):
    sav = []
    for vi, k in _served(sol):
        rest = [s for s in sol.routes[vi] if (s >> 1) != k]
        sav.append((sol.cost[vi] - (_cost(inst, vi, rest) or 0.0), k))
    sav.sort(reverse=True); out = []
    while sav and len(out) < q:
        out.append(sav.pop(int(len(sav) * rng.random() ** 3))[1])
    return out


def d_related(inst, sol, q, rng):
    s = _served(sol)
    if not s: return []
    seed = rng.choice(s)[1]; O = inst.o; km = inst.km; vm = {k: vi for vi, k in s}
    so = O[seed]

    def rel(k):
        o = O[k]
        return (km[so["pl"]][o["pl"]] + km[so["dl"]][o["dl"]]) + 0.1 * (abs(so["pf"] - o["pf"]) + abs(so["df"] - o["df"])) + (0 if vm[k] == vm[seed] else 15)
    ordered = sorted((k for _, k in s), key=rel)
    return ordered[:q]


def d_route(inst, sol, q, rng):
    nonempty = [vi for vi, r in enumerate(sol.routes) if r]
    if not nonempty: return []
    vi = min(nonempty, key=lambda x: len(sol.routes[x]) + rng.random() * 3)
    return [s >> 1 for s in sol.routes[vi] if not s & 1]


DESTROY = [("ngẫu nhiên", d_random), ("tệ nhất", d_worst), ("liên quan", d_related), ("xóa tuyến", d_route)]
REPAIR = [("tham lam", 1, 0.0), ("regret-2", 2, 0.0), ("regret-3", 3, 0.0), ("tham lam+nhiễu", 1, 0.2), ("regret-2+nhiễu", 2, 0.2), ("thứ tự ngẫu nhiên", 0, 0.0)]


def initial_solution(inst, rng=None):
    sol = Solution(inst.m); sol.unserved = set(range(inst.n)); sol.obj = _objective(inst, sol)
    if inst.backhaul:
        sol.cost[0] = _cost(inst, 0, [])
        sol.obj = _objective(inst, sol)
        sol.obj = _objective(inst, sol)
        best = sol.copy()
        for k in range(inst.n):
            candidate = sol.copy()
            b = _best_insertion(inst, candidate, 0, k)
            if b:
                _apply(inst, candidate, 0, k, b[1], b[2])
                _trim_backhaul(inst, candidate)
                candidate.obj = _objective(inst, candidate)
                if candidate.obj < best.obj: best = candidate
        if inst.v[0]['max_orders'] >= 2:
            for a in range(inst.n):
                for b in range(a + 1, inst.n):
                    for first, second in ((a, b), (b, a)):
                        pair = sol.copy(); ins = _best_insertion(inst, pair, 0, first)
                        if not ins: continue
                        _apply(inst, pair, 0, first, ins[1], ins[2])
                        ins = _best_insertion(inst, pair, 0, second)
                        if not ins: continue
                        _apply(inst, pair, 0, second, ins[1], ins[2])
                        _trim_backhaul(inst, pair)
                        pair.obj = _objective(inst, pair)
                        if pair.obj < best.obj: best = pair
        sol = best
        sol.obj = _objective(inst, sol)
        return sol
    _repair(inst, sol, list(range(inst.n)), rng or random.Random(0), 2, 0.0)
    return sol


def solve(inst, time_limit=30.0, max_iter=100_000, seed=1, pool_size=6, progress=None, should_stop=None):
    """Chạy ALNS. Trả {best, init_obj, iters, elapsed, pool:[Solution...], stats}."""
    rng = random.Random(seed); t_start = time.time()
    cur = initial_solution(inst, rng); best = cur.copy(); init_obj = cur.obj
    pool = {best.sig(): best.copy()}
    if inst.n == 0 or inst.m == 0:
        return {"best": best, "init_obj": init_obj, "iters": 0, "elapsed": 0.0, "pool": [best], "stats": {}}
    wd = [1.0] * len(DESTROY); wr = [1.0] * len(REPAIR); sd = [0.0] * len(DESTROY); sr = [0.0] * len(REPAIR); ud = [0] * len(DESTROY); ur = [0] * len(REPAIR)
    T0 = max(1.0, 0.03 * abs(init_obj) / math.log(2)) if init_obj else 1.0
    Tend = T0 * 0.005; it = 0; last_improve = 0
    while it < max_iter:
        el = time.time() - t_start
        if el >= time_limit or (should_stop and should_stop()): break
        T = T0 * (Tend / T0) ** min(1.0, el / max(time_limit, 1e-9))
        di = _roulette(wd, rng); ri = _roulette(wr, rng)
        served = len(_served(cur))
        if served == 0 and not cur.unserved: break
        q = max(1, min(served, int(served * rng.uniform(0.1, 0.4)) + 1, 40)) if served else 0
        new = cur.copy()
        removed = DESTROY[di][1](inst, new, q, rng) if q else []
        _remove(inst, new, removed)
        _repair(inst, new, list(new.unserved), rng, REPAIR[ri][1], REPAIR[ri][2])
        ud[di] += 1; ur[ri] += 1; it += 1
        sg = new.sig()
        if sg not in pool or new.obj < pool[sg].obj - 1e-9:
            pool[sg] = new.copy()
            if len(pool) > pool_size * 6:
                for kdel in sorted(pool, key=lambda s: -pool[s].obj)[:pool_size]: del pool[kdel]
        score = 0
        if new.obj < best.obj - 1e-9: best = new.copy(); score = 33; last_improve = it
        elif new.obj < cur.obj - 1e-9: score = 9
        elif new.obj > cur.obj + 1e-9 and rng.random() < math.exp(-(new.obj - cur.obj) / T): score = 13
        if new.obj <= cur.obj + 1e-9 or score == 13: cur = new
        if score: sd[di] += score; sr[ri] += score
        if it % 100 == 0:
            for w, s, u in ((wd, sd, ud), (wr, sr, ur)):
                for x in range(len(w)):
                    if u[x]: w[x] = 0.9 * w[x] + 0.1 * s[x] / u[x]
                    s[x] = 0.0; u[x] = 0
        if progress and it % 50 == 0: progress(it, time.time() - t_start, best.obj)
    top = sorted(pool.values(), key=lambda s: s.obj)[:pool_size]
    if all(p.sig() != best.sig() for p in top): top = [best] + top[:pool_size - 1]
    return {"best": best, "init_obj": init_obj, "iters": it, "elapsed": time.time() - t_start, "pool": top,
            "stats": {"destroy": {DESTROY[i][0]: round(wd[i], 3) for i in range(len(DESTROY))}, "repair": {REPAIR[i][0]: round(wr[i], 3) for i in range(len(REPAIR))}}}


def _roulette(w, rng):
    x = rng.random() * sum(w); c = 0.0
    for i, v in enumerate(w):
        c += v
        if x <= c: return i
    return len(w) - 1


def route_details(inst, vi, route):
    """Chi tiết một tuyến: (obj, km, phút làm việc, thời điểm kết thúc) – dùng để báo cáo."""
    r = inst.route_eval(vi, route) if route else (0.0, 0.0, 0.0, inst.v[vi]["t0"])
    return r


def exact_single(inst, vi=0):
    """Nghiệm tối ưu tuyệt đối cho 1 xe, ≤4 đơn (duyệt mọi tập con và hoán vị) – dùng để kiểm chứng chất lượng ALNS."""
    import itertools
    best = (float("inf"), None)
    ids = [k for k in range(inst.n) if k in inst.v[vi]["ok"]]
    for r in range(len(ids) + 1):
        for sub in itertools.combinations(ids, r):
            stops = [s for k in sub for s in (2 * k, 2 * k + 1)]
            bc = None
            if not sub: bc = 0.0
            else:
                for perm in itertools.permutations(stops):
                    pos = {s: i for i, s in enumerate(perm)}
                    if any(pos[2 * k] > pos[2 * k + 1] for k in sub): continue
                    e = inst.route_eval(vi, list(perm))
                    if e and (bc is None or e[0] < bc): bc = e[0]
            if bc is None: continue
            obj = bc + sum(inst.pen[k] for k in range(inst.n) if k not in sub)
            if obj < best[0]: best = (obj, sub)
    return best
