// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

<template>
  <el-card shadow="never">
    <el-alert
      type="info" :closable="false" show-icon style="margin-bottom: 14px"
      title="对地理空间数据库（geos_features）做几何查询：构建查询几何（地图手绘 / 圆选 / 矩形 / 粘贴 WKT / 矢量选择），选择空间关系后执行；命中要素列表展示并在地图高亮，点击要素可互相定位。圆选按 WGS84 经纬度换算（1° 纬度 ≈ 111320 m）。"
    />
    <el-form label-width="110px" size="default">
      <!-- 需求 73：矢量数据下拉改列表（空间判断同款）：行首单选圈或点行选定回填查询几何，行内「预览」弹窗 -->
      <el-form-item label="矢量数据">
        <div style="width: 100%">
          <el-table :data="FEAT.rows" v-loading="FEAT.loading" size="small" style="width: 100%"
                    highlight-current-row @row-click="FEAT.choose">
            <el-table-column width="44" align="center">
              <template #default="{ row }">
                <el-radio v-model="FEAT.sel" :value="row.id"><span></span></el-radio>
              </template>
            </el-table-column>
            <el-table-column prop="name" label="名称" min-width="150" show-overflow-tooltip />
            <el-table-column prop="fclass" label="分类" width="100" show-overflow-tooltip>
              <template #default="{ row }">{{ row.fclass || '未分类' }}</template>
            </el-table-column>
            <el-table-column label="类型" width="120">
              <template #default="{ row }">
                <el-tag size="small" :type="typeTag(row.wkt)">{{ typeOf(row.wkt) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="76">
              <template #default="{ row }">
                <el-button text type="primary" size="small" @click.stop="previewFeat(row)">预览</el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-pagination background layout="prev, pager, next, total" :total="FEAT.total"
                         :page-size="FEAT.pageSize" :current-page="FEAT.page"
                         style="margin-top: 6px; justify-content: flex-end" @current-change="FEAT.onPage" />
          <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，内容填入「查询几何」输入框</div>
        </div>
      </el-form-item>
      <el-form-item label="查询几何">
        <el-input v-model="queryWkt" type="textarea" :rows="3" class="mono"
                  placeholder="POLYGON ((…)) / POINT (…) / LINESTRING (…)，可直接在下方地图手绘生成" />
      </el-form-item>
      <el-form-item label="圆选助手">
        <span class="hint" style="margin-right: 6px">中心</span>
        <el-input-number v-model="circ.x" :controls="false" :precision="6" style="width: 130px" />
        <span class="hint" style="margin: 0 6px">,</span>
        <el-input-number v-model="circ.y" :controls="false" :precision="6" style="width: 130px" />
        <span class="hint" style="margin: 0 6px">半径(m)</span>
        <el-input-number v-model="circ.r" :controls="false" :min="1" style="width: 120px" />
        <el-button size="small" style="margin-left: 10px" @click="makeCircle">生成圆域</el-button>
      </el-form-item>
      <el-form-item label="矩形助手">
        <span class="hint" style="margin-right: 6px">minx</span>
        <el-input-number v-model="rect.minx" :controls="false" :precision="6" style="width: 110px" />
        <span class="hint" style="margin: 0 6px">miny</span>
        <el-input-number v-model="rect.miny" :controls="false" :precision="6" style="width: 110px" />
        <span class="hint" style="margin: 0 6px">maxx</span>
        <el-input-number v-model="rect.maxx" :controls="false" :precision="6" style="width: 110px" />
        <span class="hint" style="margin: 0 6px">maxy</span>
        <el-input-number v-model="rect.maxy" :controls="false" :precision="6" style="width: 110px" />
        <el-button size="small" style="margin-left: 10px" @click="makeRect">生成矩形</el-button>
      </el-form-item>
      <el-form-item label="空间关系">
        <el-select v-model="relation" style="width: 240px">
          <el-option v-for="r in RELATIONS" :key="r.key" :value="r.key" :label="r.label" />
        </el-select>
        <span class="hint" style="margin-left: 12px">{{ relHint }}</span>
      </el-form-item>
      <el-form-item label="限定分类">
        <el-input v-model="fclass" clearable style="width: 200px" placeholder="可选，如 fence / station" />
        <el-button type="primary" :loading="loading" style="margin-left: 12px" @click="run">执行查询</el-button>
        <el-button @click="clearResults">清空结果</el-button>
          <!-- 需求 82：预览按钮开关（参照几何处理）：展开时平滑滚动到预览区，避免新内容落在视口外像"没反应" -->
          <el-button class="btn-3d" @click="togglePreview">{{ showPreview ? '收起预览' : '预览' }}</el-button>
      </el-form-item>
    </el-form>

    <template v-if="searched">
      <el-divider content-position="left">查询结果（{{ rows.length }} 条，紫色虚线 = 查询几何）</el-divider>
      <el-table :data="rows" size="small" border max-height="260" row-key="id"
                :row-class-name="rowClass" @row-click="row => (selectedId = row.id)">
        <el-table-column prop="id" label="ID" width="64" />
        <el-table-column prop="name" label="名称" min-width="130" show-overflow-tooltip />
        <el-table-column prop="fclass" label="分类" width="100" />
        <el-table-column label="类型" width="86">
          <template #default="{ row }">
            <el-tag size="small" :type="typeTag(row.wkt)">{{ typeOf(row.wkt) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="wkt" label="WKT" min-width="200" show-overflow-tooltip class-name="mono" />
      </el-table>
      <div v-if="!rows.length" class="hint" style="margin-top: 6px">无命中要素（可尝试放宽为 intersects 关系）</div>
    </template>

    <!-- 需求 8：点击「预览」后在下方显示查询几何与命中要素的叠加 -->
    <div v-if="showPreview" ref="pvBlock">
      <el-divider content-position="left">预览叠加（蓝 = 查询几何，绿 = 命中要素）</el-divider>
      <!-- 需求 82：展开状态下执行查询后 epoch 递增强制重挂载，确保叠加始终最新 -->
      <MapPreview :key="pvEpoch" :wkt-a="queryWkt" :layers="previewLayers" :height="360"
                  tab-name="geoquery-preview" legend-a="查询几何" />
      <div v-if="!rows.length" class="hint" style="margin-top: 6px">暂无命中要素，仅显示查询几何；执行查询后此处叠加命中要素</div>
    </div>

    <el-divider content-position="left">地图（左上角工具手绘 → 自动填入查询几何；蓝 = 命中要素，点击可选中）</el-divider>
    <MapSketch
      :features="resultFeatures" :query-geom="queryGeomObj" :keep-drawn="false"
      :selected-id="selectedId" :height="420" tab-name="geoquery"
      @created="onDrawn" @select="id => (selectedId = id)"
    />

    <!-- 需求 73：矢量数据行内「预览」弹窗（带底图，默认 9 级，仅显示当前对象几何） -->
    <el-dialog v-model="pvDlg.visible" :title="pvDlg.title" width="720px" destroy-on-close>
      <MapPreview :wkt-a="pvDlg.wkt" :height="360" :tab-name="'geoquery'" legend-a="矢量几何" />
    </el-dialog>
  </el-card>
</template>

<script setup>
import { ref, reactive, computed, watch, nextTick, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { featureApi } from '../api'
import { parseWKT, toGeojson, geomToWkt } from '../wkt'
import MapSketch from './components/MapSketch.vue'
import MapPreview from './components/MapPreview.vue'

/* ---- 矢量数据列表（需求 73，空间判断同款）：5 条分页，行首单选圈或点行选定回填查询几何 ---- */
const FEAT = reactive({
  rows: [], total: 0, page: 1, loading: false, pageSize: 5,
  sel: '',
  async load() {
    FEAT.loading = true
    try {
      const data = await featureApi.list({ limit: FEAT.pageSize, offset: (FEAT.page - 1) * FEAT.pageSize })
      FEAT.rows = data.features || []
      FEAT.total = data.total || 0
    } catch (e) { FEAT.rows = []; FEAT.total = 0 }
    finally { FEAT.loading = false }
  },
  onPage(p) { FEAT.page = p; FEAT.load() },
  choose(row) {
    if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
    FEAT.sel = row.id
  }
})
watch(() => FEAT.sel, id => {
  if (id === '') return
  const row = FEAT.rows.find(r => r.id === id)
  if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
  queryWkt.value = row.wkt
  ElMessage.success(`已选定「${row.name || '#' + row.id}」并填入查询几何`)
})

/** 需求 73：矢量数据行内「预览」，弹窗 MapPreview 带底图默认 9 级 */
const pvDlg = reactive({ visible: false, title: '', wkt: '' })
function previewFeat(row) {
  if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
  pvDlg.title = '预览 - ' + (row.name || '#' + row.id)
  pvDlg.wkt = row.wkt
  pvDlg.visible = true
}

/** 需求 8/82：预览叠加开关——展开时滚动定位到预览区（页面较长，否则新内容在视口外像没反应） */
const showPreview = ref(false)
const pvEpoch = ref(0)
const pvBlock = ref(null)
function togglePreview() {
  showPreview.value = !showPreview.value
  if (showPreview.value) nextTick(() => {
    const el = pvBlock.value
    if (el && el.scrollIntoView) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
  })
}
const previewLayers = computed(() =>
  rows.value.map(r => ({ wkt: r.wkt, color: '#18a058', weight: 2.5, fillOpacity: 0.12 }))
)

const RELATIONS = [
  { key: 'intersects', label: '相交 intersects', hint: '与查询几何有任何接触（含边界），最宽松' },
  { key: 'contains', label: '包含 contains', hint: '查询几何完全包含要素（如圈选区域内的设备）' },
  { key: 'within', label: '在内 within', hint: '查询几何完全位于要素内部（如点位找所在围栏）' },
  { key: 'covers', label: '覆盖 covers', hint: '包含但允许边界接触' },
  { key: 'covered_by', label: '被覆盖 covered_by', hint: '要素覆盖查询几何（允许边界接触）' },
  { key: 'equals', label: '相等 equals', hint: '与查询几何完全相同' },
  { key: 'touches', label: '接触 touches', hint: '仅边界接触，内部不相交' },
  { key: 'crosses', label: '穿越 crosses', hint: '内部相交但互不包含（如线穿面）' },
  { key: 'overlaps', label: '部分重叠 overlaps', hint: '同维度部分重叠' },
  { key: 'disjoint', label: '相离 disjoint', hint: '与查询几何无任何接触' }
]

const f9 = v => Number(v.toFixed(9))

const queryWkt = ref('')
const relation = ref('intersects')
const fclass = ref('')
const circ = ref({ x: 116.32, y: 39.91, r: 500 })
const rect = ref({ minx: 116.30, miny: 39.89, maxx: 116.34, maxy: 39.93 })
const loading = ref(false)
const searched = ref(false)
const rows = ref([])
const selectedId = ref(null)

const relHint = computed(() => (RELATIONS.find(r => r.key === relation.value) || {}).hint || '')

/* 查询几何 → GeoJSON geometry（地图紫色虚线渲染） */
const queryGeomObj = computed(() => {
  if (!queryWkt.value.trim()) return null
  return toGeojson(parseWKT(queryWkt.value))
})

/* 命中要素 → MapSketch 的 GeoJSON Feature 列表（选中行带 __sel 高亮） */
const resultFeatures = computed(() => rows.value
  .map(r => {
    const g = toGeojson(parseWKT(r.wkt))
    return g ? { type: 'Feature', properties: { id: r.id, name: r.name, fclass: r.fclass, __sel: r.id === selectedId.value }, geometry: g } : null
  })
  .filter(Boolean))

const rowClass = ({ row }) => (row.id === selectedId.value ? 'hl-row' : '')

function typeOf(wkt) {
  const t = (parseWKT(wkt) || {}).type || ''
  return t === 'POINT' || t === 'MULTIPOINT' ? '点'
    : t.includes('LINE') ? '线' : t.includes('POLYGON') ? '面' : t
}
const typeTag = wkt => (typeOf(wkt) === '面' ? 'success' : typeOf(wkt) === '线' ? 'primary' : 'info')

/* 地图手绘完成 → WKT 填入查询几何 */
function onDrawn(geomGeojson) {
  const w = geomToWkt(geomGeojson)
  if (!w) return ElMessage.warning('绘制的几何无法转为 WKT')
  queryWkt.value = w
  FEAT.sel = ''
  ElMessage.success('已将绘制几何填入查询几何')
}

/* 圆选：中心 + 半径(米) → WGS84 等效椭圆面（经度方向按纬度收敛换算） */
function makeCircle() {
  const { x, y, r } = circ.value
  if (![x, y, r].every(Number.isFinite) || r <= 0) {
    return ElMessage.warning('请填写有效的圆心坐标与半径')
  }
  const R = 111320
  const dLat = r / R
  const dLng = r / (R * Math.max(Math.cos((y * Math.PI) / 180), 1e-6))
  const pts = []
  for (let i = 0; i <= 64; i++) {
    const t = (i / 64) * 2 * Math.PI
    pts.push(`(${f9(x + dLng * Math.cos(t))} ${f9(y + dLat * Math.sin(t))})`)
  }
  queryWkt.value = `POLYGON (${pts.join(', ')})`
  FEAT.sel = ''
}

/* 矩形助手 */
function makeRect() {
  const { minx, miny, maxx, maxy } = rect.value
  if (![minx, miny, maxx, maxy].every(Number.isFinite)) {
    return ElMessage.warning('请填写完整的矩形范围')
  }
  if (minx >= maxx || miny >= maxy) {
    return ElMessage.warning('矩形范围无效（要求 minx < maxx、miny < maxy）')
  }
  queryWkt.value = `POLYGON ((${f9(minx)} ${f9(miny)}, ${f9(maxx)} ${f9(miny)}, ${f9(maxx)} ${f9(maxy)}, ${f9(minx)} ${f9(maxy)}, ${f9(minx)} ${f9(miny)}))`
  FEAT.sel = ''
}

async function run() {
  const wkt = queryWkt.value.trim()
  if (!wkt) return ElMessage.warning('请先构建查询几何（手绘 / 圆选 / 矩形 / 粘贴 WKT）')
  loading.value = true
  try {
    const body = { wkt, relation: relation.value }
    if (fclass.value.trim()) body.fclass = fclass.value.trim()
    const res = await featureApi.query(body)
    rows.value = res.features || []
    selectedId.value = null
    searched.value = true
    if (showPreview.value) pvEpoch.value++ // 需求 82：预览展开时强制重挂载，叠加始终最新
    ElMessage.success(`查询完成，命中 ${rows.value.length} 条`)
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function clearResults() {
  rows.value = []
  selectedId.value = null
  searched.value = false
}

onMounted(() => FEAT.load())
</script>

<style scoped>
:deep(.hl-row) { background: #ecf5ff; }
</style>
