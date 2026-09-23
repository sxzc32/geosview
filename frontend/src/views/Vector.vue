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
      <span class="hint">支持 GeoJSON / WKT（每行一条）；也可在右侧地图手绘点 / 线 / 面</span>
    </div>

    <el-row :gutter="12">
      <el-col :span="10">
        <el-table :data="rows" v-loading="loading" size="small" stripe highlight-current-row max-height="640"
          @current-change="row => (selected = row)">
          <el-table-column prop="id" label="ID" width="56" />
          <el-table-column prop="name" label="名称" min-width="110" show-overflow-tooltip />
          <el-table-column prop="fclass" label="分类" width="80" show-overflow-tooltip />
          <el-table-column label="类型" width="74">
            <template #default="{ row }">
              <el-tag size="small" :type="typeTag(row.wkt)">{{ typeOf(row.wkt) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="110" fixed="right">
            <template #default="{ row }">
              <el-button link type="success" size="small" @click="openPreview(row)">预览</el-button>
                <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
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
      <el-col :span="14">
        <MapSketch :features="geoFeatures" :selected-id="selected ? selected.id : null"
          :height="500" tab-name="vector"
          @created="onDrawn"
          @select="id => (selected = rows.find(r => r.id === id) || null)" />
      </el-col>
    </el-row>

    <!-- 新建 / 编辑对话框 -->
    <el-dialog v-model="dlg.visible" :title="dlg.mode === 'create' ? '新建矢量数据' : '编辑矢量数据'" width="640px" destroy-on-close>
      <el-form label-width="90px">
        <el-form-item label="名称">
          <el-input v-model="dlg.form.name" maxlength="120" placeholder="如：园区东门围栏" />
        </el-form-item>
        <el-form-item label="分类">
          <el-input v-model="dlg.form.fclass" maxlength="30" placeholder="如：fence / station / camera" />
        </el-form-item>
        <el-form-item label="WKT 几何">
          <el-input v-model="dlg.form.wkt" type="textarea" :rows="5" class="mono" placeholder="POINT (116.3 39.9) / LINESTRING (…) / POLYGON ((…))，支持 Z 坐标" />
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
    <!-- 单条数据预览（地图+空域） -->
      <PreviewMap v-model:visible="pv.visible" :title="pv.title" :features="pv.features" :info="pv.info" :page-hash="pv.pageHash" />
    </el-card>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { featureApi } from '../api'
import MapSketch from './components/MapSketch.vue'
import MapPreview from './components/MapPreview.vue'
import PreviewMap from './components/PreviewMap.vue'
import { parseWKT, toGeojson, geomToWkt } from '../wkt'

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

const typeOf = wkt => (String(wkt || '').match(/^(POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION)/i) || [, '-'])[1] || '-'
const typeTag = wkt => {
  const t = typeOf(wkt)
  return t.startsWith('POLYGON') || t.startsWith('MULTIPOLYGON') ? 'warning'
       : t.startsWith('LINE') ? 'primary' : 'info'
}

/** 列表 → 地图渲染用 GeoJSON Feature 数组 */
const geoFeatures = computed(() => rows.value
  .map(r => {
    const g = toGeojson(parseWKT(r.wkt))
    return g ? { type: 'Feature', properties: { id: r.id, name: r.name }, geometry: g } : null
  })
  .filter(Boolean))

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

/** 手绘完成 → 预填 WKT 打开新建对话框 */
function onDrawn(geometry) {
  const wkt = geomToWkt(geometry)
  if (!wkt) {
    ElMessage.error('该图形无法转换为 WKT')
    return
  }
  openCreate(wkt)
}

function openCreate(wkt = '') {
  dlg.mode = 'create'
  dlg.id = null
  dlg.form = { name: '', fclass: '', wkt, properties: '' }
  dlg.visible = true
}

const pv = reactive({ visible: false, title: '', features: [], info: [], pageHash: '' })

/** 单条预览：弹层底图上高亮该空域要素 */
function openPreview(row) {
  const g = toGeojson(parseWKT(row.wkt))
  if (!g) {
    ElMessage.warning('该记录 WKT 无法解析，无法预览')
    return
  }
  let props = '-'
  if (row.properties && Object.keys(row.properties).length) {
    try { props = JSON.stringify(row.properties) } catch { props = '-' }
  }
  pv.title = `预览 - ${row.name || '#' + row.id}`
  pv.pageHash = `preview/vector/${row.id}`
  pv.features = [{ type: 'Feature', properties: { name: row.name || String(row.id) }, geometry: g }]
  pv.info = [
    { label: 'ID', value: row.id },
    { label: '名称', value: row.name || '-' },
    { label: '分类', value: row.fclass || '-' },
    { label: '类型', value: typeOf(row.wkt) },
    { label: '属性', value: props },
    { label: 'WKT', value: row.wkt.length > 96 ? row.wkt.slice(0, 96) + '…' : row.wkt }
  ]
  pv.visible = true
}

function openEdit(row) {
  dlg.mode = 'edit'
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
</style>
