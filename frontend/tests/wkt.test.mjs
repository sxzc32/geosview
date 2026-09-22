/**
 * wkt.js 零依赖单元测试（node --test 兼容，node:assert 断言）
 * 运行：node tests/wkt.test.mjs
 */
import assert from 'node:assert/strict'
import { parseWKT, forEachPoint, bboxOf } from '../src/wkt.js'

let pass = 0, fail = 0
function ok(desc, fn) {
  try { fn(); pass++; console.log(`  PASS: ${desc}`) }
  catch (e) { fail++; console.log(`  FAIL: ${desc} — ${e.message}`) }
}

console.log('== parseWKT POINT ==')
ok('POINT (1 2)', () => {
  const r = parseWKT('POINT (1 2)')
  assert.equal(r.type, 'POINT')
  assert.equal(r.dim, 2)
  assert.deepEqual(r.coordinates, [1, 2])
})
ok('POINT Z (1 2 3)', () => {
  const r = parseWKT('POINT Z (1 2 3)')
  assert.equal(r.dim, 3)
  assert.deepEqual(r.coordinates, [1, 2, 3])
})
ok('POINT ZM (1 2 3 4)', () => {
  const r = parseWKT('POINT ZM (1 2 3 4)')
  assert.equal(r.dim, 3)   // ZM 只取维度 3
  assert.deepEqual(r.coordinates, [1, 2, 3, 4])
})

console.log('== parseWKT LINESTRING ==')
ok('LINESTRING', () => {
  const r = parseWKT('LINESTRING (0 0, 1 1, 2 2)')
  assert.equal(r.type, 'LINESTRING')
  assert.deepEqual(r.coordinates, [[0, 0], [1, 1], [2, 2]])
})
ok('LINESTRING Z', () => {
  const r = parseWKT('LINESTRING Z (0 0 0, 3 4 12)')
  assert.equal(r.dim, 3)
  assert.deepEqual(r.coordinates, [[0, 0, 0], [3, 4, 12]])
})

console.log('== parseWKT POLYGON ==')
ok('POLYGON 带内环', () => {
  const r = parseWKT('POLYGON ((0 0, 4 0, 4 4, 0 4, 0 0), (1 1, 2 1, 2 2, 1 2, 1 1))')
  assert.equal(r.type, 'POLYGON')
  assert.equal(r.coordinates.length, 2)          // 外环 + 内环
  assert.deepEqual(r.coordinates[0][0], [0, 0])
  assert.equal(r.coordinates[1].length, 5)       // 内环 5 点
})

console.log('== parseWKT MULTIPOINT ==')
ok('MULTIPOINT ((x y), (x y))', () => {
  const r = parseWKT('MULTIPOINT ((1 2), (3 4))')
  assert.deepEqual(r.coordinates, [[1, 2], [3, 4]])
})
ok('MULTIPOINT (x y, x y)', () => {
  const r = parseWKT('MULTIPOINT (1 2, 3 4)')
  assert.deepEqual(r.coordinates, [[1, 2], [3, 4]])
})

console.log('== parseWKT MULTILINESTRING ==')
ok('MULTILINESTRING', () => {
  const r = parseWKT('MULTILINESTRING ((0 0, 1 1), (2 2, 3 3))')
  assert.equal(r.coordinates.length, 2)
  assert.deepEqual(r.coordinates[1], [[2, 2], [3, 3]])
})

console.log('== parseWKT MULTIPOLYGON ==')
ok('MULTIPOLYGON', () => {
  const r = parseWKT('MULTIPOLYGON (((0 0, 1 0, 1 1, 0 0)), ((5 5, 6 5, 6 6, 5 5)))')
  assert.equal(r.coordinates.length, 2)
  assert.equal(r.coordinates[0].length, 1)       // 1 个环
  assert.equal(r.coordinates[1][0].length, 4)   // 4 点
})

console.log('== parseWKT GEOMETRYCOLLECTION ==')
ok('GEOMETRYCOLLECTION 嵌套', () => {
  const r = parseWKT('GEOMETRYCOLLECTION (POINT (1 2), LINESTRING (0 0, 1 1))')
  assert.equal(r.type, 'GEOMETRYCOLLECTION')
  assert.equal(r.coordinates.length, 2)
  assert.equal(r.coordinates[0].type, 'POINT')
  assert.equal(r.coordinates[1].type, 'LINESTRING')
})
ok('GEOMETRYCOLLECTION (voronoi 实样)', () => {
  // 后端 GEOS voronoi 输出形如 GEOMETRYCOLLECTION (POLYGON (...), POLYGON (...))
  const r = parseWKT('GEOMETRYCOLLECTION (POLYGON ((0 0, 5 0, 5 10, 0 10, 0 0)), POLYGON ((5 0, 10 0, 10 10, 5 10, 5 0)))')
  assert.equal(r.coordinates.length, 2)
  assert.equal(r.coordinates[0].type, 'POLYGON')
  assert.equal(r.coordinates[1].coordinates.length, 1)  // 单环
})

console.log('== parseWKT 科学计数法/非法输入 ==')
ok('科学计数法坐标', () => {
  const r = parseWKT('POINT (1e2 2.5e-1)')
  assert.deepEqual(r.coordinates, [100, 0.25])
})
ok('空字符串返回 null', () => assert.equal(parseWKT(''), null))
ok('非 WKT 返回 null', () => assert.equal(parseWKT('hello world'), null))
ok('不完整括号返回 null', () => assert.equal(parseWKT('POINT 1 2)'), null))

console.log('== forEachPoint ==')
ok('遍历 POLYGON 全部点', () => {
  const r = parseWKT('POLYGON ((0 0, 4 0, 4 4, 0 4, 0 0))')
  const pts = []
  forEachPoint(r, p => pts.push(p))
  assert.equal(pts.length, 5)
  assert.deepEqual(pts[0], [0, 0])
})
ok('返回 false 提前终止', () => {
  const r = parseWKT('LINESTRING (0 0, 1 1, 2 2, 3 3)')
  let count = 0
  forEachPoint(r, () => { count++; return count < 2 })  // 第 2 次返回 false 终止
  assert.equal(count, 2)
})

console.log('== bboxOf ==')
ok('LINESTRING 包围盒', () => {
  const r = parseWKT('LINESTRING (0 0, 10 5)')
  assert.deepEqual(bboxOf(r), [0, 0, 5, 10])   // [minLat, minLng, maxLat, maxLng]
})
ok('MULTIPOLYGON 包围盒', () => {
  const r = parseWKT('MULTIPOLYGON (((0 0, 1 0, 1 1, 0 0)), ((5 5, 6 5, 6 6, 5 5)))')
  assert.deepEqual(bboxOf(r), [0, 0, 6, 6])
})
ok('空几何返回 null', () => assert.equal(bboxOf(null), null))

console.log('----')
console.log(`wkt.test 汇总: PASS=${pass} FAIL=${fail}`)
if (fail > 0) process.exit(1)
