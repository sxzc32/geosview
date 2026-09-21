<template>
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
          <el-form-item label="传播模型">
            <el-select v-model="cov.model" style="width: 100%">
              <el-option v-for="m in MODELS" :key="m.value" :label="m.label" :value="m.value" />
            </el-select>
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
          <el-form-item label="DEM 地图">
            <el-select v-model="cov.dem_path" placeholder="不使用地形（平坦）" clearable style="width: 100%">
              <el-option v-for="d in dems" :key="d.name" :label="d.name" :value="d.name" />
            </el-select>
            <div class="hint">DEM 文件在「DEM 管理」页上传维护</div>
          </el-form-item>
        </el-col>
      </el-row>
      <el-form-item>
        <el-button type="primary" :loading="loading" @click="submitCov">提交覆盖计算</el-button>
      </el-form-item>
    </el-form>
  </el-card>
</template>

<script setup>
import { reactive, ref, inject, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { geosApi, demApi } from '../api'

const switchTab = inject('switchTab', null)

// 与上游 propagation_model_t 枚举对应
const MODELS = [
  { value: 0, label: '0 - 自由空间' },
  { value: 1, label: '1 - Okumura-Hata' },
  { value: 2, label: '2 - COST-231' },
  { value: 3, label: '3 - SUI' },
  { value: 4, label: '4 - 自定义衰减' }
]

const cov = reactive({
  lon: 116.3, lat: 39.9, altitude: 100, frequency: 3500, power: 40,
  antenna_gain: 0, elevation_angle: 5, min_elevation: 1, model: 0,
  max_distance: 0, step_distance: 100, dem_path: ''
})
const dems = ref([])
const loading = ref(false)

async function loadDems() {
  try {
    const data = await demApi.list()
    dems.value = data.dems || []
  } catch (e) { /* DEM 列表失败不阻塞覆盖计算 */ }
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
    ElMessage.success(`已提交任务 ${res.task_id}`)
    if (switchTab) switchTab('tasks')
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

onMounted(loadDems)
</script>

<style scoped>
.card { margin-bottom: 16px; }
</style>
