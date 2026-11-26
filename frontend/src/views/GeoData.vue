// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

<template>
  <el-tabs v-model="subTab" type="card" class="geo-tabs">
    <el-tab-pane label="矢量数据" name="vector" lazy>
      <VectorView />
    </el-tab-pane>
    <el-tab-pane label="栅格数据（DEM）" name="dem" lazy>
      <DemView />
    </el-tab-pane>
  </el-tabs>
</template>

<script setup>
import { ref, provide } from 'vue'
import VectorView from './Vector.vue'
import DemView from './Dem.vue'

// 二级页签状态：地图类组件（MapSketch / MapDraw）据此在页签切回时 invalidateSize
const subTab = ref('vector')
provide('activeSubTab', subTab)
</script>

<style scoped>
.geo-tabs :deep(.el-tabs__content) { padding-top: 10px; }
</style>
