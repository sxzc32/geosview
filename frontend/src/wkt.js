// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

/**
 * wkt.js - 轻量 WKT 解析（无第三方依赖）
 * 解析为 { type, dim, coordinates } 结构，coordinates 约定：
 *   点     [x, y, (z)]
 *   线/环  [[x,y,(z)], ...]
 *   面     [ring, ring, ...]            ring = 线
 *   多点   [点, 点, ...]
 *   多线   [线, 线, ...]
 *   多面   [面, 面, ...]
 *   集合   [{ type, dim, coordinates }, ...]
 */

/** 按顶层逗号拆分（括号深度为 0 处才切分） */
function splitTop(s) {
  const out = []
  let depth = 0, cur = ''
  for (const ch of s) {
    if (ch === '(') depth++
    else if (ch === ')') depth--
    if (ch === ',' && depth === 0) { out.push(cur); cur = '' } else cur += ch
  }
  if (cur.trim()) out.push(cur)
  return out
}

/** 解析一串 "x y (z)" 逗号分隔的坐标点 */
function parsePts(s) {
  return splitTop(s)
    .map(t => t.trim().replace(/^\(|\)$/g, ''))
    .filter(t => t.length)
    .map(t => t.split(/\s+/).map(Number))
}

function stripParens(s) {
  return s.trim().replace(/^\(/, '').replace(/\)$/, '')
}

/** 递归解析单个几何对象文本 */
export function parseWKT(text) {
  if (!text) return null
  const m = String(text).trim().match(/^([A-Za-z]+)\s*(Z|M|ZM)?\s*(\([\s\S]*\))\s*$/)
  if (!m) return null
  const type = m[1].toUpperCase()
  const dim = m[2] === 'Z' || m[2] === 'ZM' ? 3 : 2
  const inner = stripParens(m[3])

  switch (type) {
    case 'POINT':
      return { type, dim, coordinates: parsePts(inner)[0] || null }
    case 'LINESTRING':
    case 'LINEARRING':
      return { type, dim, coordinates: parsePts(inner) }
    case 'POLYGON':
      return { type, dim, coordinates: splitTop(inner).map(r => parsePts(stripParens(r))) }
    case 'MULTIPOINT': {
      // GEOS 输出 "((x y), (x y))"，也兼容 "(x y, x y)"
      const parts = splitTop(inner)
      const pts = parts.map(p => {
        const t = p.trim()
        return t.startsWith('(') ? parsePts(stripParens(t))[0] : parsePts(t)[0]
      }).filter(Boolean)
      return { type, dim, coordinates: pts }
    }
    case 'MULTILINESTRING':
      return { type, dim, coordinates: splitTop(inner).map(r => parsePts(stripParens(r))) }
    case 'MULTIPOLYGON':
      return {
        type, dim,
        coordinates: splitTop(inner).map(p =>
          splitTop(stripParens(p)).map(r => parsePts(stripParens(r))))
      }
    case 'GEOMETRYCOLLECTION':
      return {
        type, dim,
        coordinates: splitTop(inner).map(g => parseWKT(g)).filter(Boolean)
      }
    default:
      return null
  }
}

/** 遍历结构内全部坐标点，回调 (pt, dim)；返回 false 可提前终止 */
export function forEachPoint(parsed, cb) {
  if (!parsed) return
  const walk = c => {
    if (!c) return
    if (typeof c[0] === 'number') return cb(c) === false ? false : undefined
    for (const sub of c) {
      // 需求 80：GEOMETRYCOLLECTION 子项是 { type, dim, coordinates } 对象，递归其 coordinates
      if (sub && typeof sub === 'object' && !Array.isArray(sub)) {
        if (walk(sub.coordinates) === false) return false
        continue
      }
      if (walk(sub) === false) return false
    }
  }
  walk(parsed.coordinates)
}

const GEOJSON_TYPES = {
  POINT: 'Point', LINESTRING: 'LineString', POLYGON: 'Polygon',
  MULTIPOINT: 'MultiPoint', MULTILINESTRING: 'MultiLineString',
  MULTIPOLYGON: 'MultiPolygon', GEOMETRYCOLLECTION: 'GeometryCollection'
}

/** 解析结构 → GeoJSON geometry（Leaflet L.geoJSON / 标准交换格式可直接消费） */
export function toGeojson(parsed) {
  if (!parsed) return null
  const t = GEOJSON_TYPES[parsed.type]
  if (!t) return null
  if (t === 'GeometryCollection') {
    return {
      type: t,
      geometries: parsed.coordinates.map(toGeojson).filter(Boolean)
    }
  }
  return { type: t, coordinates: parsed.coordinates }
}

const num = n => (Number.isInteger(n) ? String(n) : String(Number(n.toFixed(9))))

/** GeoJSON geometry → WKT 文本（导入矢量数据用；不支持的类型返回空串） */
export function geomToWkt(geom) {
  if (!geom || !geom.type) return ''
  const t = String(geom.type).toUpperCase()
  const pt = c => c.slice(0, 3).map(num).join(' ')
  const pts = cs => cs.map(pt).join(', ')
  switch (t) {
    case 'POINT':
      return `POINT (${pt(geom.coordinates)})`
    case 'LINESTRING':
      return `LINESTRING (${pts(geom.coordinates)})`
    case 'POLYGON':
      return `POLYGON (${geom.coordinates.map(r => `(${pts(r)})`).join(', ')})`
    case 'MULTIPOINT':
      return `MULTIPOINT (${geom.coordinates.map(c => `(${pt(c)})`).join(', ')})`
    case 'MULTILINESTRING':
      return `MULTILINESTRING (${geom.coordinates.map(l => `(${pts(l)})`).join(', ')})`
    case 'MULTIPOLYGON':
      return `MULTIPOLYGON (${geom.coordinates
        .map(p => `(${p.map(r => `(${pts(r)})`).join(', ')})`).join(', ')})`
    case 'GEOMETRYCOLLECTION':
      return `GEOMETRYCOLLECTION (${(geom.geometries || [])
        .map(geomToWkt).filter(Boolean).join(', ')})`
    default:
      return ''
  }
}

/** 结构的经纬度包围盒 [minLat, minLng, maxLat, maxLng]（Leaflet fitBounds 约定） */
export function bboxOf(parsed) {
  let minLat = Infinity, minLng = Infinity, maxLat = -Infinity, maxLng = -Infinity
  forEachPoint(parsed, pt => {
    const [x, y] = pt
    if (x < minLng) minLng = x
    if (x > maxLng) maxLng = x
    if (y < minLat) minLat = y
    if (y > maxLat) maxLat = y
  })
  return minLng === Infinity ? null : [minLat, minLng, maxLat, maxLng]
}
