// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

<template>
  <el-card shadow="never">
    <div class="toolbar">
      <el-input v-model="filter.q" placeholder="名称子串" clearable style="width: 160px" @keyup.enter="reload" />
      <el-input v-model="filter.fclass" placeholder="分类筛选（如 fence / station）" clearable style="width: 200px" @keyup.enter="reload" />
      <el-button type="primary" :loading="loading" @click="reload">查询</el-button>
      <el-button @click="resetFilter">重置</el-button>
      <el-button type="success" @click="openCreate()">新建矢量数据</el-button>
      <span class="hint">新建时可选择「地图手绘」绘制几何或「导入 CSV」回填几何，预览请点击行末「预览」按钮</span>
    </div>

    <el-row :gutter="12">
      <el-col :span="24">
        <el-table :data="rows" v-loading="loading" size="small" stripe highlight-current-row max-height="640"
          @current-change="row => (selected = row)">
          <el-table-column prop="id" label="ID" width="56" />
          <el-table-column prop="name" label="名称" width="150" show-overflow-tooltip />
          <el-table-column prop="fclass" label="分类" width="80" show-overflow-tooltip />
          <!-- 需求 69：分类后展示创建/修改时间 -->
          <el-table-column label="创建时间" width="150">
            <template #default="{ row }">{{ fmtTime(row.created_at) }}</template>
          </el-table-column>
          <el-table-column label="修改时间" width="150">
            <template #default="{ row }">{{ fmtTime(row.updated_at) }}</template>
          </el-table-column>
          <el-table-column label="类型" width="74">
            <template #default="{ row }">
              <el-tag size="small" :type="typeTag(row.wkt)">{{ typeOf(row.wkt) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="196" fixed="right" class-name="op-col">
            <template #default="{ row }">
              <el-button link type="success" size="small" @click="openPreview(row)">预览</el-button>
              <el-button link type="warning" size="small" @click="exportCsv(row)">导出</el-button>
              <el-button link type="primary" size="small" @click="openEdit(row)">修改</el-button>
              <el-popconfirm title="确认删除该矢量数据？" @confirm="doDelete(row)">
                <template #reference>
                  <el-button link type="danger" size="small">删除</el-button>
                </template>
              </el-popconfirm>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无矢量数据，可手绘 / 导入 / 新建" :image-size="60" />
          </template>
        </el-table>
        <div class="pager">
          <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :page-sizes="[10, 20, 50, 100]" :total="total"
            layout="total, sizes, prev, pager, next" background
              @current-change="load" @size-change="reload" />
        </div>
      </el-col>
    </el-row>

    <!-- 新建 / 编辑对话框 -->
    <!-- 需求 102：地图手绘时放大对话框（640 → 960），给绘制地图更大空间 -->
    <el-dialog v-model="dlg.visible" :title="dlg.mode === 'create' ? '新建矢量数据' : '修改矢量数据'"
               :width="dlg.inputMode === 'draw' ? '960px' : '640px'" destroy-on-close>
      <el-form label-width="90px">
        <el-form-item label="输入方式">
          <el-radio-group v-model="dlg.inputMode">
            <el-radio-button value="manual">手动输入</el-radio-button>
            <el-radio-button value="draw">地图手绘</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="名称" required>
          <el-input v-model="dlg.form.name" maxlength="120" placeholder="必填，如：园区东门围栏" />
        </el-form-item>
        <el-form-item label="分类">
          <el-input v-model="dlg.form.fclass" maxlength="30" placeholder="如：fence / station / camera" />
        </el-form-item>
        <el-form-item label="高度模式">
          <el-radio-group v-model="dlg.dims">
            <el-radio-button value="2d">2D 平面</el-radio-button>
            <el-radio-button value="3d">3D 立体（统一海拔）</el-radio-button>
          </el-radio-group>
          <el-input-number v-if="dlg.dims === '3d'" v-model="dlg.zUniform" :precision="3" :step="10"
                           size="default" style="margin-left: 16px; width: 160px"
                           controls-position="right" />
          <span v-if="dlg.dims === '3d'" class="hint" style="margin-left: 8px">米（保存时自动把所有顶点追加该海拔）</span>
          <span v-else class="hint" style="margin-left: 12px">只存 X/Y 坐标，不带高度</span>
        </el-form-item>
        <el-form-item v-if="dlg.inputMode !== 'draw'" label="WKT 几何">
          <el-input v-model="dlg.form.wkt" type="textarea" :rows="5" class="mono" placeholder="POINT (116.3 39.9) / POINT (116.3 39.9 150) / MULTIPOINT ((x y), (x y z))，支持 Z 坐标" />
          <div class="csv-import">
            <el-upload :show-file-list="false" accept=".csv" :http-request="importCsv">
              <el-button size="small">导入 CSV</el-button>
            </el-upload>
            <!-- 需求：手动输入路径也能一键加 3D 海拔 -->
            <el-button size="small" type="primary" plain :disabled="!wktCanAddZ(dlg.form.wkt)" @click="addZToWkt">↗ 转为 3D（加海拔 Z）</el-button>
            <el-input-number v-model="dlg.zValue" :precision="3" :step="10" :controls="false" size="small" style="width: 90px" placeholder="Z 米" />
            <span class="hint">自动把 POINT / MULTIPOINT 的每个点追加 Z；已是 3D 或类型非点则提示</span>
          </div>
        </el-form-item>
        <el-form-item v-if="dlg.inputMode === 'draw'" label="手绘几何">
          <MapSketch :features="dlgSketchFeats" :keep-drawn="true" :height="480" tab-name="vector-dlg"
                     :dims="dlg.dims" @created="onDlgDrawn" />
          <div class="hint">{{ dlg.mode === 'edit' ? '蓝为原要素，重画后将替换其 WKT；' : '' }}上方「高度模式」选 3D 时，手绘完成会弹统一海拔输入；2D 模式直接生成 WKT 填入</div>
        </el-form-item>
        <el-form-item label="属性 JSON">
          <el-input v-model="dlg.form.properties" type="textarea" :rows="3" class="mono" placeholder='可选，如 {"level": 1, "owner": "gis"}' />
        </el-form-item>
        <!-- 需求 85/86：新建/修改对话框不再显示「地图预览」（手绘所见即所得；手动输入亦去掉） -->
      </el-form>
      <template #footer>
        <el-button @click="dlg.visible = false">取消</el-button>
        <el-button type="primary" :loading="dlg.saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
    </el-card>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { featureApi } from '../api'
import MapSketch from './components/MapSketch.vue'
import { parseWKT, geomToWkt, toGeojson, hasZ, wktAddUniformZ } from '../wkt'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(10)
const selected = ref(null)
const filter = reactive({ fclass: '', q: '' })

const dlg = reactive({
  visible: false,
  mode: 'create',
  id: null,
  saving: false,
  inputMode: 'manual',
  dims: '2d',           // 2d / 3d —— 高度模式开关
  zUniform: 0,          // 3d 模式下统一海拔（米）
  form: { name: '', fclass: '', wkt: '', properties: '' }
})

/** 手绘参考图层：当前 WKT 转 GeoJSON 传入 MapSketch（蓝），修改模式可在原要素附近重画替换 */
const dlgSketchFeats = computed(() => {
  const parsed = parseWKT(dlg.form.wkt)
  if (!parsed) return []
  const geom = toGeojson(parsed)
  return geom ? [{ type: 'Feature', properties: {}, geometry: geom }] : []
})

const typeOf = wkt => (String(wkt || '').match(/^(POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION)/i) || [, '-'])[1] || '-'

/** 需求 69：epoch 秒 → 本地时间文本 */
function fmtTime(s) {
  const v = Number(s)
  if (!Number.isFinite(v) || v <= 0) return '-'
  const d = new Date(v * 1000)
  const p = n => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}
const typeTag = wkt => {
  const t = typeOf(wkt)
  return t.startsWith('POLYGON') || t.startsWith('MULTIPOLYGON') ? 'warning'
       : t.startsWith('LINE') ? 'primary' : 'info'
}

async function load() {
  loading.value = true
  try {
    const params = { limit: pageSize.value, offset: (page.value - 1) * pageSize.value }
    if (filter.fclass.trim()) params.fclass = filter.fclass.trim()
    if (filter.q.trim()) params.q = filter.q.trim()
    const res = await featureApi.list(params)
    rows.value = res.features || []
    total.value = res.total || 0
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function resetFilter() {
  filter.fclass = ''
  filter.q = ''
  reload()
}

function openCreate(wkt = '') {
  dlg.mode = 'create'
  dlg.id = null
  dlg.inputMode = 'manual'
  dlg.dims = hasZ(wkt) ? '3d' : '2d'
  dlg.zUniform = 0
  dlg.form = { name: '', fclass: '', wkt, properties: '' }
  dlg.visible = true
}

/** 新建弹层内手绘完成 → 自动填入 WKT */
function onDlgDrawn(geometry) {
  const wkt = geomToWkt(geometry)
  if (!wkt) {
    ElMessage.error('该图形无法转换为 WKT')
    return
  }
  dlg.form.wkt = wkt
  ElMessage.success('已根据手绘生成 WKT，可切回「手动输入」查看微调')
}

/** 单条预览：新窗口打开整页预览（另一页：底图 + 空域要素叠加） */
function openPreview(row) {
  window.open(location.origin + location.pathname + '#/preview/vector/' + row.id, '_blank')
}

/** 需求 32/33：以 CSV 格式导出单条矢量数据（.csv 下载，仅 分类/WKT 两列，不含 ID 与名称） */
function exportCsv(row) {
  if (!row || !row.wkt) {
    ElMessage.warning('该数据无 WKT 几何，无法导出')
    return
  }
  const esc = v => '"' + String(v ?? '').replace(/"/g, '""') + '"'
  const line = [row.fclass ?? '', row.wkt].map(esc).join(',')
  // 带 BOM 便于 Excel 识别 UTF-8 中文
  const blob = new Blob(['\uFEFF' + 'fclass,wkt\n' + line + '\n'], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `${row.name || 'feature_' + row.id}.csv`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(a.href)
}

/** 需求 34：解析单行 CSV（双引号字段，支持 "" 转义） */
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

/** 需求 34：导入「导出」的 CSV 文件回填分类与 WKT（名称仍需手动填写） */
function importCsv({ file }) {
  const reader = new FileReader()
  reader.onload = () => {
    let text = String(reader.result || '')
    if (text.charCodeAt(0) === 0xFEFF) text = text.slice(1)
    const lines = text.split(/\r?\n/).map(l => l.trim()).filter(Boolean)
    // 兼容带表头（fclass,wkt）与旧版四列（id,name,fclass,wkt）格式
    if (lines.length && /^(id|name|fclass)\s*,/i.test(lines[0])) lines.shift()
    if (!lines.length) {
      ElMessage.warning('CSV 中没有数据行')
      return
    }
    const cols = parseCsvLine(lines[0])
    let fclass = '', wkt = ''
    if (cols.length >= 4) { fclass = cols[2]; wkt = cols[3] }      // 旧版：id,name,fclass,wkt
    else if (cols.length === 2) { fclass = cols[0]; wkt = cols[1] } // 现行：fclass,wkt
    else {
      ElMessage.warning('CSV 列数不符（应为 分类,WKT 两列）')
      return
    }
    wkt = wkt.trim()
    if (!/^(POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION)\s/i.test(wkt)) {
      ElMessage.warning('CSV 中未识别到有效 WKT 几何')
      return
    }
    dlg.form.fclass = fclass.trim()
    dlg.form.wkt = wkt
    ElMessage.success('已从 CSV 导入分类与几何，请填写名称后保存')
  }
  reader.readAsText(file, 'utf-8')
}

// ---- 需求：手动输入路径一键把 2D POINT / MULTIPOINT 转为 3D ----
function wktCanAddZ(wkt) {
  if (!wkt) return false
  const m = String(wkt).trim().match(/^(POINT|MULTIPOINT)\s*(Z|ZM)?\s*/i)
  if (!m) return false           // 非点类型
  if (m[2]) return false         // 已经是 Z / ZM 变体
  // 进一步检查：如果 POINT/MULTIPOINT 的坐标已经有 3 列，也跳过
  const coords = wkt.match(/\([^)]+\)/g) || []
  for (const block of coords) {
    const nums = block.match(/-?\d+\.?\d*/g) || []
    if (nums.length % 3 === 0 && nums.length >= 3) return false // 疑似已带 Z
  }
  return true
}

/** POINT (116.3 39.9) → POINT (116.3 39.9 150.5)；MULTIPOINT 每个点都加 Z */
function addZToWkt() {
  const wkt = dlg.form.wkt.trim()
  if (!wktCanAddZ(wkt)) { ElMessage.warning('仅支持 2D POINT / MULTIPOINT 加 Z'); return }
  const z = Number(dlg.zUniform) || 0
  const num = n => (Number.isInteger(n) ? String(n) : String(Number(n.toFixed(9))))
  // 提取坐标数字序列
  const nums = (wkt.match(/-?\d+\.?\d*/g) || []).map(Number)
  if (!nums.length) { ElMessage.warning('WKT 中未识别到坐标'); return }
  // 判断是 POINT（2 个数）还是 MULTIPOINT（2*k 个数）
  if (/^POINT\s/i.test(wkt)) {
    if (nums.length < 2 || nums.length % 2 !== 0) { ElMessage.warning('POINT 坐标数量异常'); return }
    dlg.form.wkt = `POINT (${num(nums[0])} ${num(nums[1])} ${num(z)})`
  } else if (/^MULTIPOINT\s/i.test(wkt)) {
    if (nums.length < 2 || nums.length % 2 !== 0) { ElMessage.warning('MULTIPOINT 坐标数量异常'); return }
    const pts = []
    for (let i = 0; i < nums.length; i += 2) {
      pts.push(`(${num(nums[i])} ${num(nums[i + 1])} ${num(z)})`)
    }
    dlg.form.wkt = `MULTIPOINT (${pts.join(', ')})`
  }
  ElMessage.success(`已追加海拔 Z=${z}`)
}

function openEdit(row) {
  dlg.mode = 'edit'
  dlg.inputMode = 'manual'
  dlg.id = row.id
  dlg.dims = hasZ(row.wkt) ? '3d' : '2d'
  dlg.zUniform = 0
  let props = ''
  if (row.properties) {
    try { props = JSON.stringify(row.properties, null, 2) } catch { props = '' }
  }
  dlg.form = { name: row.name, fclass: row.fclass, wkt: row.wkt, properties: props }
  dlg.visible = true
}

async function save() {
  const f = dlg.form
  if (!f.name.trim()) {
    ElMessage.warning('名称不能为空')
    return
  }
  let wkt = f.wkt.trim()
  if (!wkt) {
    ElMessage.warning('WKT 几何不能为空')
    return
  }
  // 2D→3D 自动转换：dims=3d 且 WKT 还没 Z → 统一追加 zUniform
  if (dlg.dims === '3d' && !hasZ(wkt)) {
    const z = Number(dlg.zUniform) || 0
    const converted = wktAddUniformZ(wkt, z)
    if (converted && converted !== wkt) {
      wkt = converted
      ElMessage.info(`已自动追加统一海拔 Z=${z}`)
    } else {
      ElMessage.warning('WKT 解析失败，无法自动追加 Z')
    }
  }
  const body = { name: f.name.trim(), fclass: f.fclass.trim(), wkt }
  const ps = f.properties.trim()
  if (ps) {
    try { body.properties = JSON.parse(ps) } catch {
      ElMessage.error('属性 JSON 格式不合法')
      return
    }
  }
  dlg.saving = true
  try {
    if (dlg.mode === 'create') await featureApi.create(body)
    else await featureApi.update(dlg.id, body)
    ElMessage.success(dlg.mode === 'create' ? '创建成功' : '已更新')
    dlg.visible = false
    load()
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    dlg.saving = false
  }
}

async function doDelete(row) {
  try {
    await featureApi.remove(row.id)
    ElMessage.success('已删除')
    if (selected.value && selected.value.id === row.id) selected.value = null
    load()
  } catch (e) {
    ElMessage.error(e.message)
  }
}

onMounted(load)
</script>

<style scoped>
.toolbar { display: flex; gap: 8px; margin-bottom: 12px; align-items: center; flex-wrap: wrap; }
.inline-upload { display: inline-block; }
.pager { margin-top: 10px; display: flex; justify-content: flex-end; }
:deep(td.op-col .cell) { white-space: nowrap; }
.csv-import { display: flex; align-items: center; gap: 10px; width: 100%; margin-top: 6px; }
</style>
