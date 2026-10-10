<template>
  <el-card shadow="never">
    <el-alert
      type="info" :closable="false" show-icon style="margin-bottom: 14px"
      title="拓扑关系为 GEOS DE-9IM 语义（2D，XY 平面）；3D 部分为距离类计算与阈值判定（按顶点 Z 插补的真 3D，几何无 Z 时按 0 高程计）。"
    />
    <el-form label-width="120px" size="default">
      <!-- 需求 53/68：矢量数据 A 列表 + 5 条分页，行首单选圈或点行选定回填 WKT 几何 A，行内「预览」弹窗 -->
      <el-form-item label="矢量数据 A">
        <div style="width: 100%">
          <el-table :data="A.rows" v-loading="A.loading" size="small" style="width: 100%"
                    highlight-current-row @row-click="A.choose">
            <!-- 需求 68：行首单选空心圆，风格同「覆盖计算」/「几何计算」选中 -->
            <el-table-column width="44" align="center">
              <template #default="{ row }">
                <el-radio v-model="A.sel" :value="row.id"><span></span></el-radio>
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
          <el-pagination background layout="prev, pager, next, total" :total="A.total"
                         :page-size="A.pageSize" :current-page="A.page"
                         style="margin-top: 6px; justify-content: flex-end" @current-change="A.onPage" />
          <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，WKT 自动填入「WKT 几何 A」输入框</div>
        </div>
      </el-form-item>
      <el-form-item label="WKT 几何 A">
        <el-input v-model="wktA" type="textarea" :rows="3" class="mono"
                  placeholder="POINT (116.3 39.9) / POINT Z (116.3 39.9 100)" />
        <div class="wkt-import">
          <!-- 需求 53：导入仅回填本输入框，不入库 -->
          <el-upload :show-file-list="false" accept=".csv" :http-request="f => importWktFile('A', f)">
            <el-button>导入 WKT 文件</el-button>
          </el-upload>
          <span class="hint">支持矢量数据「导出」的 .csv（fclass,wkt 两列），取第一条几何；仅回填输入框，不入库</span>
        </div>
      </el-form-item>
      <!-- 需求 53/68：矢量数据 B 同款列表，行首单选圈或点行选定回填 WKT 几何 B -->
      <el-form-item label="矢量数据 B">
        <div style="width: 100%">
          <el-table :data="B.rows" v-loading="B.loading" size="small" style="width: 100%"
                    highlight-current-row @row-click="B.choose">
            <el-table-column width="44" align="center">
              <template #default="{ row }">
                <el-radio v-model="B.sel" :value="row.id"><span></span></el-radio>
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
          <el-pagination background layout="prev, pager, next, total" :total="B.total"
                         :page-size="B.pageSize" :current-page="B.page"
                         style="margin-top: 6px; justify-content: flex-end" @current-change="B.onPage" />
          <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，WKT 自动填入「WKT 几何 B」输入框</div>
        </div>
      </el-form-item>
      <el-form-item label="WKT 几何 B">
        <el-input v-model="wktB" type="textarea" :rows="3" class="mono"
                  placeholder="第二几何（点 / 线 / 面，2D 或 3D）" />
        <div class="wkt-import">
          <el-upload :show-file-list="false" accept=".csv" :http-request="f => importWktFile('B', f)">
            <el-button>导入 WKT 文件</el-button>
          </el-upload>
        </div>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="loading" @click="run">执行判断</el-button>
        <el-button @click="fillSample('point2d')">示例：2D 点</el-button>
        <el-button @click="fillSample('point3d')">示例：3D 点</el-button>
        <el-button @click="fillSample('line2d')">示例：2D 线</el-button>
        <el-button @click="fillSample('line3d')">示例：3D 线</el-button>
        <el-button @click="fillSample('poly2d')">示例：2D 面</el-button>
        <el-button @click="fillSample('poly3d')">示例：3D 面</el-button>
        <!-- 需求 41：预览按钮带开关功能，点击展开/收起地图预览 -->
        <el-button class="btn-3d" @click="showMap = !showMap">{{ showMap ? '收起预览' : '预览' }}</el-button>
      </el-form-item>
    </el-form>

    <template v-if="res">
      <el-divider content-position="left">2D 拓扑关系（DE-9IM）</el-divider>
      <div class="rel-tags">
        <el-tag v-for="r in RELS" :key="r.key" size="large"
                :type="res.relations[r.key] ? 'success' : 'info'"
                :effect="res.relations[r.key] ? 'dark' : 'plain'">
          {{ res.relations[r.key] ? '✓' : '✗' }} {{ r.label }}（{{ r.key }}）
        </el-tag>
      </div>
      <div class="hint" style="margin-top: 10px">
        DE-9IM 矩阵：<span class="mono">{{ res.de9im || '—' }}</span>
        （9 字符 = A 的 内部/边界/端点 与 B 的相交维度；F=不相交，0/1/2=点/线/面维）
      </div>

      <el-divider content-position="left">距离量算</el-divider>
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="2D 距离">{{ fmt(res.distance) }}</el-descriptions-item>
        <el-descriptions-item label="3D 距离">{{ fmt(res.distance_3d) }}</el-descriptions-item>
        <el-descriptions-item label="2D 最近点对">
          <span class="mono">{{ fmtNearest(res.nearest) }}</span>
        </el-descriptions-item>
        <el-descriptions-item label="3D 最近点对">
          <span class="mono">{{ fmtNearest(res.nearest_3d) }}</span>
        </el-descriptions-item>
        <el-descriptions-item label="Hausdorff 距离">{{ fmt(res.hausdorff) }}</el-descriptions-item>
        <el-descriptions-item label="Fréchet 距离">{{ fmt(res.frechet) }}</el-descriptions-item>
      </el-descriptions>
      <div class="hint" style="margin-top: 6px">
        Hausdorff / Fréchet 为轨迹整体差异度量（主要对线类几何有意义）；显示 — 表示上游未返回。
      </div>

      <el-divider content-position="left">3D 阈值判定</el-divider>
      <div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap">
        <span>3D 间距阈值：</span>
        <el-input-number v-model="threshold" :min="0" :step="1" style="width: 140px" />
        <template v-if="res.distance_3d !== null">
          <el-tag v-if="res.distance_3d <= threshold" type="danger" effect="dark" size="large">
            接近 / 可能碰撞
          </el-tag>
          <el-tag v-else type="success" effect="dark" size="large">安全间距</el-tag>
          <span class="hint">
            3D 间距 {{ fmt(res.distance_3d) }} {{ res.distance_3d <= threshold ? '≤' : '>' }} 阈值 {{ threshold }}
          </span>
        </template>
        <span v-else class="hint">3D 距离不可用，无法判定</span>
      </div>
    </template>

    <!-- 点击「预览」后才显示地图与几何体叠加（需求 4） -->
    <template v-if="showMap">
      <el-divider content-position="left">地图预览（蓝 = A，红 = B）</el-divider>
      <MapPreview
        :wkt-a="wktA" :wkt-b="wktB" :height="320"
        :tab-name="'judge'" legend-a="几何 A" legend-b="几何 B"
      />
    </template>

    <!-- 需求 68：矢量数据行内「预览」弹窗（带底图，默认 9 级，仅显示当前对象几何） -->
    <el-dialog v-model="pvDlg.visible" :title="pvDlg.title" width="720px" destroy-on-close>
      <MapPreview :wkt-a="pvDlg.wkt" :height="360" :tab-name="'judge'" legend-a="矢量几何" />
    </el-dialog>
  </el-card>
</template>

<script setup>
import { ref, reactive, watch, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { judgeApi, featureApi } from '../api'
import MapPreview from './components/MapPreview.vue'

const showMap = ref(false)

const RELS = [
  { key: 'intersects', label: '相交' },
  { key: 'disjoint', label: '相离' },
  { key: 'contains', label: '包含' },
  { key: 'within', label: '在内' },
  { key: 'covers', label: '覆盖' },
  { key: 'covered_by', label: '被覆盖' },
  { key: 'equals', label: '相等' },
  { key: 'touches', label: '接触' },
  { key: 'crosses', label: '穿越' },
  { key: 'overlaps', label: '部分重叠' }
]

const SAMPLES = {
  point2d: ['POINT (116.30 39.90)', 'POINT (116.305 39.905)'],
  point3d: ['POINT Z (116.30 39.90 100)', 'POINT Z (116.30 39.90 105)'],
  line2d: ['LINESTRING (116.28 39.88, 116.32 39.92)',
           'LINESTRING (116.30 39.88, 116.30 39.92)'],
  line3d: ['LINESTRING Z (116.28 39.88 0, 116.32 39.92 0)',
           'LINESTRING Z (116.30 39.88 8, 116.30 39.92 8)'],
  poly2d: ['POLYGON ((116.28 39.88, 116.34 39.88, 116.34 39.94, 116.28 39.94, 116.28 39.88))',
           'POINT (116.31 39.91)'],
  poly3d: ['POLYGON Z ((116.28 39.88 0, 116.34 39.88 0, 116.34 39.94 0, 116.28 39.94 0, 116.28 39.88 0))',
           'POINT Z (116.31 39.91 3)']
}

const wktA = ref('')
const wktB = ref('')
const loading = ref(false)
const res = ref(null)
const threshold = ref(5)

/* ---- 矢量数据选择（需求 53）：A/B 各一套置顶列表 + 5 条分页，「选用」回填对应输入框（不入库） ---- */
const WKT_TYPES = 'POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION'
const wktType = wkt => (String(wkt || '').match(new RegExp(`^\\s*(${WKT_TYPES})`, 'i')) || ['', '-'])[1].toUpperCase()
const typeTag = wkt => {
  const t = wktType(wkt)
  return t.startsWith('POLYGON') || t === 'GEOMETRYCOLLECTION' ? 'success'
    : t.startsWith('LINE') ? 'warning' : t.startsWith('POINT') ? 'primary' : 'info'
}
const WKT_RE = /^\s*(POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION)\s/i

/** 单行 CSV 解析（双引号字段，支持 "" 转义），与矢量导出结构对齐 */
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

/** 导入 WKT 文件（需求 53）：.csv 与矢量「导出」结构一致，仅回填对应输入框，不入库 */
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
      const wkt = (cols.find(c => WKT_RE.test(c)) || '').trim()
      if (!wkt) continue
      if (target === 'A') wktA.value = wkt
      else wktB.value = wkt
      ElMessage.success(`已导入 WKT 到几何 ${target}`)
      return
    }
    ElMessage.warning('CSV 中未找到 WKT 几何（需 fclass,wkt 两列，wkt 以 POINT/LINESTRING/POLYGON… 开头）')
  }
  reader.readAsText(file)
}

/** 矢量列表分页状态工厂（需求 53/68，A/B 共用结构）：行首单选圈（sel）或点行选定，
 *  watch(sel) 收敛统一回填 target 输入框——行点击与 radio v-model 双路径都改 sel，任一路径失效有另一条兜底 */
function useFeatList(target, label) {
  const pageSize = 5
  const state = reactive({
    rows: [], total: 0, page: 1, loading: false, pageSize,
    sel: '',
    async load() {
      state.loading = true
      try {
        const data = await featureApi.list({ limit: pageSize, offset: (state.page - 1) * pageSize })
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
    ElMessage.success(`已选定「${row.name || '#' + row.id}」并填入 WKT 几何 ${label}`)
  })
  return state
}

/** 需求 68：矢量数据行内「预览」（A/B 共用），弹窗 MapPreview 带底图默认 9 级 */
const pvDlg = reactive({ visible: false, title: '', wkt: '' })
function previewFeat(row) {
  if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
  pvDlg.title = '预览 - ' + (row.name || '#' + row.id)
  pvDlg.wkt = row.wkt
  pvDlg.visible = true
}
const A = useFeatList(wktA, 'A')
const B = useFeatList(wktB, 'B')

function fillSample(kind) {
  const [a, b] = SAMPLES[kind]
  wktA.value = a
  wktB.value = b
}

const r6 = v => Number(v.toFixed(6))
const fmt = v => (v === null || v === undefined ? '—' : r6(v))

function fmtNearest(n) {
  if (!n) return '—'
  const p1 = n.z1 !== undefined ? `(${r6(n.x1)}, ${r6(n.y1)}, ${r6(n.z1)})` : `(${r6(n.x1)}, ${r6(n.y1)})`
  const p2 = n.z2 !== undefined ? `(${r6(n.x2)}, ${r6(n.y2)}, ${r6(n.z2)})` : `(${r6(n.x2)}, ${r6(n.y2)})`
  return `A${p1} ↔ B${p2}，距离 ${r6(n.distance)}`
}

async function run() {
  const a = wktA.value.trim()
  const b = wktB.value.trim()
  if (!a || !b) {
    ElMessage.warning('请填写 WKT 几何 A 与 B（可点示例或从矢量数据选择）')
    return
  }
  loading.value = true
  try {
    res.value = await judgeApi.run({ a, b, threshold: threshold.value })
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

onMounted(() => { A.load(); B.load() })
</script>

<style scoped>
.rel-tags { display: flex; flex-wrap: wrap; gap: 8px; }
/* 需求 29：预览立体按钮样式已提升为全局 .btn-3d（需求 30 扩展至所有页面级预览按钮） */
</style>
