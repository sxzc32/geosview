<template>
  <div>
    <el-card shadow="never" class="card">
      <template #header>覆盖计算（异步任务，提交后自动跳转任务中心查看进度与产物）</template>
      <el-form :model="cov" label-width="130px" size="default">
        <el-row :gutter="16">
          <el-col :span="8">
            <el-form-item label="经度 lon" required>
              <el-input-number v-model="cov.lon" :precision="6" :step="0.01" :controls="false" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="纬度 lat" required>
              <el-input-number v-model="cov.lat" :precision="6" :step="0.01" :controls="false" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="高度 (m)">
              <el-input-number v-model="cov.altitude" :controls="false" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="8">
            <el-form-item label="频率 (MHz)">
              <el-input-number v-model="cov.frequency" :controls="false" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="发射功率 (dBm)">
              <el-input-number v-model="cov.power" :controls="false" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="天线增益 (dBi)">
              <el-input-number v-model="cov.antenna_gain" :controls="false" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="8">
            <el-form-item label="俯仰角 (°)">
              <el-input-number v-model="cov.elevation_angle" :controls="false" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="最小仰角 (°)">
              <el-input-number v-model="cov.min_elevation" :controls="false" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="传播模型编号">
              <el-input-number v-model="cov.model" :controls="false" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="8">
            <el-form-item label="最大距离 (m)">
              <el-input-number v-model="cov.max_distance" :controls="false" style="width: 100%" />
              <div class="hint">0 = 由服务端按参数自动限定</div>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="计算步长 (m)">
              <el-input-number v-model="cov.step_distance" :controls="false" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="DEM 路径">
              <el-input v-model="cov.dem_path" placeholder="留空使用服务端默认 DEM" clearable />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item>
          <el-button type="primary" :loading="loading" @click="submitCov">提交覆盖计算</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card shadow="never" class="card">
      <template #header>数据融合（矢量 + GeoTIFF 叠加分析，异步任务）</template>
      <el-form :model="itg" label-width="130px" size="default">
        <el-form-item label="矢量文件路径" required>
          <el-input v-model="itg.spatial_path" placeholder="服务端可访问的矢量数据路径（shapefile / geojson 等）" />
        </el-form-item>
        <el-form-item label="TIFF 文件路径" required>
          <el-input v-model="itg.tiff_path" placeholder="服务端可访问的 GeoTIFF 路径" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="loadingItg" @click="submitItg">提交数据融合</el-button>
        </el-form-item>
      </el-form>
    </el-card>
  </div>
</template>

<script setup>
import { reactive, ref, inject } from 'vue'
import { ElMessage } from 'element-plus'
import { geosApi } from '../api'

const switchTab = inject('switchTab', null)

const cov = reactive({
  lon: 116.3, lat: 39.9, altitude: 100, frequency: 3500, power: 40,
  antenna_gain: 0, elevation_angle: 5, min_elevation: 1, model: 0,
  max_distance: 0, step_distance: 100, dem_path: ''
})
const itg = reactive({ spatial_path: '', tiff_path: '' })
const loading = ref(false)
const loadingItg = ref(false)

function goTasks(taskId) {
  ElMessage.success(`已提交任务 ${taskId}`)
  if (switchTab) switchTab('tasks')
}

async function submitCov() {
  if (cov.lon == null || cov.lat == null) {
    ElMessage.warning('请填写发射点经纬度')
    return
  }
  loading.value = true
  try {
    const data = { ...cov }
    if (!data.dem_path) delete data.dem_path
    const res = await geosApi.coverage(data)
    goTasks(res.task_id)
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

async function submitItg() {
  if (!itg.spatial_path || !itg.tiff_path) {
    ElMessage.warning('请填写矢量与 TIFF 文件路径')
    return
  }
  loadingItg.value = true
  try {
    const res = await geosApi.integrate({ ...itg })
    goTasks(res.task_id)
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loadingItg.value = false
  }
}
</script>

<style scoped>
.card { margin-bottom: 16px; }
</style>
