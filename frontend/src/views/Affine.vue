<template>
  <el-card shadow="never">
    <el-alert
      type="info" :closable="false" show-icon style="margin-bottom: 14px"
      title="由上游 GEOS 仿射算子计算：支持点/线/面/集合递归变换，输入带 Z 时输出保持 3D 维度。旋转正角度为逆时针；缩放/旋转缺省绕输入几何自身中心（可勾选绕指定中心）。"
    />
    <el-form label-width="120px" size="default">
      <!-- 需求 72：矢量数据下拉改列表（空间判断同款）：行首单选圈或点行选定回填输入框，行内「预览」弹窗 -->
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
                <el-tag size="small" :type="typeTag(row.wkt)">{{ wktType(row.wkt) }}</el-tag>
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
          <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，内容填入「输入几何」输入框</div>
        </div>
      </el-form-item>
      <el-form-item label="输入几何">
        <el-input v-model="wktIn" type="textarea" :rows="4" class="mono"
                  placeholder="POLYGON / LINESTRING / POINT …（2D 或带 Z）" />
      </el-form-item>
      <el-form-item label="变换类型">
        <el-select v-model="mode" style="width: 200px" @change="resetParams">
          <el-option value="translate" label="平移 translate" />
          <el-option value="scale" label="缩放 scale" />
          <el-option value="rotate" label="旋转 rotate" />
          <el-option value="affine" label="通用矩阵 affine" />
        </el-select>
        <span class="hint" style="margin-left: 12px">{{ modeHint }}</span>
      </el-form-item>

      <!-- 平移 -->
      <template v-if="mode === 'translate'">
        <el-form-item label="偏移量">
          <span class="hint" style="margin-right: 8px">dx</span>
          <el-input-number v-model="p.dx" :controls="false" style="width: 130px" />
          <span class="hint" style="margin: 0 8px">dy</span>
          <el-input-number v-model="p.dy" :controls="false" style="width: 130px" />
        </el-form-item>
      </template>

      <!-- 缩放 -->
      <template v-else-if="mode === 'scale'">
        <el-form-item label="缩放因子">
          <span class="hint" style="margin-right: 8px">sx</span>
          <el-input-number v-model="p.sx" :controls="false" style="width: 130px" />
          <span class="hint" style="margin: 0 8px">sy</span>
          <el-input-number v-model="p.sy" :controls="false" style="width: 130px" />
        </el-form-item>
        <el-form-item label="缩放中心（可选）">
          <el-checkbox v-model="useCenter" style="margin-right: 16px">绕指定中心</el-checkbox>
          <span class="hint" style="margin-right: 8px">cx</span>
          <el-input-number v-model="p.cx" :controls="false" :disabled="!useCenter" style="width: 130px" />
          <span class="hint" style="margin: 0 8px">cy</span>
          <el-input-number v-model="p.cy" :controls="false" :disabled="!useCenter" style="width: 130px" />
        </el-form-item>
      </template>

      <!-- 旋转 -->
      <template v-else-if="mode === 'rotate'">
        <el-form-item label="旋转角（度）">
          <el-input-number v-model="p.angle" :controls="false" style="width: 130px" />
          <span class="hint" style="margin-left: 10px">正角度 = 逆时针</span>
        </el-form-item>
        <el-form-item label="旋转中心（可选）">
          <el-checkbox v-model="useCenter" style="margin-right: 16px">绕指定中心</el-checkbox>
          <span class="hint" style="margin-right: 8px">cx</span>
          <el-input-number v-model="p.cx" :controls="false" :disabled="!useCenter" style="width: 130px" />
          <span class="hint" style="margin: 0 8px">cy</span>
          <el-input-number v-model="p.cy" :controls="false" :disabled="!useCenter" style="width: 130px" />
          <span class="hint" style="margin-left: 10px">勾选后绕指定中心；缺省绕几何自身中心</span>
        </el-form-item>
      </template>

      <!-- 通用矩阵 -->
      <template v-else>
        <el-form-item label="线性部分">
          <span class="hint" style="margin-right: 8px">a</span>
          <el-input-number v-model="p.a" :controls="false" style="width: 110px" />
          <span class="hint" style="margin: 0 8px">b</span>
          <el-input-number v-model="p.b" :controls="false" style="width: 110px" />
          <span class="hint" style="margin: 0 8px">d</span>
          <el-input-number v-model="p.d" :controls="false" style="width: 110px" />
          <span class="hint" style="margin: 0 8px">e</span>
          <el-input-number v-model="p.e" :controls="false" style="width: 110px" />
        </el-form-item>
        <el-form-item label="平移部分">
          <span class="hint" style="margin-right: 8px">xoff</span>
          <el-input-number v-model="p.xoff" :controls="false" style="width: 130px" />
          <span class="hint" style="margin: 0 8px">yoff</span>
          <el-input-number v-model="p.yoff" :controls="false" style="width: 130px" />
          <span class="hint" style="margin-left: 10px">x′ = a·x + b·y + xoff；y′ = d·x + e·y + yoff</span>
        </el-form-item>
      </template>

      <el-form-item>
        <el-button type="primary" :loading="busy" @click="run">执行变换</el-button>
        <el-button @click="fillSample('poly')">示例：2D 面</el-button>
        <el-button @click="fillSample('poly3d')">示例：3D 面（Z 保持）</el-button>
        <el-button v-if="wktOut" @click="useResult">结果作为新输入</el-button>
        <!-- 需求 44：预览按钮立体样式 + 开关功能，点击展开/收起地图预览 -->
        <el-button class="btn-3d" @click="showMap = !showMap">{{ showMap ? '收起预览' : '预览' }}</el-button>
      </el-form-item>
    </el-form>

    <template v-if="wktOut">
      <el-divider content-position="left">变换结果（{{ modeLabel }}）</el-divider>
      <el-input :model-value="wktOut" type="textarea" :rows="4" readonly class="mono" />
      <div style="margin-top: 6px">
        <el-button size="small" @click="copy(wktOut)">复制结果</el-button>
      </div>
    </template>

    <!-- 点击「预览」后才显示地图与几何体叠加（需求 7） -->
    <template v-if="showMap">
      <el-divider content-position="left">地图预览（蓝 = 输入，绿 = 变换结果）</el-divider>
      <MapPreview :wkt-a="wktIn" :wkt-r="wktOut" :height="320" tab-name="affine"
                  legend-a="输入几何" legend-r="变换结果" />
    </template>

    <!-- 需求 72：矢量数据行内「预览」弹窗（带底图，默认 9 级，仅显示当前对象几何） -->
    <el-dialog v-model="pvDlg.visible" :title="pvDlg.title" width="720px" destroy-on-close>
      <MapPreview :wkt-a="pvDlg.wkt" :height="360" :tab-name="'affine'" legend-a="矢量几何" />
    </el-dialog>
  </el-card>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { geosApi, featureApi } from '../api'
import { parseWKT, bboxOf } from '../wkt'
import MapPreview from './components/MapPreview.vue'

/* ---- 矢量数据列表（需求 72，空间判断同款）：5 条分页，行首单选圈或点行选定回填输入框 ---- */
const WKT_TYPES = 'POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION'
const wktType = wkt => (String(wkt || '').match(new RegExp(`^\\s*(${WKT_TYPES})`, 'i')) || ['', '-'])[1].toUpperCase()
const typeTag = wkt => {
  const t = wktType(wkt)
  return t.startsWith('POLYGON') || t === 'GEOMETRYCOLLECTION' ? 'success'
    : t.startsWith('LINE') ? 'warning' : t.startsWith('POINT') ? 'primary' : 'info'
}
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
  wktIn.value = row.wkt
  ElMessage.success(`已选定「${row.name || '#' + row.id}」并填入输入几何`)
})

/** 需求 72：矢量数据行内「预览」，弹窗 MapPreview 带底图默认 9 级 */
const pvDlg = reactive({ visible: false, title: '', wkt: '' })
function previewFeat(row) {
  if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
  pvDlg.title = '预览 - ' + (row.name || '#' + row.id)
  pvDlg.wkt = row.wkt
  pvDlg.visible = true
}

const showMap = ref(false)

const SAMPLES = {
  poly: 'POLYGON ((116.28 39.88, 116.34 39.88, 116.34 39.91, 116.31 39.91, 116.31 39.94, 116.28 39.94, 116.28 39.88))',
  poly3d: 'POLYGON Z ((116.28 39.88 10, 116.34 39.88 25, 116.34 39.91 40, 116.28 39.88 10))'
}

const DEFAULTS = {
  translate: { dx: 0, dy: 0 },
  scale: { sx: 1, sy: 1, cx: 0, cy: 0 },
  rotate: { angle: 0, cx: 0, cy: 0 },
  affine: { a: 1, b: 0, d: 0, e: 1, xoff: 0, yoff: 0 }
}

const HINTS = {
  translate: '几何按 (dx, dy) 整体平移',
  scale: 'sx/sy 分别为 X/Y 方向缩放因子；缺省绕几何自身中心，勾选后绕指定中心',
  rotate: '缺省绕几何自身中心旋转（勾选后绕指定中心），单位为度，正角度逆时针',
  affine: '通用 2D 仿射矩阵，缺省为单位阵'
}

const LABELS = { translate: '平移', scale: '缩放', rotate: '旋转', affine: '通用矩阵' }

const wktIn = ref('')
const mode = ref('translate')
const useCenter = ref(false)
const busy = ref(false)
const wktOut = ref('')
const p = ref({ ...DEFAULTS.translate })

const modeHint = computed(() => HINTS[mode.value])
const modeLabel = computed(() => LABELS[mode.value])

function resetParams() {
  p.value = { ...DEFAULTS[mode.value] }
  useCenter.value = false
}

function fillSample(kind) {
  wktIn.value = SAMPLES[kind]
}

const n = v => (Number.isFinite(v) ? v : 0)

/** 需求 100：输入几何的包围盒中心 [cx, cy]——缩放/旋转缺省绕它，保证结果与输入重叠居中可见 */
function geomCenter(wkt) {
  const parsed = parseWKT(wkt)
  const b = parsed ? bboxOf(parsed) : null // [ymin, xmin, ymax, xmax]
  if (!b) return [0, 0]
  return [(b[1] + b[3]) / 2, (b[0] + b[2]) / 2]
}

function buildPayload(wkt) {
  if (mode.value === 'translate') {
    return { op: 'translate', wkt, dx: n(p.value.dx), dy: n(p.value.dy) }
  }
  if (mode.value === 'scale') {
    // 需求 100：缺省绕输入几何自身中心缩放；勾选后绕指定中心。
    // 均换算为等效仿射矩阵：x′ = cx + sx·(x−cx) = sx·x + cx·(1−sx)
    const sx = n(p.value.sx), sy = n(p.value.sy)
    const [cx, cy] = useCenter.value ? [n(p.value.cx), n(p.value.cy)] : geomCenter(wkt)
    return { op: 'affine', wkt, a: sx, b: 0, d: 0, e: sy,
             xoff: cx * (1 - sx), yoff: cy * (1 - sy) }
  }
  if (mode.value === 'rotate') {
    // 需求 100：缺省绕输入几何自身中心旋转（原绕原点会导致结果跑出视野不可见）
    const payload = { op: 'rotate', wkt, angle: n(p.value.angle) }
    const [cx, cy] = useCenter.value ? [n(p.value.cx), n(p.value.cy)] : geomCenter(wkt)
    payload.cx = cx
    payload.cy = cy
    return payload
  }
  return { op: 'affine', wkt, a: n(p.value.a), b: n(p.value.b), d: n(p.value.d),
           e: n(p.value.e), xoff: n(p.value.xoff), yoff: n(p.value.yoff) }
}

async function run() {
  const wkt = wktIn.value.trim()
  if (!wkt) return ElMessage.warning('请先输入几何（或点示例 / 从矢量数据选择）')
  busy.value = true
  try {
    const res = await geosApi.geometry(buildPayload(wkt))
    wktOut.value = res.result
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = false
  }
}

function useResult() {
  wktIn.value = wktOut.value
  wktOut.value = ''
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制')
  } catch {
    ElMessage.warning('复制失败，请手动选择复制')
  }
}

onMounted(() => FEAT.load())
</script>
