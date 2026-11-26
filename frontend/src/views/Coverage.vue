// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

<template>
  <el-card shadow="never" class="card">
    <template #header>覆盖计算（异步任务，提交后自动跳转任务中心查看进度与产物）</template>
    <el-form :model="cov" label-width="130px" size="default">
      <!-- DEM 地图选择：单独成行置于参数输入上方，列表分页（5 行/页）+ 勾选 + 筛选 -->
      <el-form-item label="DEM 地图">
        <div class="dem-picker">
          <div class="dem-toolbar">
            <el-input v-model="demFilter" placeholder="按文件名筛选…" clearable style="width: 220px" @input="demPage = 1" />
            <el-button size="small" :disabled="!cov.dem_path" @click="cov.dem_path = ''">不使用地形（平坦）</el-button>
            <span class="hint">单选勾选 DEM 参与覆盖计算；不选 = 平坦地形。DEM 文件在「地理空间数据管理-栅格数据」页导入维护</span>
          </div>
          <el-table :data="pagedDems" v-loading="loadingDems" size="small" border max-height="232"
                    highlight-current-row @row-click="r => (cov.dem_path = r.name)">
            <el-table-column width="44" align="center">
              <template #default="{ row }">
                <el-radio v-model="cov.dem_path" :value="row.name"><span></span></el-radio>
              </template>
            </el-table-column>
            <el-table-column prop="name" label="文件名" show-overflow-tooltip />
            <el-table-column label="大小" width="96">
              <template #default="{ row }">{{ fmtSize(row.size) }}</template>
            </el-table-column>
            <!-- 需求 23：大小列后新增行内预览（仅 TIF 出图，不带底图） -->
            <el-table-column label="操作" width="70" align="center">
              <template #default="{ row }">
                <el-button link type="success" size="small" @click.stop="openDemPreview(row)">预览</el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-pagination v-model:current-page="demPage" :page-size="5" :total="filteredDems.length"
                         layout="total, prev, pager, next" background size="small" class="dem-pager" />
        </div>
      </el-form-item>
      <el-row :gutter="16">
        <el-col :span="8">
          <el-form-item label="经度 lon" required>
            <el-input-number v-model="cov.lon" :precision="6" :step="0.01" style="width: 100%" />
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="纬度 lat" required>
            <el-input-number v-model="cov.lat" :precision="6" :step="0.01" style="width: 100%" />
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="高度 (m)">
            <!-- 需求 91：高度必须为正，负数会使上游限距计算失效 -->
            <el-input-number v-model="cov.altitude" :min="1" style="width: 100%" />
          </el-form-item>
        </el-col>
      </el-row>
      <el-row :gutter="16">
        <el-col :span="8">
          <el-form-item label="频率 (MHz)">
            <el-input-number v-model="cov.frequency" style="width: 100%" />
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="发射功率 (dBm)">
            <el-input-number v-model="cov.power" style="width: 100%" />
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="天线增益 (dBi)">
            <el-input-number v-model="cov.antenna_gain" style="width: 100%" />
          </el-form-item>
        </el-col>
      </el-row>
      <el-row :gutter="16">
        <el-col :span="8">
          <el-form-item label="俯仰角 (°)">
            <!-- 需求 90：一位小数精度，步长 0.1 -->
            <el-input-number v-model="cov.elevation_angle" :precision="1" :step="0.1" style="width: 100%" />
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="最小仰角 (°)">
            <!-- 需求 107：最小仰角接入天线垂直方向图下缘衰减，仅地形模式生效 -->
            <el-input-number v-model="cov.min_elevation" :precision="1" :step="0.1" style="width: 100%" />
            <div class="hint">天线垂直方向图下缘（低于该仰角的方向衰减），仅选择 DEM 地形时生效</div>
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
            <!-- 需求 107：该值仅作覆盖半径的上限截断，默认 0 = 按仰角自动限定 -->
            <el-input-number v-model="cov.max_distance" :min="0" style="width: 100%" />
            <div class="hint">覆盖半径由功率/模型/地形决定，该值仅作上限截断；0 = 按仰角自动限定</div>
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="计算步长 (m)">
            <!-- 需求 107：步长真实接入地形射线采样，范围 10~1000 -->
            <el-input-number v-model="cov.step_distance" :min="10" :max="1000" style="width: 100%" />
            <div class="hint">地形射线采样步长（10~1000，超出自动钳制），仅选择 DEM 地形时生效</div>
          </el-form-item>
        </el-col>
      </el-row>
      <el-form-item>
        <el-button type="primary" :loading="loading" @click="submitCov">提交覆盖计算</el-button>
      </el-form-item>
    </el-form>
  </el-card>

  <!-- 需求 23：DEM 行内预览弹窗（仅出图，不带底图） -->
  <el-dialog v-model="dpDlg.visible" :title="dpDlg.title" width="720px" destroy-on-close>
    <div class="pv-tif">
      <img v-if="!dpDlg.fail" :src="dpDlg.url" @error="dpDlg.fail = true" alt="DEM 预览" />
      <el-empty v-else description="该 DEM 暂不支持出图渲染" :image-size="80" />
    </div>
  </el-dialog>
</template>

<script setup>
import { reactive, ref, computed, inject, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { demApi } from '../api'

const switchTab = inject('switchTab', null)

// 与上游 propagation_model_t 枚举对应
const MODELS = [
  { value: 0, label: '0 - 自由空间' },
  { value: 1, label: '1 - Okumura-Hata' },
  { value: 2, label: '2 - COST-231' },
  { value: 3, label: '3 - SUI' },
  { value: 4, label: '4 - 自定义衰减' }
]

// 需求 23：DEM 行内预览（仅 TIF 出图，不带底图）
const dpDlg = reactive({ visible: false, title: '', url: '', fail: false })
function openDemPreview(row) {
  if (!row || !row.name) return
  dpDlg.title = '预览 - ' + row.name
  dpDlg.fail = false
  dpDlg.url = demApi.renderUrl(row.name) + '&_ts=' + Date.now()
  dpDlg.visible = true
}

const cov = reactive({
  lon: 116.3, lat: 39.9, altitude: 100, frequency: 3500, power: 40,
  antenna_gain: 0, elevation_angle: 5, min_elevation: 1, model: 0,
  max_distance: 0, step_distance: 100, dem_path: ''
})
const dems = ref([])
const loading = ref(false)
const loadingDems = ref(false)
const demFilter = ref('')
const demPage = ref(1)

/** 筛选 → 分页（5 行/页） */
const filteredDems = computed(() => {
  const kw = demFilter.value.trim().toLowerCase()
  return kw ? dems.value.filter(d => String(d.name || '').toLowerCase().includes(kw)) : dems.value
})
const pagedDems = computed(() => filteredDems.value.slice((demPage.value - 1) * 5, demPage.value * 5))

function fmtSize(n) {
  const v = Number(n)
  if (!Number.isFinite(v) || v < 0) return '-'
  const u = ['B', 'KB', 'MB', 'GB']
  let i = 0
  let x = v
  while (x >= 1024 && i < u.length - 1) { x /= 1024; i++ }
  return `${x.toFixed(i === 0 || x >= 100 ? 0 : 1)} ${u[i]}`
}

async function loadDems() {
  loadingDems.value = true
  try {
    const data = await demApi.list()
    dems.value = data.dems || []
  } catch (e) { /* DEM 列表失败不阻塞覆盖计算 */ } finally {
    loadingDems.value = false
  }
}

// 需求 37：DEM 地理范围缓存（name → bbox=[xmin,ymin,xmax,ymax]，经纬度）；null 表示不可得
const demBboxCache = {}
async function getDemBbox(name) {
  if (demBboxCache[name] !== undefined) return demBboxCache[name]
  let bbox = null
  try {
    const meta = await demApi.preview(name)
    if (meta && Array.isArray(meta.bbox) && meta.bbox.length === 4) bbox = meta.bbox.map(Number)
  } catch { /* 取不到范围时不校验 */ }
  // 仅当范围呈经纬度量级才用于校验，避免投影坐标（米）误拦
  if (bbox && !(bbox[0] >= -180 && bbox[0] <= 180 && bbox[1] >= -90 && bbox[1] <= 90 &&
                bbox[2] >= -180 && bbox[2] <= 180 && bbox[3] >= -90 && bbox[3] <= 90)) {
    bbox = null
  }
  demBboxCache[name] = bbox
  return bbox
}

async function submitCov() {
  if (cov.lon == null || cov.lat == null) {
    ElMessage.warning('请填写发射点经纬度')
    return
  }
  // 需求 37：选中 DEM 时校验经纬度必须在 DEM 地理范围内，越界弹窗提示并退出计算
  if (cov.dem_path) {
    const bbox = await getDemBbox(cov.dem_path)
    if (bbox && (cov.lon < bbox[0] || cov.lon > bbox[2] || cov.lat < bbox[1] || cov.lat > bbox[3])) {
      ElMessageBox.alert(
        `发射点（经度 ${cov.lon}，纬度 ${cov.lat}）不在所选 DEM「${cov.dem_path}」的地理范围内` +
        `（经度 ${bbox[0]} ~ ${bbox[2]}，纬度 ${bbox[1]} ~ ${bbox[3]}），已退出本次计算。`,
        '经纬度超出 DEM 范围',
        { type: 'warning', confirmButtonText: '知道了' }
      ).catch(() => {})
      return
    }
  }
  loading.value = true
  try {
    const data = { ...cov }
    if (!data.dem_path) delete data.dem_path
    const res = await demApi.coverage(data)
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
.pv-tif {
  display: flex; align-items: center; justify-content: center;
  min-height: 200px; max-height: 420px; overflow: auto;
  background: #fff; border: 1px solid #dcdfe6; border-radius: 4px; padding: 12px;
}
.pv-tif img { max-width: 100%; max-height: 396px; object-fit: contain; image-rendering: pixelated; }
.card { margin-bottom: 16px; }
.dem-picker { width: 100%; }
.dem-toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
.dem-pager { display: flex; justify-content: flex-end; margin-top: 8px; }
</style>
