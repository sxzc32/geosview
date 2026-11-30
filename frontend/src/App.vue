// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

<template>
  <!-- 整页预览路由（差异9）：#/preview/vector/:id 与 #/preview/dem?name=xxx -->
  <FullPreview v-if="isPreviewPage" />
  <el-container v-else class="layout">
    <el-header class="header" height="56px">
      <div class="title">
        <span class="logo">GeoView</span>
        <span class="sub">geos_svr 空间计算前端</span>
      </div>
      <div class="status">
        <el-tag v-if="ping === 'ok'" type="success" effect="dark" size="small">上游服务正常</el-tag>
        <el-tag v-else type="danger" effect="dark" size="small">上游服务不可达</el-tag>
        <el-button text size="small" class="refresh" @click="checkPing">刷新状态</el-button>
      </div>
    </el-header>
    <el-main class="main">
      <el-tabs v-model="tab">
        <el-tab-pane label="地理空间数据管理" name="dem">
          <GeoDataView v-if="tab === 'dem'" />
        </el-tab-pane>
        <el-tab-pane label="数据融合" name="integrate">
          <IntegrateView v-if="tab === 'integrate'" />
        </el-tab-pane>
        <el-tab-pane label="覆盖计算" name="coverage">
          <CoverageView v-if="tab === 'coverage'" />
        </el-tab-pane>
        <el-tab-pane label="几何计算" name="geometry">
          <GeometryView v-if="tab === 'geometry'" />
        </el-tab-pane>
        <el-tab-pane label="空间判断" name="judge">
          <Judgment v-if="tab === 'judge'" />
        </el-tab-pane>
        <el-tab-pane label="空间分析" name="analysis">
          <Analysis v-if="tab === 'analysis'" />
        </el-tab-pane>
        <el-tab-pane label="转换辅助" name="convert">
          <Convert v-if="tab === 'convert'" />
        </el-tab-pane>
        <el-tab-pane label="仿射变换" name="affine">
          <Affine v-if="tab === 'affine'" />
        </el-tab-pane>
        <el-tab-pane label="几何查询" name="geoquery">
          <GeoQuery v-if="tab === 'geoquery'" />
        </el-tab-pane>
        <el-tab-pane label="几何处理" name="process">
          <Process v-if="tab === 'process'" />
        </el-tab-pane>
        <el-tab-pane label="距离与量算" name="measure">
          <Measurement v-if="tab === 'measure'" />
        </el-tab-pane>
        <el-tab-pane label="空间对象" name="features">
          <Features v-if="tab === 'features'" />
        </el-tab-pane>
        <el-tab-pane label="任务中心" name="tasks">
          <TasksView v-if="tab === 'tasks'" />
        </el-tab-pane>
      </el-tabs>
    </el-main>
  </el-container>
</template>

<script setup>
import { ref, provide, onMounted } from 'vue'
import FullPreview from './views/components/FullPreview.vue'
import GeoDataView from './views/GeoData.vue'
import IntegrateView from './views/Integrate.vue'
import CoverageView from './views/Coverage.vue'
import GeometryView from './views/Geometry.vue'
import Judgment from './views/Judgment.vue'
import Analysis from './views/Analysis.vue'
import Convert from './views/Convert.vue'
import Affine from './views/Affine.vue'
import GeoQuery from './views/GeoQuery.vue'
import Process from './views/Process.vue'
import Measurement from './views/Measurement.vue'
import TasksView from './views/Tasks.vue'
import Features from './views/Features.vue'
import { geosApi } from './api'

const tab = ref('dem')
const ping = ref('down')

// hash 形如 #/preview/... 时整页渲染 FullPreview（弹层"整页打开"新窗口直达）
const isPreviewPage = (window.location.hash || '').startsWith('#/preview/')

provide('switchTab', name => { tab.value = name })
provide('activeTab', tab)

async function checkPing() {
  try {
    await geosApi.ping()
    ping.value = 'ok'
  } catch (e) {
    ping.value = 'down'
  }
}
onMounted(checkPing)
</script>

<style>
body { margin: 0; background: #f5f7fa; font-family: 'Helvetica Neue', Arial, 'PingFang SC', 'Microsoft YaHei', sans-serif; }
.layout { min-height: 100vh; }
.header { background: #1f2d3d; color: #fff; display: flex; align-items: center; justify-content: space-between; }
.header .logo { font-size: 20px; font-weight: 700; letter-spacing: 1px; }
.header .sub { margin-left: 12px; font-size: 13px; opacity: .75; }
.header .refresh { color: #cfd8e3; margin-left: 10px; }
.main { max-width: 1280px; margin: 0 auto; width: 100%; }
.mono { font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', monospace; font-size: 12px; word-break: break-all; }
.hint { color: #909399; font-size: 12px; }
.pre { margin: 0; padding: 10px; background: #f4f4f5; border-radius: 4px; max-height: 260px; overflow: auto; }

/* 需求 29/30：页面级「预览」立体按钮（渐变面 + 底部厚投影，按下下陷）；列表行内预览不使用 */
.btn-3d {
  color: #fff;
  background: linear-gradient(180deg, #36a3f7 0%, #1f8ce0 100%);
  border: none;
  border-radius: 6px;
  box-shadow: 0 4px 0 #16588f, 0 6px 10px rgba(22, 88, 143, 0.35);
  transition: transform 0.08s ease, box-shadow 0.08s ease;
}
.btn-3d:hover,
.btn-3d:focus {
  color: #fff;
  background: linear-gradient(180deg, #4db0f9 0%, #2b96ea 100%);
}
.btn-3d:active {
  transform: translateY(3px);
  box-shadow: 0 1px 0 #16588f, 0 2px 4px rgba(22, 88, 143, 0.35);
}
.btn-3d.is-disabled,
.btn-3d.is-disabled:hover,
.btn-3d.is-disabled:focus {
  color: #fff;
  background: #a0cfff;
  box-shadow: 0 4px 0 #8bb1d8;
  cursor: not-allowed;
}
.btn-3d.is-disabled:active { transform: none; }
</style>
