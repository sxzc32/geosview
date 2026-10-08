<template>
  <el-row :gutter="16">
    <!-- 左：DEM 地图管理 -->
    <el-col :span="8">
      <el-card shadow="never" class="card">
        <template #header>DEM 地图管理</template>
        <div class="upload-row">
          <el-upload :show-file-list="false" :http-request="doUpload" accept=".tif,.tiff,.asc,.hgt,.img">
            <el-button type="primary" size="small" :loading="uploading">导入 DEM</el-button>
          </el-upload>
          <el-button size="small" @click="loadList">刷新</el-button>
          <span class="hint">支持 tif / tiff / asc / hgt / img</span>
        </div>
        <el-table :data="dems" v-loading="loadingList" size="small" border max-height="640">
          <el-table-column prop="name" label="文件名" show-overflow-tooltip />
          <el-table-column label="大小" width="90">
            <template #default="{ row }">{{ fmtSize(row.size) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="150" class-name="op-col">
            <template #default="{ row }">
              <el-button text type="success" size="small" @click="openPreview(row)">预览</el-button>
              <el-button text type="primary" size="small" @click="doRename(row.name)">修改</el-button>
              <el-popconfirm title="确认删除该 DEM？" @confirm="doDelete(row.name)">
                <template #reference>
                  <el-button text type="danger" size="small">删除</el-button>
                </template>
              </el-popconfirm>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无 DEM 文件" :image-size="60" />
          </template>
        </el-table>
      </el-card>
    </el-col>

    <!-- 右：高程融合 -->
    <el-col :span="16">
      <el-card shadow="never" class="card">
        <template #header>DEM 高程融合（手绘或导入矢量，对覆盖区域自定义高度并融合，异步任务）</template>
        <el-form label-width="110px" size="default">
          <el-row :gutter="16">
            <el-col :span="8">
              <el-form-item label="DEM 文件" required>
                <el-select v-model="form.dem" placeholder="选择 DEM 文件" style="width: 100%">
                  <el-option v-for="d in dems" :key="d.name" :label="d.name" :value="d.name" />
                </el-select>
              </el-form-item>
            </el-col>
            <el-col :span="8">
              <el-form-item label="融合模式">
                <el-radio-group v-model="form.mode">
                  <el-radio :value="0">替换</el-radio>
                  <el-radio :value="1">抬升（原高程+高度）</el-radio>
                </el-radio-group>
              </el-form-item>
            </el-col>
            <el-col :span="8">
              <el-form-item label="默认高度 (m)">
                <el-input-number v-model="form.height" :controls="false" style="width: 100%" />
              </el-form-item>
            </el-col>
          </el-row>
          <el-form-item label="绘制区域">
            <MapDraw v-model="features" :default-height="form.height" />
          </el-form-item>
          <el-form-item>
            <el-upload :show-file-list="false" accept=".geojson,.json" :http-request="importGeojson">
              <el-button>导入 GeoJSON 矢量</el-button>
            </el-upload>
            <span class="hint" style="margin-left: 10px">
              已绘 {{ features.length }} 个区域，每个区域可在绘制时单独指定高度
            </span>
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="submitting" @click="submitMerge">提交高程融合</el-button>
          </el-form-item>
        </el-form>
      </el-card>
    </el-col>
  </el-row>
</template>

<script setup>
import { reactive, ref, inject, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { demApi } from '../api'
import MapDraw from './components/MapDraw.vue'

const switchTab = inject('switchTab', null)

const dems = ref([])
const loadingList = ref(false)
const uploading = ref(false)
const submitting = ref(false)
const form = reactive({ dem: '', mode: 0, height: 100 })
const features = ref([])

function fmtSize(n) {
  if (n == null) return '-'
  if (n > 1024 * 1024) return (n / 1024 / 1024).toFixed(1) + ' MB'
  if (n > 1024) return (n / 1024).toFixed(1) + ' KB'
  return n + ' B'
}

async function loadList() {
  loadingList.value = true
  try {
    const data = await demApi.list()
    dems.value = data.dems || []
    if (form.dem && !dems.value.some(d => d.name === form.dem)) form.dem = ''
    if (!form.dem && dems.value.length) form.dem = dems.value[0].name
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loadingList.value = false
  }
}

async function doUpload({ file }) {
  uploading.value = true
  try {
    await demApi.upload(file)
    ElMessage.success(`已上传 ${file.name}`)
    await loadList()
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    uploading.value = false
  }
}

/** 单条预览：新窗口打开整页预览（另一页：底图 + 覆盖范围框 + 高程渲染叠加） */
function openPreview(row) {
  window.open(location.origin + location.pathname + '#/preview/dem?name=' + encodeURIComponent(row.name), '_blank')
}

async function doDelete(name) {
  try {
    await demApi.remove(name)
    ElMessage.success(`已删除 ${name}`)
    await loadList()
  } catch (e) {
    ElMessage.error(e.message)
  }
}

/** 重命名（U）：扩展名自动保持不变 */
async function doRename(oldName) {
  try {
    const { value } = await ElMessageBox.prompt('请输入新文件名（扩展名自动保持不变）', `重命名 ${oldName}`, {
      inputValue: oldName,
      inputPattern: /^[\w\u4e00-\u9fa5\-. ]+$/,
      inputErrorMessage: '文件名含非法字符',
      confirmButtonText: '确定',
      cancelButtonText: '取消'
    })
    const newName = String(value || '').trim()
    // 未带扩展名时后端会沿用原扩展名，归一化后再比较，避免同名提交触发 409
    const oldExt = oldName.includes('.') ? oldName.slice(oldName.lastIndexOf('.')) : ''
    const normalized = oldExt && !newName.includes('.') ? newName + oldExt : newName
    if (normalized === oldName) {
      ElMessage.info('文件名没有改变')
      return
    }
    const res = await demApi.rename(oldName, newName)
    ElMessage.success(`已重命名为 ${res.name}`)
    await loadList()
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') ElMessage.error(e.message)
  }
}

/** 导入 GeoJSON 文件（FeatureCollection / 单 Feature / 裸几何） */
function importGeojson({ file }) {
  const reader = new FileReader()
  reader.onload = () => {
    try {
      const obj = JSON.parse(String(reader.result))
      let feats = []
      if (obj.type === 'FeatureCollection') feats = obj.features || []
      else if (obj.type === 'Feature') feats = [obj]
      else if (obj.geometry || obj.type === 'Polygon' || obj.type === 'MultiPolygon') feats = [obj]
      const normalized = feats
        .map(f => {
          const geom = f.geometry || f
          const h = f.properties && f.properties.height != null
            ? Number(f.properties.height) : form.height
          return geom && (geom.type === 'Polygon' || geom.type === 'MultiPolygon')
            ? { geometry: geom, height: h } : null
        })
        .filter(Boolean)
      if (!normalized.length) {
        ElMessage.warning('未找到 Polygon / MultiPolygon 要素')
        return
      }
      features.value = normalized
      ElMessage.success(`已导入 ${normalized.length} 个区域`)
    } catch (e) {
      ElMessage.error('GeoJSON 解析失败：' + e.message)
    }
  }
  reader.readAsText(file)
}

async function submitMerge() {
  if (!form.dem) { ElMessage.warning('请选择 DEM 文件'); return }
  if (!features.value.length) { ElMessage.warning('请先绘制或导入融合区域'); return }
  submitting.value = true
  try {
    const geojson = {
      type: 'FeatureCollection',
      features: features.value.map(f => ({
        type: 'Feature',
        properties: { height: f.height },
        geometry: f.geometry
      }))
    }
    const res = await demApi.merge({
      dem: form.dem,
      geojson,
      height: form.height,
      mode: form.mode
    })
    ElMessage.success(`已提交任务 ${res.task_id}`)
    if (switchTab) switchTab('tasks')
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    submitting.value = false
  }
}

onMounted(loadList)
</script>

<style scoped>
.card { margin-bottom: 16px; }
.upload-row { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
:deep(td.op-col .cell) { white-space: nowrap; }
</style>
