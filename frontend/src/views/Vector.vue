<template>
  <el-card shadow="never">
    <div class="toolbar">
      <el-input v-model="filter.fclass" placeholder="分类筛选（如 fence / station）" clearable style="width: 200px" @keyup.enter="reload" />
      <el-input v-model="filter.q" placeholder="名称子串" clearable style="width: 160px" @keyup.enter="reload" />
      <el-button type="primary" :loading="loading" @click="reload">查询</el-button>
      <el-button @click="resetFilter">重置</el-button>
      <el-button type="success" @click="openCreate()">新建矢量数据</el-button>
      <el-upload :show-file-list="false" accept=".geojson,.json,.wkt,.txt" :http-request="importFile" class="inline-upload">
        <el-button type="warning" plain>导入数据</el-button>
      </el-upload>
      <span class="hint">支持 GeoJSON / WKT（每行一条）；新建时可选择「地图手绘」绘制几何，预览请点击行末「预览」按钮</span>
    </div>

    <el-row :gutter="12">
      <el-col :span="24">
        <el-table :data="rows" v-loading="loading" size="small" stripe highlight-current-row max-height="640"
          @current-change="row => (selected = row)">
          <el-table-column prop="id" label="ID" width="56" />
          <el-table-column prop="name" label="名称" width="150" show-overflow-tooltip />
          <el-table-column prop="fclass" label="分类" width="80" show-overflow-tooltip />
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
          <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :page-sizes="[50, 100, 200, 500]" :total="total"
            layout="total, sizes, prev, pager, next" background
              @current-change="load" @size-change="reload" />
        </div>
      </el-col>
    </el-row>

    <!-- 新建 / 编辑对话框 -->
    <el-dialog v-model="dlg.visible" :title="dlg.mode === 'create' ? '新建矢量数据' : '修改矢量数据'" width="640px" destroy-on-close>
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
        <el-form-item v-if="dlg.inputMode !== 'draw'" label="WKT 几何">
          <el-input v-model="dlg.form.wkt" type="textarea" :rows="5" class="mono" placeholder="POINT (116.3 39.9) / LINESTRING (…) / POLYGON ((…))，支持 Z 坐标" />
          <div class="csv-import">
            <el-upload :show-file-list="false" accept=".csv" :http-request="importCsv">
              <el-button size="small">导入 CSV</el-button>
            </el-upload>
            <span class="hint">支持列表「导出」的 .csv（fclass,wkt 两列），导入后自动回填分类与 WKT</span>
          </div>
        </el-form-item>
        <el-form-item v-if="dlg.inputMode === 'draw'" label="手绘几何">
          <MapSketch :features="dlgSketchFeats" :keep-drawn="true" :height="300" tab-name="vector-dlg"
                     @created="onDlgDrawn" />
          <div class="hint">{{ dlg.mode === 'edit' ? '蓝为原要素，重画后将替换其 WKT；' : '' }}在地图上用左上角工具绘制点 / 线 / 面，完成后自动填入 WKT；可随时切回「手动输入」查看与微调</div>
        </el-form-item>
        <el-form-item label="属性 JSON">
          <el-input v-model="dlg.form.properties" type="textarea" :rows="3" class="mono" placeholder='可选，如 {"level": 1, "owner": "gis"}' />
        </el-form-item>
        <el-form-item v-if="dlg.form.wkt" label="地图预览">
          <MapPreview :wkt-a="dlg.form.wkt" :height="220" :legend="false" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg.visible = false">取消</el-button>
        <el-button type="primary" :loading="dlg.saving" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <!-- 导入确认对话框 -->
    <el-dialog v-model="imp.visible" title="导入矢量数据" width="520px" destroy-on-close>
      <el-alert :title="`已解析 ${imp.items.length} 条要素（${impStat}），确认后将逐条写入空间要素库`" type="info" :closable="false" />
      <el-form label-width="90px" style="margin-top: 14px">
        <el-form-item label="默认分类">
          <el-input v-model="imp.fclass" maxlength="30" placeholder="导入要素统一挂的分类（可空）" />
        </el-form-item>
      </el-form>
      <div class="hint">名称取要素属性 name（缺失时自动编号）；其余属性原样保存</div>
      <template #footer>
        <el-button @click="imp.visible = false">取消</el-button>
        <el-button type="primary" :loading="imp.saving" @click="confirmImport">确认导入</el-button>
      </template>
    </el-dialog>
    </el-card>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { featureApi } from '../api'
import MapSketch from './components/MapSketch.vue'
import MapPreview from './components/MapPreview.vue'
import { parseWKT, geomToWkt, toGeojson } from '../wkt'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(100)
const selected = ref(null)
const filter = reactive({ fclass: '', q: '' })

const dlg = reactive({
  visible: false,
  mode: 'create',
  id: null,
  saving: false,
  form: { name: '', fclass: '', wkt: '', properties: '' }
})

const imp = reactive({ visible: false, items: [], fclass: '', saving: false })

/** 手绘参考图层：当前 WKT 转 GeoJSON 传入 MapSketch（蓝），修改模式可在原要素附近重画替换 */
const dlgSketchFeats = computed(() => {
  const parsed = parseWKT(dlg.form.wkt)
  if (!parsed) return []
  const geom = toGeojson(parsed)
  return geom ? [{ type: 'Feature', properties: {}, geometry: geom }] : []
})

const typeOf = wkt => (String(wkt || '').match(/^(POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION)/i) || [, '-'])[1] || '-'
const typeTag = wkt => {
  const t = typeOf(wkt)
  return t.startsWith('POLYGON') || t.startsWith('MULTIPOLYGON') ? 'warning'
       : t.startsWith('LINE') ? 'primary' : 'info'
}

/** 导入统计文案（按几何大类） */
const impStat = computed(() => {
  const c = { pt: 0, ln: 0, pg: 0, other: 0 }
  imp.items.forEach(it => {
    const t = (parseWKT(it.wkt) || {}).type || ''
    if (t === 'POINT' || t === 'MULTIPOINT') c.pt++
    else if (t === 'LINESTRING' || t === 'MULTILINESTRING') c.ln++
    else if (t === 'POLYGON' || t === 'MULTIPOLYGON') c.pg++
    else c.other++
  })
  return `点 ${c.pt} / 线 ${c.ln} / 面 ${c.pg}` + (c.other ? ` / 其他 ${c.other}` : '')
})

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

function openEdit(row) {
  dlg.mode = 'edit'
  dlg.inputMode = 'manual'
  dlg.id = row.id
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
  if (!f.wkt.trim()) {
    ElMessage.warning('WKT 几何不能为空')
    return
  }
  const body = { name: f.name.trim(), fclass: f.fclass.trim(), wkt: f.wkt.trim() }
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

/** 导入文件解析：JSON 按 GeoJSON 处理，纯文本按 WKT 每行一条 */
function importFile({ file }) {
  const reader = new FileReader()
  reader.onload = () => {
    try {
      const text = String(reader.result || '').trim()
      if (!text) {
        ElMessage.warning('文件为空')
        return
      }
      const items = []
      if (text.startsWith('{') || text.startsWith('[')) {
        const obj = JSON.parse(text)
        const feats = obj.type === 'FeatureCollection' ? (obj.features || [])
          : obj.type === 'Feature' ? [obj]
          : (obj.type && obj.coordinates) ? [{ geometry: obj }]
          : (obj.geometry && obj.geometry.coordinates) ? [obj]
          : []
        feats.forEach(f => {
          const geom = f.geometry || f
          const wkt = geomToWkt(geom)
          if (!wkt) return
          const p = (f.properties && typeof f.properties === 'object') ? { ...f.properties } : {}
          const name = String(p.name != null ? p.name : p.Name != null ? p.Name : `导入${items.length + 1}`)
          delete p.name
          delete p.Name
          items.push({ name, fclass: String(p.fclass != null ? p.fclass : ''), properties: p, wkt })
        })
      } else {
        // WKT 文本：每行一条，忽略空行与 // 或 # 注释
        String(reader.result).split(/\r?\n/).forEach(line => {
          const s = line.trim()
          if (!s || s.startsWith('//') || s.startsWith('#')) return
          const wkt = s.replace(/;\s*$/, '')
          if (!parseWKT(wkt)) return
          items.push({ name: `导入${items.length + 1}`, fclass: '', properties: {}, wkt })
        })
      }
      if (!items.length) {
        ElMessage.warning('未解析到可导入的要素')
        return
      }
      imp.items = items
      imp.fclass = ''
      imp.visible = true
    } catch (e) {
      ElMessage.error('导入文件解析失败：' + e.message)
    }
  }
  reader.readAsText(file)
}

async function confirmImport() {
  imp.saving = true
  try {
    let done = 0
    let fail = 0
    for (const it of imp.items) {
      const body = { name: it.name, fclass: (imp.fclass.trim() || it.fclass).trim(), wkt: it.wkt }
      if (it.properties && Object.keys(it.properties).length) body.properties = it.properties
      try {
        await featureApi.create(body)
        done++
      } catch {
        fail++
      }
    }
    imp.visible = false
    if (fail) ElMessage.warning(`导入完成：成功 ${done} 条，失败 ${fail} 条`)
    else ElMessage.success(`导入完成：成功 ${done} 条`)
    reload()
  } finally {
    imp.saving = false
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
