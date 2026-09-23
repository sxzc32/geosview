/**
 * measure.js（量算格式化纯函数）零依赖单元测试
 * 运行：node tests/measure.test.mjs
 */
import assert from 'node:assert/strict'
import { isFiniteNum, fmt, fmtNearest } from '../src/measure.js'

let pass = 0, fail = 0
function ok(desc, fn) {
  try { fn(); pass++; console.log(`  PASS: ${desc}`) }
  catch (e) { fail++; console.log(`  FAIL: ${desc} — ${e.message}`) }
}

console.log('== isFiniteNum ==')
ok('有限数为 true', () => assert.equal(isFiniteNum(1.5), true))
ok('NaN / Infinity / 字符串为 false', () => {
  assert.equal(isFiniteNum(NaN), false)
  assert.equal(isFiniteNum(Infinity), false)
  assert.equal(isFiniteNum('1'), false)
  assert.equal(isFiniteNum(null), false)
})

console.log('== fmt ==')
ok('保留 6 位小数并去掉尾零', () => {
  assert.equal(fmt(3.1622776601683795), 3.162278)
  assert.equal(fmt(10.0000000001), 10)
})
ok('无效值显示 —', () => {
  assert.equal(fmt(NaN), '—')
  assert.equal(fmt(undefined), '—')
  assert.equal(fmt(Infinity), '—')
})

console.log('== fmtNearest ==')
ok('空对象显示 —', () => assert.equal(fmtNearest(null), '—'))
ok('2D 最近点对', () => {
  assert.equal(fmtNearest({ x1: 1, y1: 2, x2: 3, y2: 4 }), '(1, 2) ↔ (3, 4)')
})
ok('3D 最近点对带 Z', () => {
  assert.equal(fmtNearest({ x1: 1, y1: 2, z1: 5, x2: 3, y2: 4, z2: 6 }), '(1, 2, 5) ↔ (3, 4, 6)')
})
ok('单边 2D / 单边 3D 混合', () => {
  assert.equal(fmtNearest({ x1: 1, y1: 2, x2: 3, y2: 4, z2: 6 }), '(1, 2) ↔ (3, 4, 6)')
})
ok('Z 为 NaN 时不显示 Z（仅校验 Z 有效性）', () => {
  assert.equal(fmtNearest({ x1: 1, y1: 2, z1: NaN, x2: 3, y2: 4, z2: 6 }), '(1, 2) ↔ (3, 4, 6)')
})

console.log(`\n${pass} passed, ${fail} failed`)
process.exit(fail ? 1 : 0)
