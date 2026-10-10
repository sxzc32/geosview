<template>
  <el-card shadow="never">
    <el-alert
      type="info" :closable="false" show-icon style="margin-bottom: 14px"
      title="几何处理算子集：边界抽稀（降数据量 / 前端渲染提速）、密化插点、提取边界（面转线）、精确交集、多边形三角化、提取唯一顶点、骨架线（Medial Axis，可用于面状道路 / 河流中心线提取）。输入带 Z 时结果保持维度。"
    />
    <el-form label-width="120px" size="default">
      <!-- 需求 74：矢量数据下拉改列表（空间判断同款）：行首单选圈或点行选定回填输入几何，行内「预览」弹窗 -->
      <el-form-item label="输入几何">
        <div style="width: 100%">
          <el-table :data="FA.rows" v-loading="FA.loading" size="small" style="width: 100%"
                    highlight-current-row @row-click="FA.choose">
            <el-table-column width="44" align="center">
              <template #default="{ row }">
                <el-radio v-model="FA.sel" :value="row.id"><span></span></el-radio>
              </template>
            </el-table-column>
            <el-table-column prop="name" label="名称" min-width="150" show-overflow-tooltip />
            <el-table-column prop="fclass" label="分类" width="100" show-overflow-tooltip>
              <template #default="{ row }">{{ row.fclass || '未分类' }}</template>
            </el-table-column>
            <el-table-column label="类型" width="120">
              <template #default="{ row }">
                <el-tag size="small" :type="typeTag(row.wkt)">{{ wktType(row.wkt) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="76">
              <template #default="{ row }">
                <el-button text type="primary" size="small" @click.stop="previewFeat(row)">预览</el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-pagination background layout="prev, pager, next, total" :total="FA.total"
                         :page-size="FA.pageSize" :current-page="FA.page"
                         style="margin-top: 6px; justify-content: flex-end" @current-change="FA.onPage" />
          <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，WKT 自动填入「输入几何」输入框</div>
        </div>
        <span class="hint" style="margin-top: 8px">当前 {{ countPts(wktIn) }} 个顶点</span>
        <el-input v-model="wktIn" type="textarea" :rows="4" class="mono" style="margin-top: 8px"
                  placeholder="POLYGON / LINESTRING / POINT …（2D 或带 Z）" />
      </el-form-item>
      <el-form-item label="处理算子">
        <el-select v-model="op" style="width: 300px">
          <el-option-group v-for="g in OP_GROUPS" :key="g.label" :label="g.label">
            <el-option v-for="o in g.ops" :key="o.key" :value="o.key" :label="o.label" />
          </el-option-group>
        </el-select>
        <span class="hint" style="margin-left: 12px">{{ opHint }}</span>
      </el-form-item>

      <!-- simplify -->
      <template v-if="op === 'simplify'">
        <el-form-item label="抽稀容差">
          <el-input-number v-model="tol" :controls="false" :min="0" :precision="6" style="width: 140px" />
          <el-checkbox v-model="topo" style="margin-left: 16px">拓扑保持（避免抽稀自相交）</el-checkbox>
        </el-form-item>
      </template>
      <!-- densify / skeleton -->
      <template v-else-if="op === 'densify' || op === 'skeleton'">
        <el-form-item :label="op === 'densify' ? '最大段长' : '容差'">
          <el-input-number v-model="tol" :controls="false" :min="0" :precision="6" style="width: 140px" />
          <span v-if="op === 'skeleton'" class="hint" style="margin-left: 12px">0 = 自动；骨架基于 Voronoi 近似并裁剪到面内</span>
        </el-form-item>
      </template>
      <!-- triangulate -->
      <template v-else-if="op === 'triangulate'">
        <el-form-item label="输出选项">
          <el-checkbox v-model="edges">仅输出三角形边线（MULTILINESTRING）</el-checkbox>
        </el-form-item>
      </template>
      <!-- intersection_precise -->
      <template v-else-if="op === 'intersection_precise'">
        <el-form-item label="第二几何">
          <!-- 需求 74：同款矢量列表，回填第二几何输入框 -->
          <div style="width: 100%">
            <el-table :data="FB.rows" v-loading="FB.loading" size="small" style="width: 100%"
                      highlight-current-row @row-click="FB.choose">
              <el-table-column width="44" align="center">
                <template #default="{ row }">
                  <el-radio v-model="FB.sel" :value="row.id"><span></span></el-radio>
                </template>
              </el-table-column>
              <el-table-column prop="name" label="名称" min-width="150" show-overflow-tooltip />
              <el-table-column prop="fclass" label="分类" width="100" show-overflow-tooltip>
                <template #default="{ row }">{{ row.fclass || '未分类' }}</template>
              </el-table-column>
              <el-table-column label="类型" width="120">
                <template #default="{ row }">
                  <el-tag size="small" :type="typeTag(row.wkt)">{{ wktType(row.wkt) }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="76">
                <template #default="{ row }">
                  <el-button text type="primary" size="small" @click.stop="previewFeat(row)">预览</el-button>
                </template>
              </el-table-column>
            </el-table>
            <el-pagination background layout="prev, pager, next, total" :total="FB.total"
                           :page-size="FB.pageSize" :current-page="FB.page"
                           style="margin-top: 6px; justify-content: flex-end" @current-change="FB.onPage" />
            <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，WKT 自动填入「第二几何」输入框</div>
          </div>
          <el-input v-model="wkt2" type="textarea" :rows="3" class="mono" style="margin-top: 8px"
                    placeholder="参与精确交集的另一几何 WKT" />
        </el-form-item>
      </template>

      <el-form-item>
        <el-button type="primary" :loading="busy" @click="run">执行处理</el-button>
        <el-button @click="fillSample('dense')">示例：密集面（抽稀）</el-button>
        <el-button @click="fillSample('river')">示例：T 形河道（骨架/中心线）</el-button>
        <el-button @click="fillSample('lshape')">示例：L 形面（三角化/边界）</el-button>
        <el-button v-if="wktOut" @click="useResult">结果作为新输入</el-button>
        <!-- 需求 46：预览按钮带开关功能，点击展开/收起地图预览 -->
        <el-button class="btn-3d" @click="showMap = !showMap">{{ showMap ? '收起预览' : '预览' }}</el-button>
      </el-form-item>
    </el-form>

    <template v-if="wktOut">
      <el-divider content-position="left">处理结果（{{ opLabel }}）</el-divider>
      <el-input :model-value="wktOut" type="textarea" :rows="4" readonly class="mono" />
      <div style="margin-top: 6px">
        <el-tag size="small" style="margin-right: 8px">顶点 {{ countPts(wktIn) }} → {{ countPts(wktOut) }}</el-tag>
        <el-tag v-if="ratioText" size="small" :type="ratioType" style="margin-right: 8px">{{ ratioText }}</el-tag>
        <el-button size="small" @click="copy(wktOut)">复制结果</el-button>
      </div>
    </template>

    <!-- 点击「预览」后才显示地图与几何体叠加（需求 9） -->
    <template v-if="showMap">
      <el-divider content-position="left">地图预览（蓝 = 输入，绿 = 结果）</el-divider>
      <MapPreview :wkt-a="wktIn" :wkt-r="wktOut" :height="320" tab-name="process"
                  legend-a="输入几何" legend-r="处理结果" />
    </template>
    <!-- 需求 74：矢量数据行内「预览」弹窗（带底图，默认 9 级，仅显示当前对象几何） -->
    <el-dialog v-model="pvDlg.visible" :title="pvDlg.title" width="720px" destroy-on-close>
      <MapPreview :wkt-a="pvDlg.wkt" :height="360" tab-name="process" legend-a="矢量几何" />
    </el-dialog>
  </el-card>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { geosApi, featureApi } from '../api'
import { parseWKT, forEachPoint } from '../wkt'
import MapPreview from './components/MapPreview.vue'

const showMap = ref(false)

const OP_GROUPS = [
  {
    label: '降量与密化',
    ops: [
      { key: 'simplify', label: '边界抽稀 simplify' },
      { key: 'densify', label: '密化插点 densify' }
    ]
  },
  {
    label: '边界与结构',
    ops: [
      { key: 'boundary', label: '提取边界 / 面转线 boundary' },
      { key: 'intersection_precise', label: '精确交集 intersection_precise' },
      { key: 'triangulate', label: '多边形三角化 triangulate' },
      { key: 'extract_unique_points', label: '提取唯一顶点 extract_unique_points' }
    ]
  },
  {
    label: '中心线',
    ops: [
      { key: 'skeleton', label: '骨架线 skeleton（Medial Axis）' }
    ]
  }
]

const HINTS = {
  simplify: 'Douglas-Peucker 抽稀：容差越大顶点越少，用于降数据量 / 渲染提速',
  densify: '按最大段长在长边上插入新点（密化插点）',
  boundary: '提取边界：面 → 线（面转线），线 → 顶点',
  intersection_precise: '两几何精确交集（OverlayNG 精确计算）',
  triangulate: '约束德劳内三角化，输入须为面 / 多面；勾选后仅输出三角形边线',
  extract_unique_points: '提取全部去重顶点，输出 MULTIPOINT',
  skeleton: '骨架线（Medial Axis）：面状道路 / 河流的中心线提取；线 / 点输入会退化为顶点'
}

const wktIn = ref('')
const wkt2 = ref('')
const op = ref('simplify')

/* ---- 矢量数据列表（需求 74，空间判断同款）：行首单选圈或点行选定回填目标输入框，
 *      行内「预览」弹窗；A=输入几何，B=第二几何（intersection_precise） ---- */
const WKT_TYPES = 'POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION'
const wktType = wkt => (String(wkt || '').match(new RegExp(`^\\s*(${WKT_TYPES})`, 'i')) || ['', '-'])[1].toUpperCase()
const typeTag = wkt => {
  const t = wktType(wkt)
  return t.startsWith('POLYGON') || t === 'GEOMETRYCOLLECTION' ? 'success'
    : t.startsWith('LINE') ? 'warning' : t.startsWith('POINT') ? 'primary' : 'info'
}

function useFeatList(target, label) {
  const state = reactive({
    rows: [], total: 0, page: 1, loading: false, pageSize: 5,
    sel: '',
    async load() {
      state.loading = true
      try {
        const data = await featureApi.list({ limit: state.pageSize, offset: (state.page - 1) * state.pageSize })
        state.rows = data.features || []
        state.total = data.total || 0
      } catch (e) { state.rows = []; state.total = 0 }
      finally { state.loading = false }
    },
    onPage(p) { state.page = p; state.load() },
    choose(row) {
      if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
      state.sel = row.id
    }
  })
  watch(() => state.sel, id => {
    if (id === '') return
    const row = state.rows.find(r => r.id === id)
    if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
    target.value = row.wkt
    ElMessage.success(`已选定「${row.name || '#' + row.id}」并填入${label}`)
  })
  return state
}
const FA = useFeatList(wktIn, '「输入几何」')
const FB = useFeatList(wkt2, '「第二几何」')

const pvDlg = reactive({ visible: false, title: '', wkt: '' })
function previewFeat(row) {
  if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
  pvDlg.title = '预览 - ' + (row.name || '#' + row.id)
  pvDlg.wkt = row.wkt
  pvDlg.visible = true
}
const tol = ref(0)
const topo = ref(true)
const edges = ref(false)
const busy = ref(false)
const wktOut = ref('')

const opHint = computed(() => HINTS[op.value] || '')
const opLabel = computed(() => (OP_GROUPS.flatMap(g => g.ops).find(o => o.key === op.value) || {}).label || op.value)

/* 顶点数对比文案：抽稀/边界为降量，densify 为增量 */
const ratioText = computed(() => {
  const a = countPts(wktIn.value), b = countPts(wktOut.value)
  if (!a || !b || a === b) return ''
  return b < a ? `顶点压缩 ${Math.round((1 - b / a) * 100)}%` : `顶点增加 ${b - a} 个`
})
const ratioType = computed(() => (countPts(wktOut.value) <= countPts(wktIn.value) ? 'success' : 'warning'))

function countPts(wkt) {
  if (!wkt || !wkt.trim()) return 0
  const p = parseWKT(wkt)
  if (!p) return 0
  let n = 0
  forEachPoint(p, () => { n++ })
  return n
}

function fillSample(kind) {
  if (kind === 'dense') {
    // 程序生成带扰动的密集圆面（48 顶点），演示抽稀效果
    const cx = 116.32, cy = 39.9, R = 0.02
    const pts = []
    for (let i = 0; i < 48; i++) {
      const t = (i / 48) * 2 * Math.PI
      const r = R * (1 + ((i % 5) - 2) * 0.02)
      pts.push(`${(cx + r * Math.cos(t)).toFixed(6)} ${(cy + r * Math.sin(t)).toFixed(6)}`)
    }
    wktIn.value = `POLYGON ((${pts.join(', ')}, ${pts[0]}))`
    op.value = 'simplify'
    tol.value = 0.002
  } else if (kind === 'river') {
    wktIn.value = 'POLYGON ((116.30 39.90, 116.32 39.90, 116.32 39.901, 116.311 39.901, 116.311 39.908, 116.32 39.908, 116.32 39.909, 116.31 39.909, 116.31 39.901, 116.30 39.901, 116.30 39.90))'
    op.value = 'skeleton'
    tol.value = 0
  } else {
    wktIn.value = 'POLYGON ((116.30 39.90, 116.34 39.90, 116.34 39.92, 116.32 39.92, 116.32 39.94, 116.30 39.94, 116.30 39.90))'
    op.value = 'triangulate'
  }
}

function useResult() {
  wktIn.value = wktOut.value
  wktOut.value = ''
  FA.sel = '' // 需求 74：结果作为新输入后清除列表选中状态
}

async function run() {
  const wkt = wktIn.value.trim()
  if (!wkt) return ElMessage.warning('请先输入几何（粘贴 WKT / 矢量选择 / 示例）')
  if (op.value === 'intersection_precise' && !wkt2.value.trim()) {
    return ElMessage.warning('精确交集需要第二几何')
  }
  busy.value = true
  try {
    const body = { op: op.value, wkt }
    if (op.value === 'simplify') {
      body.tolerance = Number.isFinite(tol.value) ? tol.value : 0.01
      body.preserve_topology = topo.value ? 1 : 0
    }
    if (op.value === 'densify' || op.value === 'skeleton') {
      body.tolerance = Number.isFinite(tol.value) ? tol.value : 0
    }
    if (op.value === 'triangulate') body.only_edges = edges.value ? 1 : 0
    if (op.value === 'intersection_precise') body.wkt2 = wkt2.value.trim()
    const res = await geosApi.geometry(body)
    if (!res || !res.ok) throw new Error((res && res.error) || '算子执行失败')
    wktOut.value = res.result
    ElMessage.success('处理完成')
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = false
  }
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制')
  } catch {
    ElMessage.warning('复制失败，请手动选择复制')
  }
}

// 需求 74：矢量数据列表在挂载时按 A/B 各自分页拉取
onMounted(() => { FA.load(); FB.load() })
</script>

<style scoped>
.mono :deep(textarea) { font-family: 'JetBrains Mono', Consolas, monospace; font-size: 12px; }
.hint { color: #909399; font-size: 12px; }
</style>
