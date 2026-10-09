<template>
  <el-card shadow="never">
    <el-alert
      type="info" :closable="false" show-icon style="margin-bottom: 14px"
      title="几何形态与三角网/泰森由上游 GEOS 算子计算；地形建模（TIN 高程插值）、站点服务范围划分与就近分配为组合分析。坐标为平面语义（局部坐标系或经纬度均可）。"
    />
    <el-tabs v-model="subTab" type="card" class="ana-tabs">
      <!-- ============ 几何形态 ============ -->
      <el-tab-pane label="几何形态" name="shape" lazy>
        <el-form label-width="120px" size="default">
          <el-form-item label="输入几何">
            <el-select v-model="shapeSel" filterable clearable placeholder="从矢量数据选择…"
                       style="width: 260px; margin-right: 10px" @change="w => (shapeWkt = w || '')">
              <el-option v-for="f in feats" :key="f.id" :value="f.wkt"
                         :label="`${f.name}（${f.fclass || '未分类'} #${f.id}）`" />
            </el-select>
            <el-input v-model="shapeWkt" type="textarea" :rows="3" class="mono"
                      placeholder="POLYGON / LINESTRING / MULTIPOINT …" />
          </el-form-item>
          <el-form-item label="凹包参数">
            <span class="hint" style="margin-right: 8px">ratio（0~1，越小越贴近）</span>
            <el-input-number v-model="hullRatio" :min="0.01" :max="1" :step="0.05" style="width: 120px" />
            <el-checkbox v-model="hullHoles" style="margin-left: 16px">允许内环孔洞</el-checkbox>
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="busy === 'convex_hull'" @click="runShape('convex_hull', {})">凸包</el-button>
            <el-button :loading="busy === 'concave_hull'" @click="runShape('concave_hull', { ratio: hullRatio, allow_holes: hullHoles ? 1 : 0 })">凹包</el-button>
            <el-button :loading="busy === 'envelope'" @click="runShape('envelope', {})">外接矩形</el-button>
            <el-button :loading="busy === 'centroid'" @click="runShape('centroid', {})">质心</el-button>
            <el-button @click="shapeWkt = SAMPLES.shape">示例：L 形面</el-button>
            <!-- 需求 42：预览按钮带开关功能，点击展开/收起地图预览 -->
            <el-button class="btn-3d" @click="openPreviewMap('shape')">{{ showShapeMap ? '收起预览' : '预览' }}</el-button>
          </el-form-item>
        </el-form>
        <template v-if="shapeRes">
          <el-divider content-position="left">分析结果（{{ opLabel[shapeOp] }}）</el-divider>
          <el-input :model-value="shapeRes" type="textarea" :rows="3" readonly class="mono" />
        </template>
        <!-- 点击「预览」后才显示地图与几何体叠加（需求 5） -->
        <template v-if="showShapeMap">
          <el-divider content-position="left">地图预览</el-divider>
          <MapPreview :key="`shape-${shapeEpoch}`" :wkt-a="shapeWkt" :wkt-r="shapeRes" :height="300" tab-name="analysis"
                      legend-a="输入几何" legend-r="分析结果" />
        </template>
      </el-tab-pane>

      <!-- ============ 三角网与泰森 ============ -->
      <el-tab-pane label="三角网与泰森" name="mesh" lazy>
        <el-form label-width="120px" size="default">
          <el-form-item label="点集输入">
            <el-select v-model="meshSel" filterable clearable placeholder="从矢量数据选择…"
                       style="width: 260px; margin-right: 10px" @change="w => (meshWkt = w || '')">
              <el-option v-for="f in feats" :key="f.id" :value="f.wkt"
                         :label="`${f.name}（${f.fclass || '未分类'} #${f.id}）`" />
            </el-select>
            <el-input v-model="meshWkt" type="textarea" :rows="3" class="mono"
                      placeholder="MULTIPOINT ((x y), (x y), …)，至少 3 个点" />
          </el-form-item>
          <el-form-item>
            <el-checkbox v-model="meshEdges">只输出边框（线框）</el-checkbox>
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="busy === 'delaunay'" @click="runMesh('delaunay')">德劳内三角网</el-button>
            <el-button type="success" :loading="busy === 'voronoi'" @click="runMesh('voronoi')">泰森多边形</el-button>
            <el-button @click="meshWkt = SAMPLES.mesh">示例：5 点</el-button>
            <el-button class="btn-3d" @click="openPreviewMap('mesh')">{{ showMeshMap ? '收起预览' : '预览' }}</el-button>
          </el-form-item>
        </el-form>
        <template v-if="meshRes">
          <el-divider content-position="left">分析结果（{{ opLabel[meshOp] }}）</el-divider>
          <el-input :model-value="meshRes" type="textarea" :rows="4" readonly class="mono" />
        </template>
        <template v-if="showMeshMap">
          <el-divider content-position="left">地图预览</el-divider>
          <MapPreview :key="`mesh-${meshEpoch}`" :wkt-a="meshWkt" :wkt-r="meshRes" :height="300" tab-name="analysis"
                      legend-a="输入点集" legend-r="分析结果" />
        </template>
      </el-tab-pane>

      <!-- ============ 地形建模 ============ -->
      <el-tab-pane label="地形建模" name="terrain" lazy>
        <el-form label-width="120px" size="default">
          <el-form-item label="高程点集">
            <el-select v-model="terrainSel" filterable clearable placeholder="从矢量数据选择…"
                       style="width: 260px; margin-right: 10px" @change="w => (terrainWkt = w || '')">
              <el-option v-for="f in feats" :key="f.id" :value="f.wkt"
                         :label="`${f.name}（${f.fclass || '未分类'} #${f.id}）`" />
            </el-select>
            <el-input v-model="terrainWkt" type="textarea" :rows="3" class="mono"
                      placeholder="MULTIPOINT Z ((x y z), …)，至少 3 个不共线高程点" />
          </el-form-item>
          <el-form-item label="查询点（可选）">
            <el-input v-model="terrainQWkt" type="textarea" :rows="2" class="mono"
                      placeholder="MULTIPOINT ((x y), …)：对每个查询点做 TIN 线性高程插值" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="busy === 'terrain'" @click="runTerrain">生成 TIN 并插值</el-button>
            <el-button @click="fillTerrainSample">示例：5 高程点 + 2 查询点</el-button>
            <el-button class="btn-3d" @click="openPreviewMap('terrain')">{{ showTerrainMap ? '收起预览' : '预览' }}</el-button>
          </el-form-item>
        </el-form>
        <template v-if="terrainRes">
          <el-divider content-position="left">建模结果</el-divider>
          <el-descriptions :column="4" border size="small">
            <el-descriptions-item label="三角形数">{{ terrainRes.triangles }}</el-descriptions-item>
            <el-descriptions-item label="TIN 面积">{{ terrainRes.tin_area }}</el-descriptions-item>
            <el-descriptions-item label="最低高程">{{ terrainRes.zmin }}</el-descriptions-item>
            <el-descriptions-item label="最高高程">{{ terrainRes.zmax }}</el-descriptions-item>
          </el-descriptions>
          <div v-if="terrainRes.elevations.length" style="margin-top: 12px">
            <div class="hint" style="margin-bottom: 6px">查询点插值结果（TIN 线性插值；TIN 外的点无法插值）</div>
            <el-table :data="terrainRes.elevations" size="small" border max-height="260">
              <el-table-column prop="name" label="点号" width="80" />
              <el-table-column prop="x" label="X" width="120" />
              <el-table-column prop="y" label="Y" width="120" />
              <el-table-column label="插值高程" width="140">
                <template #default="{ row }">
                  <el-tag v-if="row.outside" type="info" size="small">TIN 外</el-tag>
                  <span v-else class="mono">{{ row.z }}</span>
                </template>
              </el-table-column>
            </el-table>
          </div>
          <el-collapse style="margin-top: 10px">
            <el-collapse-item title="TIN 几何（WKT，带 Z）">
              <pre class="mono pre">{{ terrainRes.tin }}</pre>
            </el-collapse-item>
          </el-collapse>
        </template>
        <template v-if="showTerrainMap">
          <el-divider content-position="left">地图预览</el-divider>
          <MapPreview :key="`terrain-${terrainEpoch}`" :wkt-a="terrainWkt" :wkt-r="terrainTin" :layers="terrainQLayers" :height="300"
                      tab-name="analysis" legend-a="高程点" legend-r="TIN 三角网" />
        </template>
      </el-tab-pane>

      <!-- ============ 站点服务 ============ -->
      <el-tab-pane label="站点服务" name="sites" lazy>
        <el-form label-width="120px" size="default">
          <el-form-item label="站点">
            <el-select v-model="sitesSel" filterable clearable placeholder="从矢量数据选择…"
                       style="width: 260px; margin-right: 10px" @change="w => (sitesWkt = w || '')">
              <el-option v-for="f in feats" :key="f.id" :value="f.wkt"
                         :label="`${f.name}（${f.fclass || '未分类'} #${f.id}）`" />
            </el-select>
            <el-input v-model="sitesWkt" type="textarea" :rows="3" class="mono"
                      placeholder="MULTIPOINT ((x y), …)，≥2 个站点；自动编号 S1、S2…" />
          </el-form-item>
          <el-form-item label="目标点（可选）">
            <el-input v-model="targetsWkt" type="textarea" :rows="2" class="mono"
                      placeholder="MULTIPOINT ((x y), …)：就近分配时必填，自动编号 T1、T2…" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="busy === 'service'" @click="runServiceArea">生成服务范围（泰森）</el-button>
            <el-button type="success" :loading="busy === 'assign'" @click="runAssign">就近分配</el-button>
            <el-button @click="sitesWkt = SAMPLES.sites; targetsWkt = SAMPLES.targets">示例：3 站点 + 4 目标</el-button>
            <el-button class="btn-3d" @click="openPreviewMap('site')">{{ showSiteMap ? '收起预览' : '预览' }}</el-button>
          </el-form-item>
        </el-form>

        <template v-if="cells.length">
          <el-divider content-position="left">服务范围（单元面积单位与坐标系一致）</el-divider>
          <el-table :data="cells" size="small" border max-height="220">
            <el-table-column label="" width="48">
              <template #default="{ row }">
                <span class="dot" :style="{ background: colorOf[row.name] }"></span>
              </template>
            </el-table-column>
            <el-table-column prop="name" label="站点" width="100" />
            <el-table-column label="站点坐标" min-width="160">
              <template #default="{ row }"><span class="mono">({{ row.x }}, {{ row.y }})</span></template>
            </el-table-column>
            <el-table-column prop="area" label="服务单元面积" width="140" />
            <el-table-column label="WKT" min-width="200" show-overflow-tooltip>
              <template #default="{ row }"><span class="mono">{{ row.wkt }}</span></template>
            </el-table-column>
          </el-table>
        </template>

        <template v-if="assignRes">
          <el-divider content-position="left">就近分配结果</el-divider>
          <div style="margin-bottom: 8px">
            <el-tag v-for="s in assignRes.summary" :key="s.name" size="small" style="margin-right: 8px"
                    :color="colorOf[s.name]" class="sum-tag">
              {{ s.name }}：{{ s.count }} 个目标
            </el-tag>
          </div>
          <el-table :data="assignRes.assignments" size="small" border max-height="260">
            <el-table-column label="" width="48">
              <template #default="{ row }">
                <span class="dot" :style="{ background: colorOf[row.site] }"></span>
              </template>
            </el-table-column>
            <el-table-column prop="name" label="目标" width="90" />
            <el-table-column label="目标坐标" min-width="140">
              <template #default="{ row }"><span class="mono">({{ row.x }}, {{ row.y }})</span></template>
            </el-table-column>
            <el-table-column label="就近站点" width="110">
              <template #default="{ row }">
                <el-tag size="small" effect="dark" :color="colorOf[row.site]" class="sum-tag">{{ row.site }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="distance" label="距离" width="120" />
          </el-table>
        </template>

        <template v-if="showSiteMap">
          <el-divider content-position="left">地图预览</el-divider>
          <MapPreview :key="`site-${siteEpoch}`" :layers="siteLayers" :height="320" tab-name="analysis" :legend="false" />
        </template>
      </el-tab-pane>
    </el-tabs>
  </el-card>
</template>

<script setup>
import { ref, computed, provide, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { geosApi, analysisApi, featureApi } from '../api'
import { parseWKT } from '../wkt'
import MapPreview from './components/MapPreview.vue'

/** 需求 5：各子页签点击「预览」后才显示地图叠加 */
const showShapeMap = ref(false)
const showMeshMap = ref(false)
const showTerrainMap = ref(false)
const showSiteMap = ref(false)

/* 需求 17：每次点击「预览」递增 epoch 强制 MapPreview 重挂载（全量清空上次图层缓存，防叠加） */
const shapeEpoch = ref(0)
const meshEpoch = ref(0)
const terrainEpoch = ref(0)
const siteEpoch = ref(0)

/** 需求 42：各子页签「预览」按钮带开关功能——点击展开（epoch 递增强制重挂载防叠加）、再点收起 */
function openPreviewMap(which) {
  if (which === 'shape') { showShapeMap.value = !showShapeMap.value; if (showShapeMap.value) shapeEpoch.value++ }
  else if (which === 'mesh') { showMeshMap.value = !showMeshMap.value; if (showMeshMap.value) meshEpoch.value++ }
  else if (which === 'terrain') { showTerrainMap.value = !showTerrainMap.value; if (showTerrainMap.value) terrainEpoch.value++ }
  else if (which === 'site') { showSiteMap.value = !showSiteMap.value; if (showSiteMap.value) siteEpoch.value++ }
}

const PALETTE = ['#1e6fff', '#e64340', '#18a058', '#f0a020', '#9254de', '#13c2c2', '#eb2f96', '#a0d911', '#fa8c16', '#2f54eb']

const SAMPLES = {
  shape: 'POLYGON ((116.28 39.88, 116.34 39.88, 116.34 39.91, 116.31 39.91, 116.31 39.94, 116.28 39.94, 116.28 39.88))',
  mesh: 'MULTIPOINT ((116.28 39.88), (116.34 39.88), (116.34 39.94), (116.28 39.94), (116.31 39.91))',
  terrainPts: 'MULTIPOINT Z ((116.28 39.88 10), (116.34 39.88 30), (116.34 39.94 60), (116.28 39.94 20), (116.31 39.91 45))',
  terrainQ: 'MULTIPOINT ((116.30 39.90), (116.33 39.92))',
  sites: 'MULTIPOINT ((116.28 39.88), (116.34 39.88), (116.32 39.94))',
  targets: 'MULTIPOINT ((116.29 39.89), (116.33 39.90), (116.32 39.93), (116.30 39.92))'
}

const opLabel = {
  convex_hull: '凸包', concave_hull: '凹包', envelope: '外接矩形', centroid: '质心',
  delaunay: '德劳内三角网', voronoi: '泰森多边形'
}

const subTab = ref('shape')
provide('activeSubTab', subTab)

const feats = ref([])
const busy = ref('')

/* ---------- 点集解析辅助 ---------- */
function collectPts(parsed, out) {
  const { type, coordinates } = parsed
  if (type === 'POINT') out.push(coordinates)
  else if (type === 'MULTIPOINT') out.push(...coordinates)
  else if (type === 'GEOMETRYCOLLECTION') coordinates.forEach(g => collectPts(g, out))
  else throw new Error(`需要点集输入，收到 ${type}`)
}

function ptsFromWkt(text, needZ = false) {
  const parsed = parseWKT(text)
  if (!parsed) throw new Error('WKT 解析失败')
  const raw = []
  collectPts(parsed, raw)
  if (!raw.length) throw new Error('未解析到任何点')
  return raw.map((c, i) => {
    const [x, y, z] = c
    if (!Number.isFinite(x) || !Number.isFinite(y)) throw new Error(`第 ${i + 1} 个点坐标非法`)
    if (z !== undefined && !Number.isFinite(z)) throw new Error(`第 ${i + 1} 个点高程非法`)
    if (needZ && z === undefined) throw new Error(`第 ${i + 1} 个点缺少高程 Z（须为 MULTIPOINT Z）`)
    return { x, y, z: z || 0 }
  })
}

const f9 = n => String(Number(n.toFixed(9)))
function ptsToWkt(pts, dim3 = false) {
  const body = pts
    .map(p => dim3 ? `(${f9(p.x)} ${f9(p.y)} ${f9(p.z)})` : `(${f9(p.x)} ${f9(p.y)})`)
    .join(', ')
  return (dim3 ? 'MULTIPOINT Z (' : 'MULTIPOINT (') + body + ')'
}

/* ---------- 几何形态 ---------- */
const shapeWkt = ref('')
const shapeSel = ref('')
const shapeRes = ref('')
const shapeOp = ref('')
const hullRatio = ref(0.3)
const hullHoles = ref(false)

async function runShape(op, params) {
  if (!shapeWkt.value.trim()) return ElMessage.warning('请先输入几何（或点示例）')
  busy.value = op
  try {
    const res = await geosApi.geometry({ op, wkt: shapeWkt.value.trim(), ...params })
    shapeRes.value = res.result
    shapeOp.value = op
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = ''
  }
}

/* ---------- 三角网与泰森 ---------- */
const meshWkt = ref('')
const meshSel = ref('')
const meshRes = ref('')
const meshOp = ref('')
const meshEdges = ref(false)

async function runMesh(op) {
  let wkt
  try {
    wkt = ptsToWkt(ptsFromWkt(meshWkt.value))
  } catch (e) {
    return ElMessage.warning(e.message)
  }
  busy.value = op
  try {
    const res = await geosApi.geometry({ op, wkt, only_edges: meshEdges.value ? 1 : 0 })
    meshRes.value = res.result
    meshOp.value = op
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = ''
  }
}

/* ---------- 地形建模 ---------- */
const terrainWkt = ref('')
const terrainSel = ref('')
const terrainQWkt = ref('')
const terrainRes = ref(null)

const terrainTin = computed(() => (terrainRes.value ? terrainRes.value.tin : ''))
const terrainQLayers = computed(() => {
  if (!terrainRes.value || !terrainRes.value.elevations.length) return []
  const inside = terrainRes.value.elevations.filter(e => !e.outside)
  const outside = terrainRes.value.elevations.filter(e => e.outside)
  const items = []
  if (inside.length) items.push({ wkt: ptsToWkt(inside), color: '#111111', weight: 3 })
  if (outside.length) items.push({ wkt: ptsToWkt(outside), color: '#888888', weight: 2, dashArray: '4 4' })
  return items
})

function fillTerrainSample() {
  terrainWkt.value = SAMPLES.terrainPts
  terrainQWkt.value = SAMPLES.terrainQ
}

async function runTerrain() {
  let points = []
  let queries = []
  try {
    points = ptsFromWkt(terrainWkt.value, true)
    if (terrainQWkt.value.trim()) queries = ptsFromWkt(terrainQWkt.value)
  } catch (e) {
    return ElMessage.warning(e.message)
  }
  busy.value = 'terrain'
  try {
    terrainRes.value = await analysisApi.terrain({ points, queries })
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = ''
  }
}

/* ---------- 站点服务 ---------- */
const sitesWkt = ref('')
const sitesSel = ref('')
const targetsWkt = ref('')
const cells = ref([])
const assignRes = ref(null)

const colorOf = computed(() => {
  const m = {}
  cells.value.forEach((c, i) => { m[c.name] = PALETTE[i % PALETTE.length] })
  return m
})

const siteLayers = computed(() => {
  const items = cells.value.map(c => ({ wkt: c.wkt, color: colorOf.value[c.name] || '#9254de' }))
  if (sitesWkt.value.trim()) items.push({ wkt: sitesWkt.value, color: '#111111', weight: 3 })
  if (assignRes.value) {
    const groups = {}
    assignRes.value.assignments.forEach(a => (groups[a.site] = groups[a.site] || []).push(a))
    Object.entries(groups).forEach(([site, list]) => {
      items.push({ wkt: ptsToWkt(list), color: colorOf.value[site] || '#e64340' })
    })
  }
  return items
})

/** 拉取服务范围并刷新 cells；返回响应或 null。不清空就近分配结果（由调用方决定）。 */
async function fetchServiceArea() {
  let sites = []
  try {
    sites = ptsFromWkt(sitesWkt.value)
  } catch (e) {
    ElMessage.warning(e.message)
    return null
  }
  busy.value = 'service'
  try {
    const res = await analysisApi.serviceArea({ sites: sites.map((p, i) => ({ name: `S${i + 1}`, x: p.x, y: p.y })) })
    cells.value = res.cells
    if (!res.cells.length) ElMessage.warning('未生成服务单元')
    return res
  } catch (e) {
    ElMessage.error(e.message)
    return null
  } finally {
    busy.value = ''
  }
}

async function runServiceArea() {
  if (await fetchServiceArea()) assignRes.value = null
}

async function runAssign() {
  let sites = []
  let targets = []
  try {
    sites = ptsFromWkt(sitesWkt.value)
    targets = ptsFromWkt(targetsWkt.value)
  } catch (e) {
    return ElMessage.warning(e.message)
  }
  if (!targets.length) return ElMessage.warning('请填写目标点集（就近分配必填）')
  busy.value = 'assign'
  try {
    assignRes.value = await analysisApi.assign({
      sites: sites.map((p, i) => ({ name: `S${i + 1}`, x: p.x, y: p.y })),
      targets: targets.map((p, i) => ({ name: `T${i + 1}`, x: p.x, y: p.y }))
    })
    if (!cells.value.length) await fetchServiceArea()
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = ''
  }
}

/* ---------- 矢量数据下拉 ---------- */
async function loadFeats() {
  try {
    const data = await featureApi.list({ limit: 200 })
    feats.value = data.features || []
  } catch (e) { /* 矢量数据不可用时下拉留空即可 */ }
}
onMounted(loadFeats)
</script>

<style scoped>
.ana-tabs :deep(.el-tabs__content) { padding-top: 10px; }
.dot { display: inline-block; width: 12px; height: 12px; border-radius: 2px; }
.sum-tag { border: none; color: #fff; }
</style>
