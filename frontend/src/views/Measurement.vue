<template>
  <el-card shadow="never">
    <el-alert
      type="info" :closable="false" show-icon style="margin-bottom: 14px"
      title="距离与量算：2D/3D 最小距离与最近点对、两条轨迹整体差异（Hausdorff，不考虑走向顺序）、考虑走向顺序的轨迹相似度（Fréchet）、长度（2D/3D）、面积、周长。Hausdorff / Fréchet 主要面向线状轨迹；长度面向线，面积 / 周长面向面。"
    />
    <el-form label-width="110px" size="default">
      <!-- 需求 75：矢量数据下拉改列表（空间判断同款）：行首单选圈或点行选定回填对应输入框，行内「预览」弹窗 -->
      <el-form-item label="矢量数据 A">
        <div style="width: 100%">
          <el-table :data="FA.rows" v-loading="FA.loading" size="small" style="width: 100%"
                    highlight-current-row @row-click="FA.choose">
            <!-- 需求 75：行首单选空心圆，风格同「空间判断」列表 -->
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
          <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，内容填入「几何 A」输入框</div>
        </div>
      </el-form-item>
      <el-form-item label="几何 A">
        <el-input v-model="wktA" type="textarea" :rows="3" class="mono"
                  placeholder="LINESTRING / POLYGON / POINT …（2D 或带 Z）" />
      </el-form-item>
      <el-form-item label="矢量数据 B">
        <div style="width: 100%">
          <el-table :data="FB.rows" v-loading="FB.loading" size="small" style="width: 100%"
                    highlight-current-row @row-click="FB.choose">
            <!-- 需求 75：行首单选空心圆，风格同「空间判断」列表 -->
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
          <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，内容填入「几何 B」输入框</div>
        </div>
      </el-form-item>
      <el-form-item label="几何 B">
        <el-input v-model="wktB" type="textarea" :rows="3" class="mono"
                  placeholder="可选；填 B 后执行距离 / 轨迹差异计算" />
      </el-form-item>
      <el-form-item label="判定阈值">
        <el-input-number v-model="threshold" :controls="false" :min="0" :precision="6" style="width: 150px" />
        <span class="hint" style="margin-left: 10px">可选；用于距离 ≤ 阈值、轨迹相似（Fréchet ≤ 阈值）判定</span>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="busy" @click="run">执行量算</el-button>
        <el-button @click="fillSample('tracks')">示例：双轨迹差异</el-button>
        <el-button @click="fillSample('pts3d')">示例：3D 点对</el-button>
        <el-button @click="fillSample('area')">示例：面周长 / 面积</el-button>
        <!-- 需求 47：预览按钮带开关功能，点击展开/收起地图预览 -->
        <el-button class="btn-3d" @click="showMap = !showMap">{{ showMap ? '收起预览' : '预览' }}</el-button>
      </el-form-item>
    </el-form>

    <template v-if="res">
      <el-divider content-position="left">最小距离与最近点对（A ↔ B）</el-divider>
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="2D 最小距离">
          <b>{{ fmt(res.distance) }}</b>
          <el-tag v-if="has(res.distance) && threshold > 0" size="small" style="margin-left: 8px"
                  :type="res.distance <= threshold ? 'success' : 'danger'">
            {{ res.distance <= threshold ? '≤ 阈值' : '> 阈值' }} {{ threshold }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="3D 最小距离">
          <b>{{ fmt(res.distance_3d) }}</b>
          <el-tag v-if="has(res.distance_3d) && threshold > 0" size="small" style="margin-left: 8px"
                  :type="res.distance_3d <= threshold ? 'success' : 'danger'">
            {{ res.distance_3d <= threshold ? '≤ 阈值' : '> 阈值' }} {{ threshold }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="2D 最近点对">
          <span class="mono">{{ fmtNearest(res.nearest) }}</span>
        </el-descriptions-item>
        <el-descriptions-item label="3D 最近点对">
          <span class="mono">{{ fmtNearest(res.nearest_3d) }}</span>
        </el-descriptions-item>
      </el-descriptions>

      <el-divider content-position="left">轨迹差异度量（A ↔ B）</el-divider>
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="Hausdorff（整体差异）">
          <b>{{ fmt(res.hausdorff) }}</b>
          <span class="hint" style="margin-left: 8px">两轨迹间的最大偏离，不考虑走向顺序</span>
        </el-descriptions-item>
        <el-descriptions-item label="Fréchet（走向顺序相似度）">
          <b>{{ fmt(res.frechet) }}</b>
          <el-tag v-if="has(res.frechet) && threshold > 0" size="small" style="margin-left: 8px"
                  :type="res.frechet <= threshold ? 'success' : 'danger'">
            {{ res.frechet <= threshold ? '轨迹相似' : '轨迹不相似' }}（≤ / > {{ threshold }}）
          </el-tag>
          <span v-else class="hint" style="margin-left: 8px">考虑走向顺序（遛狗距离），值越小越相似</span>
        </el-descriptions-item>
      </el-descriptions>

      <el-divider content-position="left">几何量算</el-divider>
      <el-table :data="measureRows" size="small" border>
        <el-table-column prop="name" label="几何" width="90" />
        <el-table-column label="长度 (2D)">
          <template #default="{ row }">{{ fmt(row.length) }}</template>
        </el-table-column>
        <el-table-column label="长度 (3D)">
          <template #default="{ row }">{{ fmt(row.length_3d) }}</template>
        </el-table-column>
        <el-table-column label="面积">
          <template #default="{ row }">{{ fmt(row.area) }}</template>
        </el-table-column>
        <el-table-column label="周长">
          <template #default="{ row }">{{ fmt(row.perimeter) }}</template>
        </el-table-column>
      </el-table>
      <div class="hint" style="margin-top: 6px">
        长度对线状几何有意义（面为外环+内环周长可看「周长」列）；面积 / 周长面向面状几何。经纬度输入按 WGS84 测地计算，单位为米 / 平方米；投影坐标输入按坐标单位（通常为米）。
      </div>
    </template>

    <!-- 点击「预览」后才显示地图与几何体叠加（需求 10） -->
    <template v-if="showMap">
      <el-divider content-position="left">地图预览（蓝 = A，红 = B，黄虚线 = 2D 最近点对连线）</el-divider>
      <MapPreview :wkt-a="wktA" :wkt-b="wktB" :height="340" :layers="nearestLayer"
                  :tab-name="'measure'" legend-a="几何 A" legend-b="几何 B" />
    </template>

    <!-- 需求 75：矢量数据行内「预览」弹窗（带底图，默认 9 级，仅显示当前对象几何） -->
    <el-dialog v-model="pvDlg.visible" :title="pvDlg.title" width="720px" destroy-on-close>
      <MapPreview :wkt-a="pvDlg.wkt" :height="360" :tab-name="'measure'" legend-a="矢量几何" />
    </el-dialog>
  </el-card>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { judgeApi, geosApi, featureApi } from '../api'
// 格式化纯函数抽取至 src/measure.js（见 tests/measure.test.mjs）
import { isFiniteNum as has, fmt, fmtNearest } from '../measure.js'
import MapPreview from './components/MapPreview.vue'

/* ---- 矢量数据列表（需求 75，空间判断同款）：A/B 各一套，5 条分页，行首单选圈或点行选定回填对应输入框 ---- */
const WKT_TYPES = 'POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION'
const wktType = wkt => (String(wkt || '').match(new RegExp(`^\\s*(${WKT_TYPES})`, 'i')) || ['', '-'])[1].toUpperCase()
const typeTag = wkt => {
  const t = wktType(wkt)
  return t.startsWith('POLYGON') || t === 'GEOMETRYCOLLECTION' ? 'success'
    : t.startsWith('LINE') ? 'warning' : t.startsWith('POINT') ? 'primary' : 'info'
}

/** 矢量列表状态工厂（A/B 共用结构）：choose 只置 sel，watch(sel) 收敛统一回填 target——双路径互为兜底 */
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
    ElMessage.success(`已选定「${row.name || '#' + row.id}」并填入几何 ${label}`)
  })
  return state
}
/** 需求 75：矢量数据行内「预览」（A/B 共用），弹窗 MapPreview 带底图默认 9 级 */
const pvDlg = reactive({ visible: false, title: '', wkt: '' })
function previewFeat(row) {
  if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
  pvDlg.title = '预览 - ' + (row.name || '#' + row.id)
  pvDlg.wkt = row.wkt
  pvDlg.visible = true
}

const showMap = ref(false)

const wktA = ref('')
const wktB = ref('')
const FA = useFeatList(wktA, 'A')
const FB = useFeatList(wktB, 'B')
const threshold = ref(0)
const busy = ref(false)
const res = ref(null)
const measureRows = ref([])



/* 2D 最近点对连线（黄色虚线叠加层） */
const nearestLayer = computed(() => {
  const n = res.value && res.value.nearest
  if (!n || !has(n.x1)) return []
  return [{ wkt: `LINESTRING (${n.x1} ${n.y1}, ${n.x2} ${n.y2})`, color: '#f7ba2a', weight: 2, dashArray: '6 6' }]
})

/* 单几何量算：length / length_3d / area / perimeter 并发 */
async function measureOne(name, wkt) {
  const ops = ['length', 'length_3d', 'area', 'perimeter']
  const vals = await Promise.all(ops.map(op =>
    geosApi.geometry({ op, wkt }).then(r => (r && r.ok ? r.value : null)).catch(() => null)))
  const row = { name }
  ops.forEach((op, i) => { row[op] = vals[i] })
  return row
}

async function run() {
  const a = wktA.value.trim()
  const b = wktB.value.trim()
  if (!a && !b) return ElMessage.warning('请先填写几何 A（距离 / 轨迹差异还需几何 B）')
  busy.value = true
  res.value = null
  try {
    const jobs = [measureOne('A', a)]
    if (b) jobs.push(measureOne('B', b))
    const [judge, ..._] = await Promise.all([
      b ? judgeApi.run({ a, b }).catch(e => ({ __err__: e.message })) : Promise.resolve(null),
      ...jobs
    ])
    if (judge && judge.__err__) {
      ElMessage.warning(`距离 / 轨迹差异计算失败：${judge.__err__}`)
    } else {
      res.value = judge
    }
    measureRows.value = await Promise.all(jobs)
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = false
  }
}

function fillSample(kind) {
  if (kind === 'tracks') {
    wktA.value = 'LINESTRING (116.30 39.90, 116.34 39.90)'
    wktB.value = 'LINESTRING (116.30 39.90, 116.32 39.92, 116.34 39.90)'
    threshold.value = 2500 // 需求 95：距离类结果为米（需求 93 起），阈值同步改为米制
  } else if (kind === 'pts3d') {
    wktA.value = 'POINT Z (116.30 39.90 100)'
    wktB.value = 'POINT Z (116.32 39.91 130)'
    threshold.value = 30
  } else {
    wktA.value = 'POLYGON ((116.30 39.90, 116.34 39.90, 116.34 39.92, 116.32 39.92, 116.32 39.94, 116.30 39.94, 116.30 39.90))'
    wktB.value = ''
    threshold.value = 0
  }
}

onMounted(() => { FA.load(); FB.load() })
</script>

<style scoped>
.mono :deep(textarea) { font-family: 'JetBrains Mono', Consolas, monospace; font-size: 12px; }
.hint { color: #909399; font-size: 12px; }
</style>
