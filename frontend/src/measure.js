// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

/**
 * 量算结果格式化纯函数（自 Measurement.vue 抽取，便于独立单测）。
 * 约定：无效数值（非有限数）统一显示 '—'；保留 6 位小数。
 */

/** 是否为可显示的有限数值 */
export const isFiniteNum = v => typeof v === 'number' && Number.isFinite(v)

/** 距离/长度/面积等数值格式化：有限数保留 6 位小数，否则 '—' */
export const fmt = v => (isFiniteNum(v) ? Number(v.toFixed(6)) : '—')

/** 最近点对格式化：" (x1, y1[, z1]) ↔ (x2, y2[, z2])"；空对象显示 '—' */
export function fmtNearest(n) {
  if (!n) return '—'
  const p1 = isFiniteNum(n.z1) ? `(${n.x1}, ${n.y1}, ${n.z1})` : `(${n.x1}, ${n.y1})`
  const p2 = isFiniteNum(n.z2) ? `(${n.x2}, ${n.y2}, ${n.z2})` : `(${n.x2}, ${n.y2})`
  return `${p1} ↔ ${p2}`
}
