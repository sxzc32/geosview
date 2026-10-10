<template>
  <el-card shadow="never">
    <div class="toolbar">
      <el-input v-model="filter.fclass" placeholder="分类筛选（如 fence / station）" clearable style="width: 220px" @keyup.enter="load" />
      <el-input v-model="filter.q" placeholder="名称子串" clearable style="width: 180px" @keyup.enter="load" />
      <el-button type="primary" :loading="loading" @click="load">查询</el-button>
      <el-button @click="resetFilter">重置</el-button>
      <el-button type="success" @click="openCreate">新建空间对象</el-button>
      <el-button type="warning" plain @click="queryOpen = !queryOpen">
        {{ queryOpen ? '收起空间关系查询' : '空间关系查询' }}
      </el-button>
    </div>

    <el-collapse-transition>
      <div v-show="queryOpen" class="query-panel">
        <el-form inline label-width="90px" size="default">
          <el-form-item label="查询几何">
            <el-input v-model="queryForm.wkt" type="textarea" :rows="2" class="mono" style="width: 420px" placeholder="POLYGON ((116.3 39.9, …)) 或 POINT (…)" />
          </el-form-item>
          <el-form-item label="空间关系">
            <el-select v-model="queryForm.relation" style="width: 130px">
              <el-option v-for="r in RELATIONS" :key="r" :value="r" :label="r" />
            </el-select>
          </el-form-item>
          <el-form-item label="限定分类">
            <el-input v-model="queryForm.fclass" clearable style="width: 160px" placeholder="可选" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="queryLoading" @click="runQuery">执行查询</el-button>
            <el-button @click="queryOpen = false">取消</el-button>
          </el-form-item>
        </el-form>
        <div class="hint" style="margin: -8px 0 8px 90px">
          常用：contains=包含（查询面圈选设备）、intersects=相交（围栏告警碰撞）、within=在内、disjoint=相离
        </div>
      </div>
    </el-collapse-transition>

    <el-row :gutter="12">
      <el-col :span="24">
        <el-table :data="rows" size="small" stripe highlight-current-row @current-change="row => (selected = row)">
          <el-table-column prop="id" label="ID" width="64" />
          <el-table-column prop="name" label="名称" min-width="120" show-overflow-tooltip />
          <el-table-column prop="fclass" label="分类" width="90" />
          <el-table-column label="类型" width="86">
            <template #default="{ row }">
              <el-tag size="small" :type="typeTag(row.wkt)">{{ typeOf(row.wkt) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="wkt" label="WKT" min-width="180" show-overflow-tooltip />
          <el-table-column label="操作" width="176" fixed="right">
            <template #default="{ row }">
              <el-button link type="success" size="small" @click="onRowPreview(row)">预览</el-button>
              <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
              <el-popconfirm title="确认删除该空间对象？" @confirm="doDelete(row)">
                <template #reference>
                  <el-button link type="danger" size="small">删除</el-button>
                </template>
              </el-popconfirm>
            </template>
          </el-table-column>
        </el-table>
        <div class="pager">
          <el-pagination
            v-model:current-page="page"
            v-model:page-size="pageSize"
            :page-sizes="[50, 100, 200, 500]"
            :total="total"
            layout="total, sizes, prev, pager, next"
            background
            @current-change="onPage"
            @size-change="reload"
          />
        </div>
      </el-col>
    </el-row>

    <!-- 需求 48：行内「预览」改为弹窗（原表格下方预览区在长列表时不易察觉，形同无反应） -->
    <el-dialog v-model="pvDlg.visible" :title="pvDlg.title" width="720px" destroy-on-close>
      <MapPreview :wkt-a="pvDlg.wkt" :height="380" :legend="false" />
    </el-dialog>

    <!-- 新建 / 编辑对话框 -->
    <el-dialog v-model="dlg.visible" :title="dlg.mode === 'create' ? '新建空间对象' : '编辑空间对象'" width="640px" destroy-on-close>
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
  </el-card>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { featureApi } from '../api'
import MapPreview from './components/MapPreview.vue'

const RELATIONS = ['intersects', 'contains', 'within', 'touches', 'crosses', 'overlaps', 'disjoint', 'equals', 'covers', 'covered_by']

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(50)
// 空间关系查询结果（全量）：翻页时本地切片，避免重新拉常规列表覆盖查询结果
const queryFeatures = ref(null)
const selected = ref(null)

/** 需求 48：行内「预览」→ 弹窗预览当前对象几何（带底图） */
const pvDlg = reactive({ visible: false, title: '', wkt: '' })
function onRowPreview(row) {
  if (!row || !row.wkt) {
    ElMessage.warning('该对象无 WKT 几何，无法预览')
    return
  }
  pvDlg.title = '预览 - ' + (row.name || '#' + row.id)
  pvDlg.wkt = row.wkt
  pvDlg.visible = true
}
const filter = reactive({ fclass: '', q: '' })

const queryOpen = ref(false)
const queryLoading = ref(false)
const queryForm = reactive({ wkt: '', relation: 'intersects', fclass: '' })
const queryResult = ref(null)

const dlg = reactive({
  visible: false,
  mode: 'create',
  id: null,
  saving: false,
  form: { name: '', fclass: '', wkt: '', properties: '' }
})

const typeOf = wkt => (String(wkt || '').match(/^(POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION)/i) || [, '-'])[1] || '-'
const typeTag = wkt => {
  const t = typeOf(wkt)
  return t.startsWith('POLYGON') || t.startsWith('MULTIPOLYGON') ? 'warning'
       : t.startsWith('LINE') ? 'primary' : 'info'
}

function onPage() {
  // 空间关系查询模式下翻页：对查询结果本地切片
  if (queryFeatures.value) {
    const start = (page.value - 1) * pageSize.value
    rows.value = queryFeatures.value.slice(start, start + pageSize.value)
  } else {
    load()
  }
}

function reload() {
  page.value = 1
  onPage()
}

async function load() {
  loading.value = true
  queryFeatures.value = null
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

function resetFilter() {
  filter.fclass = ''
  filter.q = ''
  page.value = 1
  load()
}

async function runQuery() {
  const wkt = queryForm.wkt.trim()
  if (!wkt) {
    ElMessage.warning('请输入查询几何 WKT')
    return
  }
  queryLoading.value = true
  try {
    const body = { wkt, relation: queryForm.relation }
    if (queryForm.fclass.trim()) body.fclass = queryForm.fclass.trim()
    const res = await featureApi.query(body)
    queryResult.value = res
    queryFeatures.value = res.features || []
    total.value = res.total || 0
    page.value = 1
    rows.value = queryFeatures.value.slice(0, pageSize.value)
    ElMessage.success(`空间关系查询命中 ${res.total || 0} 条（结果已填入列表）`)
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    queryLoading.value = false
  }
}

function openCreate() {
  dlg.mode = 'create'
  dlg.id = null
  dlg.form = { name: '', fclass: '', wkt: '', properties: '' }
  dlg.visible = true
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

onMounted(load)
</script>

<style scoped>
.toolbar { display: flex; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }
.query-panel {
  background: #fdf6ec; border: 1px solid #faecd8; border-radius: 6px;
  padding: 12px 12px 4px; margin-bottom: 12px;
}
.pager { margin-top: 10px; display: flex; justify-content: flex-end; }
.mono :deep(textarea) { font-family: Consolas, Monaco, monospace; }
.hint { color: #909399; font-size: 12px; }
</style>
