<template>
  <el-card shadow="never" class="card">
    <template #header>数据融合（矢量 + GeoTIFF 叠加分析，异步任务，提交后自动跳转任务中心）</template>
    <el-form :model="itg" label-width="130px" size="default">
      <el-form-item label="矢量文件路径" required>
        <el-input v-model="itg.spatial_path" placeholder="服务端可访问的矢量数据路径（shapefile / geojson 等）" />
      </el-form-item>
      <el-form-item label="TIFF 文件路径" required>
        <el-input v-model="itg.tiff_path" placeholder="服务端可访问的 GeoTIFF 路径" />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="loading" @click="submitItg">提交数据融合</el-button>
      </el-form-item>
    </el-form>
  </el-card>
</template>

<script setup>
import { reactive, ref, inject } from 'vue'
import { ElMessage } from 'element-plus'
import { geosApi } from '../api'

const switchTab = inject('switchTab', null)
const itg = reactive({ spatial_path: '', tiff_path: '' })
const loading = ref(false)

async function submitItg() {
  if (!itg.spatial_path || !itg.tiff_path) {
    ElMessage.warning('请填写矢量与 TIFF 文件路径')
    return
  }
  loading.value = true
  try {
    const res = await geosApi.integrate({ ...itg })
    ElMessage.success(`已提交任务 ${res.task_id}`)
    if (switchTab) switchTab('tasks')
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.card { margin-bottom: 16px; }
</style>
