// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

import './gisenv.js' // 必须最先执行：L_NO_TOUCH 在 leaflet 加载前生效，修正桌面触屏误判
import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import App from './App.vue'

createApp(App).use(ElementPlus, { locale: zhCn }).mount('#app')
