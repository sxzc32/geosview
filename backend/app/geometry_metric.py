# -*- coding: utf-8 -*-
"""需求 61：经纬度输入的量值类算子本地测地计算。

上游 /api/geos/geometry 为平面算法，直接以坐标原始单位返回量值：
经纬度输入时面积得到的是"平方度"、长度是"度"，结果严重失真。
本模块用 pyproj GeographicLib（WGS84 椭球）对量值类算子本地重算：
  - area / length / perimeter / length_3d：测地精确面积与长度
  - distance / distance_nearest（含 3d）：分段密化后取最小测地距离
  - hausdorff / frechet：离散测地距离（支持 densify_fraction / densify）
仅当输入 WKT 坐标呈经纬度量级（lon∈[-180,180]、lat∈[-90,90]）时启用；
投影坐标（单位米）的平面结果本身正确，仍走上游。
"""
import logging
import math
import re

import numpy as np

logger = logging.getLogger("geosview.metric")

try:
    from pyproj import Geod
    GEOD = Geod(ellps="WGS84")
    HAVE_PYPROJ = True
except Exception as _exc:  # pragma: no cover - pyproj 缺失时全部走上游
    GEOD = None
    HAVE_PYPROJ = False
    logger.warning("pyproj 不可用，量值类算子全部转发上游：%s", _exc)

METRIC_OPS = {
    "area", "length", "perimeter", "length_3d",
    "distance", "distance_3d",
    "distance_nearest", "distance_nearest_3d",
    "hausdorff", "frechet",
}
BINARY_OPS = {
    "distance", "distance_3d", "distance_nearest", "distance_nearest_3d",
    "hausdorff", "frechet",
}

# ---------- WKT 解析（递归，支持 Z/M/ZM 与 GEOMETRYCOLLECTION） ----------

_WKT_HEAD = re.compile(r"^\s*([A-Za-z]+)\s*(ZM|Z|M)?\s*(.*)$", re.S)


def _split_top(s, sep=","):
    """按顶层分隔符切分（忽略括号内的分隔符）。"""
    parts, depth, cur = [], 0, []
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return parts


def _parse_points(s):
    """坐标序列文本 → [[x, y, z?], ...]。"""
    pts = []
    for tok in s.split(","):
        vals = [float(v) for v in tok.split()]
        if len(vals) < 2:
            raise ValueError("bad point: " + tok)
        pts.append(vals)
    return pts


def _strip_parens(s):
    s = s.strip()
    if not (s.startswith("(") and s.endswith(")")):
        raise ValueError("bad parens: " + s[:40])
    return s[1:-1].strip()


def _parse(wkt):
    """WKT → 节点树；空几何/无法识别返回 None。"""
    m = _WKT_HEAD.match(wkt.strip())
    if not m:
        return None
    t = m.group(1).upper()
    rest = m.group(3).strip()
    if rest.upper().startswith("EMPTY") or not rest:
        return None
    if t == "GEOMETRYCOLLECTION":
        subs = [n for n in (_parse(p) for p in _split_top(_strip_parens(rest)))
                if n is not None]
        return ("collection", subs)
    if t == "POINT":
        return ("point", _parse_points(_strip_parens(rest))[0])
    if t == "LINESTRING":
        return ("linestring", _parse_points(_strip_parens(rest)))
    if t == "POLYGON":
        return ("polygon",
                [_parse_points(_strip_parens(r))
                 for r in _split_top(_strip_parens(rest))])
    if t == "MULTIPOINT":
        pts = []
        for part in _split_top(_strip_parens(rest)):
            part = part.strip()
            if part.startswith("("):
                part = _strip_parens(part)
            pts.append([float(v) for v in part.split()])
        return ("multipoint", pts)
    if t == "MULTILINESTRING":
        return ("multilinestring",
                [_parse_points(_strip_parens(l))
                 for l in _split_top(_strip_parens(rest))])
    if t == "MULTIPOLYGON":
        polys = []
        for ptxt in _split_top(_strip_parens(rest)):
            polys.append([_parse_points(_strip_parens(r))
                          for r in _split_top(_strip_parens(ptxt))])
        return ("multipolygon", polys)
    return None


def _iter_points(node):
    t, v = node
    if t == "point":
        yield v
    elif t == "multipoint":
        yield from v
    elif t == "linestring":
        yield from v
    elif t == "polygon":
        for ring in v:
            yield from ring
    elif t == "multilinestring":
        for line in v:
            yield from line
    elif t == "multipolygon":
        for poly in v:
            for ring in poly:
                yield from ring
    elif t == "collection":
        for sub in v:
            yield from _iter_points(sub)


def _is_lonlat(node):
    pts = list(_iter_points(node))
    if not pts:
        return False
    for p in pts:
        if not (-180.0 <= p[0] <= 180.0 and -90.0 <= p[1] <= 90.0):
            return False
    return True


def _has_z(node):
    return all(len(p) >= 3 for p in _iter_points(node))


# ---------- 测地计算 ----------

def _polygons(node):
    t, v = node
    if t == "polygon":
        yield v
    elif t == "multipolygon":
        yield from v
    elif t == "collection":
        for sub in v:
            yield from _polygons(sub)


def _rings(node):
    """几何中的全部环（多边形边界）。"""
    for poly in _polygons(node):
        yield from poly


def _lines(node):
    t, v = node
    if t == "linestring":
        yield v
    elif t == "multilinestring":
        yield from v
    elif t == "collection":
        for sub in v:
            yield from _lines(sub)


def _geom_area_m2(node):
    total = 0.0
    for poly in _polygons(node):
        if not poly:
            continue
        a0, _ = GEOD.polygon_area_perimeter(
            [p[0] for p in poly[0]], [p[1] for p in poly[0]])
        net = abs(a0)  # 第一环为外环，其余为内环（孔洞），按 OGC 语义强制相减
        for hole in poly[1:]:
            ah, _ = GEOD.polygon_area_perimeter(
                [p[0] for p in hole], [p[1] for p in hole])
            net -= abs(ah)
        total += net
    return total


def _seg_dist_2d(x1, y1, x2, y2):
    return GEOD.inv(x1, y1, x2, y2)[2]


def _geom_length_2d(node):
    total = 0.0
    for line in _lines(node):
        total += GEOD.line_length([p[0] for p in line], [p[1] for p in line])
    for ring in _rings(node):
        total += GEOD.line_length([p[0] for p in ring], [p[1] for p in ring])
    return total


def _geom_length_3d(node):
    total = 0.0
    for seq in list(_lines(node)) + list(_rings(node)):
        for a, b in zip(seq[:-1], seq[1:]):
            h = _seg_dist_2d(a[0], a[1], b[0], b[1])
            dz = (b[2] if len(b) > 2 else 0.0) - (a[2] if len(a) > 2 else 0.0)
            total += math.hypot(h, dz)
    return total


def _segments(node):
    """几何边界/线上的全部线段 [(x1,y1,z1,x2,y2,z2), ...]（无 z 记 0）。"""
    seqs = list(_lines(node)) + list(_rings(node))
    if not seqs:
        return []
    out = []
    for seq in seqs:
        for a, b in zip(seq[:-1], seq[1:]):
            out.append((a[0], a[1], a[2] if len(a) > 2 else 0.0,
                        b[0], b[1], b[2] if len(b) > 2 else 0.0))
    return out


def _sample_pts(node, step_m=10.0, cap=2000):
    """边界密化采样点 [(lon, lat, z), ...]：顶点 + 按测地长度插值。"""
    segs = _segments(node)
    if not segs:
        return [(p[0], p[1], p[2] if len(p) > 2 else 0.0)
                for p in _iter_points(node)]
    total = sum(_seg_dist_2d(s[0], s[1], s[3], s[4]) for s in segs)
    step = max(step_m, total / float(cap))
    pts = []
    for x1, y1, z1, x2, y2, z2 in segs:
        pts.append((x1, y1, z1))
        h = _seg_dist_2d(x1, y1, x2, y2)
        k = max(1, min(500, int(h // step)))
        if k > 1:
            mid = GEOD.npts(x1, y1, x2, y2, k - 1)
            for i, (lo, la) in enumerate(mid):
                pts.append((lo, la, z1 + (z2 - z1) * (i + 1) / k))
    return pts


def _seq_for_frechet(node, frac):
    """Fréchet/Hausdorff 顶点序列（densify>0 时按分数细分）。"""
    t, v = node
    if t == "linestring":
        seqs = [v]
    elif t == "multilinestring":
        seqs = list(v) or [[]]
    elif t == "polygon":
        seqs = [v[0]]
    elif t == "multipolygon":
        seqs = [poly[0] for poly in v] or [[]]
    else:  # point / multipoint / collection
        seqs = [list(_iter_points(node))]
    pts = []
    for seq in seqs:
        pts.extend([(p[0], p[1], p[2] if len(p) > 2 else 0.0) for p in seq])
        if frac and frac > 0:
            for a, b in zip(seq[:-1], seq[1:]):
                k = max(1, min(200, int(math.ceil(1.0 / frac))))
                az = a[2] if len(a) > 2 else 0.0
                bz = b[2] if len(b) > 2 else 0.0
                pts.append((a[0], a[1], az))
                mid = GEOD.npts(a[0], a[1], b[0], b[1], k - 1)
                for i, (lo, la) in enumerate(mid):
                    pts.append((lo, la, az + (bz - az) * (i + 1) / k))
    return pts


def _min_pair_dist(pa, pb, with_z):
    """两组采样点的最小测地距离（含 argmin）。分块计算控制内存。"""
    lonA = np.array([p[0] for p in pa])
    latA = np.array([p[1] for p in pa])
    lonB = np.array([p[0] for p in pb])
    latB = np.array([p[1] for p in pb])
    best, bi, bj = float("inf"), 0, 0
    chunk = 256
    for s in range(0, len(pa), chunk):
        e = min(s + chunk, len(pa))
        # Geod.inv 只接受等长一维数组：A 逐块 repeat，B tile 对齐
        _, _, d = GEOD.inv(
            np.repeat(lonA[s:e], len(pb)), np.repeat(latA[s:e], len(pb)),
            np.tile(lonB, e - s), np.tile(latB, e - s))
        d = d.reshape(e - s, len(pb))
        if with_z:
            zA = np.array([p[2] for p in pa[s:e]])
            zB = np.array([p[2] for p in pb])
            d = np.hypot(d, zA[:, None] - zB[None, :])
        idx = np.unravel_index(np.argmin(d), d.shape)
        if d[idx] < best:
            best = float(d[idx])
            bi, bj = s + int(idx[0]), int(idx[1])
    return best, bi, bj


def _directed_hausdorff(pa, pb, with_z):
    """有向离散 Hausdorff：max_{a∈A} min_{b∈B} dist(a, b)。"""
    lonA = np.array([p[0] for p in pa])
    latA = np.array([p[1] for p in pa])
    lonB = np.array([p[0] for p in pb])
    latB = np.array([p[1] for p in pb])
    worst = 0.0
    chunk = 256
    for s in range(0, len(pa), chunk):
        e = min(s + chunk, len(pa))
        _, _, d = GEOD.inv(
            np.repeat(lonA[s:e], len(pb)), np.repeat(latA[s:e], len(pb)),
            np.tile(lonB, e - s), np.tile(latB, e - s))
        d = d.reshape(e - s, len(pb))
        if with_z:
            zA = np.array([p[2] for p in pa[s:e]])
            zB = np.array([p[2] for p in pb])
            d = np.hypot(d, zA[:, None] - zB[None, :])
        worst = max(worst, float(d.min(axis=1).max()))
    return worst


def _discrete_frechet(sa, sb, with_z):
    """离散 Fréchet 距离（DP，测地度量）。"""
    cache = {}

    def d(i, j):
        key = (i, j)
        if key not in cache:
            a, b = sa[i], sb[j]
            h = _seg_dist_2d(a[0], a[1], b[0], b[1])
            if with_z:
                h = math.hypot(h, a[2] - b[2])
            cache[key] = h
        return cache[key]

    n, m = len(sa), len(sb)
    ca = [[float("inf")] * m for _ in range(n)]
    for i in range(n):
        for j in range(m):
            dij = d(i, j)
            if i and j:
                ca[i][j] = max(min(ca[i - 1][j], ca[i][j - 1],
                                   ca[i - 1][j - 1]), dij)
            elif i:
                ca[i][j] = max(ca[i - 1][j], dij)
            elif j:
                ca[i][j] = max(ca[i][j - 1], dij)
            else:
                ca[i][j] = dij
    return ca[n - 1][m - 1]


def try_metric_local(payload):
    """量值类算子经纬度输入时本地测地计算；否则返回 None 走上游。"""
    if not HAVE_PYPROJ:
        return None
    op = str(payload.get("op", "")).lower()
    if op not in METRIC_OPS:
        return None
    try:
        a = _parse(payload.get("wkt") or "")
        b = _parse(payload.get("wkt2") or "") if payload.get("wkt2") else None
    except Exception:
        return None
    if a is None or (op in BINARY_OPS and b is None):
        return None
    if not (_is_lonlat(a) and (b is None or _is_lonlat(b))):
        return None

    if op == "area":
        return {"ok": 1, "op": op, "value": _geom_area_m2(a)}
    if op in ("length", "perimeter"):
        return {"ok": 1, "op": op, "value": _geom_length_2d(a)}
    if op == "length_3d":
        return {"ok": 1, "op": op, "value": _geom_length_3d(a)}
    if op in ("distance", "distance_3d"):
        with_z = op.endswith("3d") and _has_z(a) and _has_z(b)
        pa, pb = _sample_pts(a), _sample_pts(b)
        best, _, _ = _min_pair_dist(pa, pb, with_z)
        return {"ok": 1, "op": op, "value": best}
    if op in ("distance_nearest", "distance_nearest_3d"):
        with_z = op.endswith("3d") and _has_z(a) and _has_z(b)
        pa, pb = _sample_pts(a), _sample_pts(b)
        best, i, j = _min_pair_dist(pa, pb, with_z)
        p1, p2 = pa[i], pb[j]
        nearest = {"x1": p1[0], "y1": p1[1], "x2": p2[0], "y2": p2[1]}
        if with_z:
            nearest["z1"], nearest["z2"] = p1[2], p2[2]
        return {"ok": 1, "op": op, "distance": best, "nearest": nearest}
    if op == "hausdorff":
        frac = float(payload.get("densify_fraction") or 0)
        pa = _seq_for_frechet(a, frac)
        pb = _seq_for_frechet(b, frac)
        with_z = _has_z(a) and _has_z(b)
        val = max(_directed_hausdorff(pa, pb, with_z),
                  _directed_hausdorff(pb, pa, with_z))
        return {"ok": 1, "op": op, "value": val}
    if op == "frechet":
        frac = float(payload.get("densify") or 0)
        sa = _seq_for_frechet(a, frac)
        sb = _seq_for_frechet(b, frac)
        with_z = _has_z(a) and _has_z(b)
        return {"ok": 1, "op": op, "value": _discrete_frechet(sa, sb, with_z)}
    return None
