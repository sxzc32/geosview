# SPDX-License-Identifier: MIT
#
# Copyright (c) 2026 sxzc (xzc@example.com)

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

try:
    import numpy as np
    HAVE_NUMPY = True
except Exception as _exc:
    np = None
    HAVE_NUMPY = False
    logging.getLogger("geosview.metric").warning(
        "numpy 不可用（CPU 指令集不兼容或未安装），量值类算子全部转发上游：%s", _exc)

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
    for seq in _lines(node):  # 仅线——与上游 length_3d 语义一致（面/点报「需线类型」）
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


def _densify(seq, step_m=20.0, cap=500):
    """需求 95：按测地弧长密化顶点序列。

    无 densify 参数时默认启用：纯顶点离散 Hausdorff/Fréchet 对稀疏
    轨迹会显著高估（与上游 GEOS 连续语义不一致，实测差 26%），
    密化后逼近连续值。step 下限 20m，cap 限制最坏复杂度
    （Frechet 为 O(n·m) DP）。
    """
    if len(seq) < 2:
        return list(seq)
    total = sum(_seg_dist_2d(a[0], a[1], b[0], b[1])
                for a, b in zip(seq[:-1], seq[1:]))
    step = max(step_m, total / float(cap))
    out = []
    for a, b in zip(seq[:-1], seq[1:]):
        h = _seg_dist_2d(a[0], a[1], b[0], b[1])
        k = max(1, min(2000, int(h // step)))
        out.append(a)
        if k > 1:
            mid = GEOD.npts(a[0], a[1], b[0], b[1], k - 1)
            for i, (lo, la) in enumerate(mid):
                out.append((lo, la, a[2] + (b[2] - a[2]) * (i + 1) / k))
    out.append(seq[-1])
    return out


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
    """离散 Fréchet 距离（DP）。距离矩阵用 numpy 批量测地计算，
    DP 层只做标量 max/min，支持密化后的大序列（≤~500 点/侧）。"""
    n, m = len(sa), len(sb)
    lonA = np.array([p[0] for p in sa])
    latA = np.array([p[1] for p in sa])
    lonB = np.array([p[0] for p in sb])
    latB = np.array([p[1] for p in sb])
    _, _, D = GEOD.inv(
        np.repeat(lonA, m), np.repeat(latA, m),
        np.tile(lonB, n), np.tile(latB, n))
    D = D.reshape(n, m).astype(float)
    if with_z:
        zA = np.array([p[2] for p in sa])
        zB = np.array([p[2] for p in sb])
        D = np.hypot(D, zA[:, None] - zB[None, :])
    ca = np.empty((n, m))
    ca[0, 0] = D[0, 0]
    for i in range(1, n):
        ca[i, 0] = max(ca[i - 1, 0], D[i, 0])
    for j in range(1, m):
        ca[0, j] = max(ca[0, j - 1], D[0, j])
    for i in range(1, n):
        for j in range(1, m):
            ca[i, j] = max(min(ca[i - 1, j], ca[i, j - 1], ca[i - 1, j - 1]),
                           D[i, j])
    return float(ca[n - 1, m - 1])


# ---------- 平面相交判定（拓扑与坐标系无关，用于距离归零） ----------

_EPS = 1e-12


def _cross3(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _on_seg(p, a, b):
    """点 p 是否落在线段 ab 上（含端点，容差按经纬度 ~1e-9 度 ≈ 0.1mm）。"""
    return (min(a[0], b[0]) - _EPS <= p[0] <= max(a[0], b[0]) + _EPS and
            min(a[1], b[1]) - _EPS <= p[1] <= max(a[1], b[1]) + _EPS and
            abs(_cross3(a, b, p)) <= 1e-9)


def _segs_intersect(p1, p2, p3, p4):
    d1 = _cross3(p3, p4, p1)
    d2 = _cross3(p3, p4, p2)
    d3 = _cross3(p1, p2, p3)
    d4 = _cross3(p1, p2, p4)
    if ((d1 > _EPS and d2 < -_EPS) or (d1 < -_EPS and d2 > _EPS)) and \
       ((d3 > _EPS and d4 < -_EPS) or (d3 < -_EPS and d4 > _EPS)):
        return True
    return (_on_seg(p1, p3, p4) or _on_seg(p2, p3, p4) or
            _on_seg(p3, p1, p2) or _on_seg(p4, p1, p2))


def _point_in_ring(x, y, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _point_in_polygons(pt, node):
    for poly in _polygons(node):
        if (_point_in_ring(pt[0], pt[1], poly[0]) and
                not any(_point_in_ring(pt[0], pt[1], h) for h in poly[1:])):
            return True
    return False


def _geoms_intersect(a, b):
    """平面相交判定：边界线段相交（含接触）或一方顶点落入另一方多边形内。
    需求 95：先按包围盒粗筛，不相交直接返回 False（稀疏大轨迹的
    O(n²) 段两两判交可达秒级，包围盒预筛后典型场景近零开销）。"""
    def bbox(node):
        xs = [p[0] for p in _iter_points(node)]
        ys = [p[1] for p in _iter_points(node)]
        return min(xs), min(ys), max(xs), max(ys)
    ax0, ay0, ax1, ay1 = bbox(a)
    bx0, by0, bx1, by1 = bbox(b)
    if ax1 < bx0 or bx1 < ax0 or ay1 < by0 or by1 < ay0:
        return False

    def segs(node):
        s = _segments(node)
        if s:
            return s
        return [(p[0], p[1], 0.0, p[0], p[1], 0.0) for p in _iter_points(node)]
    sa, sb = segs(a), segs(b)
    for A in sa:
        for B in sb:
            if _segs_intersect(A[:2], A[3:5], B[:2], B[3:5]):
                return True
    for p in _iter_points(a):
        if _point_in_polygons(p, b):
            return True
    for p in _iter_points(b):
        if _point_in_polygons(p, a):
            return True
    return False


def try_metric_local(payload):
    """量值类算子经纬度输入时本地测地计算；否则返回 None 走上游。"""
    if not HAVE_PYPROJ:
        return None
    op = str(payload.get("op", "")).lower()
    if op not in METRIC_OPS:
        return None
    # 依赖 numpy 的距离/拓扑算子：缺 numpy 时直接转发上游
    if op in BINARY_OPS and not HAVE_NUMPY:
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
        if not any(True for _ in _lines(a)):
            return None  # 上游对非线类型报「需线类型」，保持语义一致
        return {"ok": 1, "op": op, "value": _geom_length_3d(a)}
    if op in ("distance", "distance_3d"):
        # 需求 95：3D 语义按页面承诺「无 Z 按 0 高程计」（此前一方无 Z 时
        # 退化为 2D 距离，与声明不符）；_sample_pts 对缺 Z 点已填 0。
        # 采样上限 800：最小距离对采样密度收敛快，800 足以米级精度，
        # 且把 2000×2000 的测地反算矩阵压到 ~1/6
        with_z = op.endswith("3d")
        pa, pb = _sample_pts(a, cap=800), _sample_pts(b, cap=800)
        best, _, _ = _min_pair_dist(pa, pb, with_z)
        # 语义对齐 GEOS：相交（含包含/接触）的 2D 距离为 0——
        # 边界采样在交点附近会残留米级残差，须显式归零
        if op == "distance" and _geoms_intersect(a, b):
            best = 0.0
        return {"ok": 1, "op": op, "value": best}
    if op in ("distance_nearest", "distance_nearest_3d"):
        with_z = op.endswith("3d")
        pa, pb = _sample_pts(a, cap=800), _sample_pts(b, cap=800)
        best, i, j = _min_pair_dist(pa, pb, with_z)
        if op == "distance_nearest" and _geoms_intersect(a, b):
            best = 0.0  # 同上：相交距离为 0，最近点取交点附近的采样对
        p1, p2 = pa[i], pb[j]
        nearest = {"x1": p1[0], "y1": p1[1], "x2": p2[0], "y2": p2[1]}
        if with_z:
            nearest["z1"], nearest["z2"] = p1[2], p2[2]
        return {"ok": 1, "op": op, "distance": best, "nearest": nearest}
    if op == "hausdorff":
        frac = float(payload.get("densify_fraction") or 0)
        pa = _seq_for_frechet(a, frac)
        pb = _seq_for_frechet(b, frac)
        if not frac:
            # 需求 95：无 densify 参数时默认密化，逼近上游连续语义
            pa, pb = _densify(pa), _densify(pb)
        with_z = _has_z(a) or _has_z(b)  # 缺 Z 一方按 0 高程计
        val = max(_directed_hausdorff(pa, pb, with_z),
                  _directed_hausdorff(pb, pa, with_z))
        return {"ok": 1, "op": op, "value": val}
    if op == "frechet":
        frac = float(payload.get("densify") or 0)
        sa = _seq_for_frechet(a, frac)
        sb = _seq_for_frechet(b, frac)
        if not frac:
            sa, sb = _densify(sa), _densify(sb)  # 同上
        with_z = _has_z(a) or _has_z(b)
        return {"ok": 1, "op": op, "value": _discrete_frechet(sa, sb, with_z)}
    return None
