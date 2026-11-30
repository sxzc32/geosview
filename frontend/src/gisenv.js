// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

/**
 * gisenv.js - 浏览器环境修正（必须在 leaflet / leaflet-draw 加载前 import）
 *
 * Leaflet 1.9 判定 Browser.touch = touchNative || pointer，而 touchNative =
 * 'ontouchstart' in window || !!window.TouchEvent —— 现代桌面浏览器普遍存在
 * TouchEvent 构造器，导致 Browser.touch 恒为 true。
 *
 * leaflet-draw 1.0.4 依据 Browser.touch 走触屏分支：顶点用 20x20 大热区
 * touchIcon（桌面应为 8x8）、距起点 <10px 即闭合、marker click/dblclick 闭合，
 * 在小地图（如新建矢量弹层 300px 高）画多边形时第 4 个点极易碰上已有顶点
 * 的大热区，表现为「多边形只能画 3 个点」。
 *
 * L_NO_TOUCH 是 Leaflet 官方开关：置 true 后 Browser.touch=false，
 * 强制走桌面鼠标分支。本系统为桌面 GIS 管理端，触屏仅 tap 派生 click 仍可用。
 */
window.L_NO_TOUCH = true

/**
 * 底图瓦片默认地址。
 * 运行时会被后端 /api/config 返回的 basemap_url（etc/svr.cfg 中配置）热切换覆盖。
 * 这里仅作为 svr.cfg 未配置时的前端兜底，生产环境务必在 etc/svr.cfg 中显式设置。
 */
export const TILES_DEFAULT =
  'http://127.0.0.1:7781/tiles/gdwx/{z}/{x}/{y}.jpeg'
