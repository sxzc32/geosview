<template>
  <el-card shadow="never">
    <el-form label-width="120px" size="default">
      <!-- 需求 52：矢量数据选择置顶，改为列表 + 5 条分页，点行/「选用」回填 WKT 几何 A -->
      <el-form-item label="矢量数据">
        <div style="width: 100%">
          <el-table :data="featRows" v-loading="featLoading" size="small" style="width: 100%"
                    highlight-current-row @row-click="chooseFeat">
            <!-- 需求 64：行首单选空心圆，风格同「覆盖计算」DEM 选中 -->
            <el-table-column width="44" align="center">
              <template #default="{ row }">
                <el-radio v-model="featSel" :value="row.id"><span></span></el-radio>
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
          <el-pagination small background layout="prev, pager, next, total" :total="featTotal"
                         :page-size="featPageSize" :current-page="featPage"
                         style="margin-top: 6px; justify-content: flex-end" @current-change="onFeatPage" />
          <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，WKT 自动填入「WKT 几何 A」输入框</div>
        </div>
      </el-form-item>
      <el-form-item label="操作">
        <el-select v-model="op" filterable style="width: 320px" @change="resetParams">
          <el-option-group v-for="g in groups" :key="g.label" :label="g.label">
            <el-option v-for="o in g.options" :key="o" :value="o" :label="o" />
          </el-option-group>
        </el-select>
        <span class="hint" style="margin-left: 12px">{{ opDesc[op] || '' }}</span>
      </el-form-item>
      <el-form-item v-if="needWkt1" label="WKT 几何 A">
        <el-input v-model="wkt1" type="textarea" :rows="4" class="mono" placeholder="POINT (116.3 39.9)" />
        <div class="wkt-import">
          <!-- 需求 52：导入仅回填本输入框，不入库 -->
          <el-upload :show-file-list="false" accept=".csv" :http-request="f => importWktFile('A', f)">
            <el-button>导入 WKT 文件</el-button>
          </el-upload>
          <span class="hint">支持矢量数据「导出」的 .csv（fclass,wkt 两列），取第一条几何；仅回填输入框，不入库</span>
        </div>
      </el-form-item>
      <el-form-item v-if="needTwo" label="WKT 几何 B">
        <el-input v-model="wkt2" type="textarea" :rows="4" class="mono" placeholder="第二几何（二元操作 / 关系判断必填）" />
        <div class="wkt-import">
          <el-upload :show-file-list="false" accept=".csv" :http-request="f => importWktFile('B', f)">
            <el-button>导入 WKT 文件</el-button>
          </el-upload>
        </div>
        <!-- 需求 109：两几何最小距离时，几何 B 提供矢量数据列表选择（样式与几何 A 列表一致） -->
        <div v-if="showBList" style="width: 100%">
          <el-table :data="featRowsB" v-loading="featLoadingB" size="small" style="width: 100%"
                    highlight-current-row @row-click="chooseFeatB">
            <el-table-column width="44" align="center">
              <template #default="{ row }">
                <el-radio v-model="featSelB" :value="row.id"><span></span></el-radio>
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
          <el-pagination small background layout="prev, pager, next, total" :total="featTotalB"
                         :page-size="featPageSizeB" :current-page="featPageB"
                         style="margin-top: 6px; justify-content: flex-end" @current-change="onFeatPageB" />
          <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，WKT 自动填入「WKT 几何 B」输入框</div>
        </div>
      </el-form-item>
      <el-form-item v-for="p in params" :key="p.key" :label="p.label">
        <el-switch v-if="p.type === 'switch'" v-model="dyn[p.key]" />
        <el-select v-else-if="p.type === 'select'" v-model="dyn[p.key]" style="width: 200px">
          <el-option v-for="o in p.options" :key="o" :value="o" :label="o" />
        </el-select>
        <el-input v-else-if="p.type === 'text'" v-model="dyn[p.key]" class="mono" style="width: 320px" :placeholder="p.ph || ''" />
        <el-input-number v-else v-model="dyn[p.key]" :controls="false" style="width: 200px" />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="loading" @click="run">执行</el-button>
        <el-button @click="fillSample('polygon')">示例：面</el-button>
        <el-button @click="fillSample('line')">示例：线</el-button>
        <el-button @click="fillSample('point')">示例：点</el-button>
        <el-button @click="fillSample('multipoint')">示例：点集</el-button>
        <el-button @click="fillSample('polygon3d')">示例：3D</el-button>
      </el-form-item>
    </el-form>

    <template v-if="resultText !== null">
      <el-divider content-position="left">计算结果</el-divider>
      <el-input :model-value="resultText" type="textarea" :rows="6" readonly class="mono" />
      <div v-if="resultUnit" class="hint" style="margin-top: 6px">单位：{{ resultUnit }}</div>
      <div style="margin-top: 8px">
        <el-button size="small" @click="copy(resultText)">复制结果</el-button>
      </div>
      <el-collapse class="raw">
        <el-collapse-item title="原始响应 JSON">
          <pre class="mono pre">{{ rawJson }}</pre>
        </el-collapse-item>
      </el-collapse>
    </template>

    <!-- 需求 63：矢量数据行内「预览」弹窗（带底图，仅显示当前对象几何） -->
    <el-dialog v-model="pvDlg.visible" :title="pvDlg.title" width="720px" destroy-on-close>
      <MapPreview :wkt-a="pvDlg.wkt" :height="360" :tab-name="'geometry'" legend-a="矢量几何" />
    </el-dialog>
  </el-card>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { geosApi, featureApi } from '../api'
import MapPreview from './components/MapPreview.vue'

/* ---- 矢量数据选择（需求 52）：置顶列表 + 5 条分页，「选用」回填 WKT 几何 A（不入库） ---- */
const featRows = ref([])
const featTotal = ref(0)
const featPage = ref(1)
const featPageSize = 5
const featLoading = ref(false)
const featSel = ref('')  // 需求 64：行首单选圈选中项（feature id）

async function loadFeats() {
  featLoading.value = true
  try {
    const data = await featureApi.list({ limit: featPageSize, offset: (featPage.value - 1) * featPageSize })
    featRows.value = data.features || []
    featTotal.value = data.total || 0
  } catch (e) { featRows.value = []; featTotal.value = 0 }
  finally { featLoading.value = false }
}
function onFeatPage(p) {
  featPage.value = p
  loadFeats()
}

/** 需求 64：选中即回填——行点击与行首单选圈（radio v-model）双路径统一走 featSel，
 *  watch 收敛回填 WKT 几何 A，避免单一事件路径失效导致选中与回填脱节 */
watch(featSel, id => {
  if (id === '') return
  const row = featRows.value.find(r => r.id === id)
  if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
  wkt1.value = row.wkt
  ElMessage.success(`已选定「${row.name || '#' + row.id}」并填入 WKT 几何 A`)
})

/** 点行 → 选定该矢量（回填由 featSel 的 watch 统一处理） */
function chooseFeat(row) {
  if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
  featSel.value = row.id
}
/* ---- 需求 63：矢量数据行内预览弹窗（带底图，仅显示当前对象几何） ---- */
const pvDlg = reactive({ visible: false, title: '', wkt: '' })
function previewFeat(row) {
  if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
  pvDlg.title = '预览 - ' + (row.name || '#' + row.id)
  pvDlg.wkt = row.wkt
  pvDlg.visible = true
}

onMounted(loadFeats)

const WKT_TYPES = 'POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION'
const wktType = wkt => (String(wkt || '').match(new RegExp(`^\\s*(${WKT_TYPES})`, 'i')) || ['', '-'])[1].toUpperCase()
const typeTag = wkt => {
  const t = wktType(wkt)
  return t.startsWith('POLYGON') || t === 'GEOMETRYCOLLECTION' ? 'success'
    : t.startsWith('LINE') ? 'warning' : t.startsWith('POINT') ? 'primary' : 'info'
}

const WKT_RE = /^\s*(POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION)\s/i

/** 需求 50：导入 WKT 文件改为 .csv，与矢量数据管理「导出」结构一致（fclass,wkt 两列，
 *  BOM + 双引号包裹，可带表头），兼容旧版四列（id,name,fclass,wkt）与纯 WKT 文本 */
function parseCsvLine(line) {
  const out = []
  let cur = '', inQ = false
  for (let i = 0; i < line.length; i++) {
    const ch = line[i]
    if (inQ) {
      if (ch === '"') {
        if (line[i + 1] === '"') { cur += '"'; i++ }
        else inQ = false
      } else cur += ch
    } else if (ch === '"') inQ = true
    else if (ch === ',') { out.push(cur); cur = '' }
    else cur += ch
  }
  out.push(cur)
  return out
}

function importWktFile(target, { file }) {
  const reader = new FileReader()
  reader.onload = () => {
    let text = String(reader.result || '')
    if (text.charCodeAt(0) === 0xFEFF) text = text.slice(1) // 去 BOM
    const lines = text.split(/\r?\n/).map(l => l.trim()).filter(Boolean)
    // 跳过表头（fclass,wkt 或旧版 id,name,fclass,wkt）
    if (lines.length && /^(id|name|fclass)\s*,/i.test(lines[0])) lines.shift()
    for (const line of lines) {
      const cols = parseCsvLine(line)
      // 取本行中最像 WKT 的列（兼容 fclass,wkt 两列与旧版四列）
      const wkt = (cols.find(c => WKT_RE.test(c)) || '').trim()
      if (!wkt) continue
      if (target === 'A') wkt1.value = wkt
      else wkt2.value = wkt
      ElMessage.success(`已导入 WKT 到几何 ${target}`)
      return
    }
    ElMessage.warning('CSV 中未找到 WKT 几何（需 fclass,wkt 两列，wkt 以 POINT/LINESTRING/POLYGON… 开头）')
  }
  reader.readAsText(file)
}

const groups = [
  {
    label: '类型与量值',
    options: ['type', 'num_points', 'area', 'length', 'perimeter', 'length_3d', 'distance']
  },
  {
    label: '构造变换',
    options: ['buffer', 'convex_hull', 'concave_hull', 'envelope', 'centroid', 'simplify', 'make_valid']
  },
  {
    label: '扩展分析',
    options: ['voronoi', 'delaunay', 'triangulate', 'skeleton']
  },
  {
    label: '扩展处理',
    options: ['densify', 'boundary', 'intersection_precise', 'extract_unique_points', 'normalize']
  },
  {
    label: '仿射变换',
    options: ['affine', 'translate', 'scale', 'rotate']
  },
  {
    label: '扩展量算',
    options: ['hausdorff', 'frechet', 'distance_3d', 'distance_nearest', 'distance_nearest_3d']
  },
  {
    label: '有效性',
    options: ['is_valid', 'is_simple', 'is_empty', 'is_closed']
  },
  {
    label: '叠置分析',
    options: ['intersection', 'union', 'difference', 'sym_difference', 'intersection_precise']
  },
  {
    label: '关系判断',
    options: ['intersects', 'contains', 'within', 'equals', 'touches', 'crosses', 'overlaps', 'disjoint', 'covers', 'covered_by', 'relate', 'relate_pattern']
  },
  {
    label: '几何属性',
    options: ['dimension', 'coordinate_dimension', 'num_geometries', 'num_interior_rings']
  },
  {
    label: '转换辅助',
    options: ['to_wkb', 'from_wkb']
  }
]

const opDesc = {
  type: '几何类型名称', num_points: '顶点数（个）', area: '面积（平方米 m²）',
  length: '线长度（米 m）', perimeter: '周长（米 m）', length_3d: '线长度（米 m，含 Z 高程）',
  distance: '两几何最小距离（米 m）',
  buffer: '缓冲区分析', convex_hull: '凸包', concave_hull: '凹包',
  envelope: '外包矩形', centroid: '质心', simplify: '几何简化', make_valid: '修复无效几何',
  voronoi: '泰森多边形（Voronoi 图）', delaunay: 'Delaunay 三角网',
  triangulate: '多边形三角化', skeleton: '骨架线 / 中心线提取',
  densify: '密化插点（降低渲染折线误差）', boundary: '提取边界（面转线）',
  intersection_precise: '精确交集', extract_unique_points: '提取唯一顶点',
  normalize: '规范重排顶点顺序',
  affine: '2D 仿射矩阵变换', translate: '平移', scale: '缩放（可绕参考点）', rotate: '旋转（度，可绕参考点）',
  hausdorff: 'Hausdorff 距离（米 m，轨迹整体差异）', frechet: 'Fréchet 距离（米 m，考虑走向的相似度）',
  distance_3d: '两几何最小距离（米 m，3D）', distance_nearest: '最近点对（米 m，2D）',
  distance_nearest_3d: '最近点对（米 m，3D）',
  is_valid: '是否有效', is_simple: '是否简单', is_empty: '是否为空', is_closed: '线是否闭合',
  intersection: '交集', union: '并集', difference: '差集 A-B', sym_difference: '对称差',
  intersects: '相交？', contains: '包含？（A 含 B）', within: '被包含？（A 在 B 内）',
  equals: '相等？', touches: '邻接？', crosses: '穿越？', overlaps: '叠置？',
  disjoint: '相离？', covers: '覆盖？', covered_by: '被覆盖？',
  relate: 'DE-9IM 相交矩阵', relate_pattern: '按 DE-9IM 模式匹配',
  dimension: '几何维度（维，点0/线1/面2）', coordinate_dimension: '坐标维度（维，2D/3D）',
  num_geometries: '子几何数量（个）', num_interior_rings: '内环数量（个）',
  to_wkb: 'WKT → WKB 十六进制', from_wkb: 'WKB 十六进制 → WKT'
}

// 需要第二个几何的操作
const TWO_GEOS = new Set([
  'intersection', 'union', 'difference', 'sym_difference', 'intersection_precise',
  'distance', 'hausdorff', 'frechet', 'distance_3d', 'distance_nearest', 'distance_nearest_3d',
  'intersects', 'contains', 'within', 'equals', 'touches', 'crosses',
  'overlaps', 'disjoint', 'covers', 'covered_by', 'relate', 'relate_pattern'
])

// 各操作的可选参数（key 与上游 geos_svr 接口一致）
const OP_PARAMS = {
  buffer: [
    { key: 'distance', label: '缓冲距离', type: 'number', def: 0.01 },
    { key: 'quadsegs', label: '圆弧段数', type: 'number', def: 8 },
    { key: 'cap', label: '端点样式', type: 'select', def: 'round', options: ['round', 'flat', 'square'] },
    { key: 'join', label: '连接样式', type: 'select', def: 'round', options: ['round', 'mitre', 'bevel'] },
    { key: 'mitre_limit', label: '斜接比例限制', type: 'number', def: 5.0 }
  ],
  concave_hull: [
    { key: 'ratio', label: '凹度比率(0-1)', type: 'number', def: 0.3 },
    { key: 'allow_holes', label: '允许孔洞', type: 'switch', def: false }
  ],
  simplify: [
    { key: 'tolerance', label: '简化容差', type: 'number', def: 0.001 },
    { key: 'preserve_topology', label: '保持拓扑', type: 'switch', def: true }
  ],
  voronoi: [
    { key: 'tolerance', label: '容差', type: 'number', def: 0 },
    { key: 'only_edges', label: '仅输出边', type: 'switch', def: false }
  ],
  delaunay: [
    { key: 'tolerance', label: '容差', type: 'number', def: 0 },
    { key: 'only_edges', label: '仅输出边', type: 'switch', def: false }
  ],
  triangulate: [
    { key: 'only_edges', label: '仅输出边', type: 'switch', def: false }
  ],
  skeleton: [
    { key: 'tolerance', label: '容差', type: 'number', def: 0 }
  ],
  densify: [
    { key: 'tolerance', label: '最大段长（密化阈值）', type: 'number', def: 0.05 }
  ],
  hausdorff: [
    { key: 'densify_fraction', label: '密化分数(0-1，0 不密化)', type: 'number', def: 0 }
  ],
  frechet: [
    { key: 'densify', label: '密化分数(0-1，0 不密化)', type: 'number', def: 0 }
  ],
  translate: [
    { key: 'dx', label: 'X 平移量', type: 'number', def: 0.01 },
    { key: 'dy', label: 'Y 平移量', type: 'number', def: 0.01 }
  ],
  scale: [
    { key: 'sx', label: 'X 缩放系数', type: 'number', def: 1.5 },
    { key: 'sy', label: 'Y 缩放系数', type: 'number', def: 1.5 },
    { key: 'cx', label: '参考点 X（默认原点）', type: 'number', def: 0 },
    { key: 'cy', label: '参考点 Y（默认原点）', type: 'number', def: 0 }
  ],
  rotate: [
    { key: 'angle', label: '旋转角度（度，逆时针）', type: 'number', def: 45 },
    { key: 'cx', label: '参考点 X（默认原点）', type: 'number', def: 0 },
    { key: 'cy', label: '参考点 Y（默认原点）', type: 'number', def: 0 }
  ],
  affine: [
    { key: 'a', label: 'a（x 系数）', type: 'number', def: 1 },
    { key: 'b', label: 'b', type: 'number', def: 0 },
    { key: 'd', label: 'd', type: 'number', def: 0 },
    { key: 'e', label: 'e（y 系数）', type: 'number', def: 1 },
    { key: 'xoff', label: 'x 平移', type: 'number', def: 0 },
    { key: 'yoff', label: 'y 平移', type: 'number', def: 0 }
  ],
  relate_pattern: [
    { key: 'pattern', label: 'DE-9IM 模式', type: 'text', def: 'T*****FF*', ph: '如 T*****FF*（包含）' }
  ],
  from_wkb: [
    { key: 'wkb_hex', label: 'WKB 十六进制', type: 'text', def: '', ph: '如 0101000000…（可先 to_wkb 生成）' }
  ]
}

const SAMPLES = {
  polygon: 'POLYGON ((116.30 39.90, 116.50 39.90, 116.50 40.10, 116.30 40.10, 116.30 39.90))',
  line: 'LINESTRING (116.30 39.90, 116.45 40.00, 116.60 39.95)',
  point: 'POINT (116.40 40.00)',
  multipoint: 'MULTIPOINT ((116.30 39.90), (116.50 39.90), (116.40 40.10), (116.35 40.00))',
  polygon3d: 'POLYGON Z ((116.30 39.90 50, 116.50 39.90 60, 116.50 40.10 80, 116.30 40.10 50, 116.30 39.90 50))'
}

const op = ref('area')
const wkt1 = ref(SAMPLES.polygon)
const wkt2 = ref('POLYGON ((116.40 39.95, 116.60 39.95, 116.60 40.05, 116.40 40.05, 116.40 39.95))')
const dyn = reactive({})
const loading = ref(false)
const resultText = ref(null)
const rawJson = ref('')

const needTwo = computed(() => TWO_GEOS.has(op.value))
const params = computed(() => OP_PARAMS[op.value] || [])
const needWkt1 = computed(() => op.value !== 'from_wkb')

// 需求 28/51：量值类操作结果的单位描述（需求 51：距离统一采用米，不随输入坐标系变化）
const RESULT_UNITS = {
  area: '平方米（m²）',
  length: '米（m）',
  perimeter: '米（m）',
  length_3d: '米（m，含 Z 高程）',
  distance: '米（m）',
  distance_3d: '米（m，3D）',
  distance_nearest: '米（m）',
  distance_nearest_3d: '米（m，3D）',
  hausdorff: '米（m）',
  frechet: '米（m）',
  num_points: '个（无量纲）',
  num_geometries: '个（无量纲）',
  num_interior_rings: '个（无量纲）',
  dimension: '维（无量纲）',
  coordinate_dimension: '维（无量纲）'
}
const resultUnit = computed(() => RESULT_UNITS[op.value] || '')

function resetParams() {
  Object.keys(dyn).forEach(k => delete dyn[k])
  for (const p of OP_PARAMS[op.value] || []) dyn[p.key] = p.def
  resultText.value = null
}
resetParams()

/* ---- 需求 109：两几何最小距离（distance / distance_3d）时，几何 B 提供矢量数据列表选择 ---- */
const featRowsB = ref([])
const featTotalB = ref(0)
const featPageB = ref(1)
const featPageSizeB = 5
const featLoadingB = ref(false)
const featSelB = ref('')

const showBList = computed(() => op.value === 'distance' || op.value === 'distance_3d')

async function loadFeatsB() {
  featLoadingB.value = true
  try {
    const data = await featureApi.list({ limit: featPageSizeB, offset: (featPageB.value - 1) * featPageSizeB })
    featRowsB.value = data.features || []
    featTotalB.value = data.total || 0
  } catch (e) { featRowsB.value = []; featTotalB.value = 0 }
  finally { featLoadingB.value = false }
}
function onFeatPageB(p) {
  featPageB.value = p
  loadFeatsB()
}
watch(featSelB, id => {
  if (id === '') return
  const row = featRowsB.value.find(r => r.id === id)
  if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
  wkt2.value = row.wkt
  ElMessage.success(`已选定「${row.name || '#' + row.id}」并填入 WKT 几何 B`)
})
function chooseFeatB(row) {
  if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
  featSelB.value = row.id
}
watch(showBList, v => { if (v && !featRowsB.value.length) loadFeatsB() })

function fillSample(kind) {
  wkt1.value = SAMPLES[kind]
}

async function run() {
  const payload = { op: op.value }
  if (needWkt1.value) {
    const wkt = wkt1.value.trim()
    if (!wkt) {
      ElMessage.warning('请输入 WKT 几何 A')
      return
    }
    payload.wkt = wkt
  }
  if (needTwo.value) {
    if (!wkt2.value.trim()) {
      ElMessage.warning(`操作 ${op.value} 需要第二个 WKT 几何`)
      return
    }
    payload.wkt2 = wkt2.value.trim()
  }
  if (op.value === 'from_wkb' && !String(dyn.wkb_hex || '').trim()) {
    ElMessage.warning('请输入 WKB 十六进制（可先执行 to_wkb 生成）')
    return
  }
  for (const p of params.value) payload[p.key] = dyn[p.key]

  loading.value = true
  try {
    const res = await geosApi.geometry(payload)
    if (res.result !== undefined) resultText.value = res.result
    else if (res.distance !== undefined && res.nearest) {
      const n = res.nearest
      const pts = n.z1 !== undefined
        ? `A(${n.x1}, ${n.y1}, ${n.z1}) ↔ B(${n.x2}, ${n.y2}, ${n.z2})`
        : `A(${n.x1}, ${n.y1}) ↔ B(${n.x2}, ${n.y2})`
      resultText.value = `${res.distance}\n最近点对：${pts}`
    }
    else if (res.bool !== undefined) resultText.value = String(res.bool) + (res.reason ? `（${res.reason}）` : '')
    else if (res.value !== undefined) resultText.value = String(res.value)
    else if (res.text !== undefined) resultText.value = res.text
    else resultText.value = JSON.stringify(res)
    rawJson.value = JSON.stringify(res, null, 2)
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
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
</script>

<style scoped>
.raw { margin-top: 12px; }
.pre { margin: 0; white-space: pre-wrap; word-break: break-all; }
.wkt-import {
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  width: 100%; margin-top: 6px;
}
</style>
