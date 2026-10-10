<template>
  <el-card shadow="never">
    <el-alert
      type="info" :closable="false" show-icon style="margin-bottom: 14px"
      title="格式转换辅助：输入自动识别为 WKT / WKB（Hex）/ GeoJSON，一键输出三种格式。WKB 编解码由上游 GEOS 完成，GeoJSON 转换在浏览器本地完成；多要素 GeoJSON 会合并为 GEOMETRYCOLLECTION。"
    />
    <el-form label-width="120px" size="default">
      <!-- 需求 71：矢量数据下拉改列表（空间判断同款）：行首单选圈或点行选定回填输入框，行内「预览」弹窗 -->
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
        <el-input v-model="input" type="textarea" :rows="6" class="mono"
                  placeholder="粘贴 WKT（POLYGON(…)）、WKB 十六进制（0103…）或 GeoJSON（{&quot;type&quot;:…}）" />
        <div style="margin-top: 6px">
          <el-tag size="small" :type="fmtTagType" effect="plain">{{ fmtLabel }}</el-tag>
        </div>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="busy" @click="convert">转换</el-button>
        <el-button @click="input = SAMPLES.wkt">示例：WKT</el-button>
        <el-button @click="input = SAMPLES.geojson">示例：GeoJSON</el-button>
        <el-button @click="input = SAMPLES.wkb">示例：WKB Hex</el-button>
        <el-button @click="clearAll">清空</el-button>
        <!-- 需求 43：预览按钮带开关功能，点击展开/收起地图预览 -->
        <el-button class="btn-3d" @click="showMap = !showMap">{{ showMap ? '收起预览' : '预览' }}</el-button>
      </el-form-item>
    </el-form>

    <template v-if="wktOut || wkbOut || geojsonOut">
      <el-divider content-position="left">转换结果</el-divider>
      <el-row :gutter="12">
        <el-col :span="8">
          <div class="out-title">WKT 文本</div>
          <el-input :model-value="wktOut" type="textarea" :rows="7" readonly class="mono" />
          <el-button size="small" style="margin-top: 6px" :disabled="!wktOut" @click="copy(wktOut)">复制</el-button>
        </el-col>
        <el-col :span="8">
          <div class="out-title">WKB（Hex 大写）</div>
          <el-input :model-value="wkbOut" type="textarea" :rows="7" readonly class="mono" />
          <el-button size="small" style="margin-top: 6px" :disabled="!wkbOut" @click="copy(wkbOut)">复制</el-button>
        </el-col>
        <el-col :span="8">
          <div class="out-title">GeoJSON</div>
          <el-input :model-value="geojsonOut" type="textarea" :rows="7" readonly class="mono" />
          <el-button size="small" style="margin-top: 6px" :disabled="!geojsonOut" @click="copy(geojsonOut)">复制</el-button>
        </el-col>
      </el-row>
    </template>

    <!-- 点击「预览」后才显示地图与几何体叠加（需求 6） -->
    <template v-if="showMap">
      <el-divider content-position="left">地图预览（按转换后的 WKT）</el-divider>
      <MapPreview :wkt-a="previewWkt" :height="280" tab-name="convert" legend-a="输入几何" />
    </template>

    <!-- 需求 71：矢量数据行内「预览」弹窗（带底图，默认 9 级，仅显示当前对象几何） -->
    <el-dialog v-model="pvDlg.visible" :title="pvDlg.title" width="720px" destroy-on-close>
      <MapPreview :wkt-a="pvDlg.wkt" :height="360" :tab-name="'convert'" legend-a="矢量几何" />
    </el-dialog>
  </el-card>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { geosApi, featureApi } from '../api'
import { parseWKT, toGeojson, geomToWkt } from '../wkt'
import MapPreview from './components/MapPreview.vue'

/* ---- 矢量数据列表（需求 71，空间判断同款）：5 条分页，行首单选圈或点行选定回填输入框 ---- */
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
  input.value = row.wkt
  ElMessage.success(`已选定「${row.name || '#' + row.id}」并填入输入几何`)
})

/** 需求 71：矢量数据行内「预览」，弹窗 MapPreview 带底图默认 9 级 */
const pvDlg = reactive({ visible: false, title: '', wkt: '' })
function previewFeat(row) {
  if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
  pvDlg.title = '预览 - ' + (row.name || '#' + row.id)
  pvDlg.wkt = row.wkt
  pvDlg.visible = true
}

const showMap = ref(false)

const SAMPLES = {
  wkt: 'POLYGON ((116.28 39.88, 116.34 39.88, 116.34 39.91, 116.31 39.91, 116.31 39.94, 116.28 39.94, 116.28 39.88))',
  geojson: JSON.stringify({
    type: 'FeatureCollection',
    features: [{
      type: 'Feature',
      properties: { name: '示例' },
      geometry: {
        type: 'Polygon',
        coordinates: [[[116.28, 39.88], [116.34, 39.88], [116.34, 39.91],
          [116.31, 39.91], [116.31, 39.94], [116.28, 39.94], [116.28, 39.88]]]
      }
    }]
  }),
  wkb: '0103000000010000000700000052B81E85EB115D40713D0AD7A3F04340F6285C8FC2155D40713D0AD7A3F04340F6285C8FC2155D4014AE47E17AF44340A4703D0AD7135D4014AE47E17AF44340A4703D0AD7135D40B81E85EB51F8434052B81E85EB115D40B81E85EB51F8434052B81E85EB115D40713D0AD7A3F04340'
}

const input = ref('')
const busy = ref(false)
const wktOut = ref('')
const wkbOut = ref('')
const geojsonOut = ref('')
const previewWkt = ref('')

/* ---------- 格式识别 ---------- */
const fmt = computed(() => {
  const s = input.value.trim()
  if (!s) return ''
  if (s.startsWith('{')) {
    try {
      const o = JSON.parse(s)
      if (o && typeof o.type === 'string' &&
          /^(FeatureCollection|Feature|Point|LineString|Polygon|MultiPoint|MultiLineString|MultiPolygon|GeometryCollection)$/i.test(o.type)) {
        return 'geojson'
      }
    } catch { /* 落入 unknown */ }
    return 'unknown'
  }
  if (/^[0-9A-Fa-f\s]+$/.test(s) && s.replace(/\s/g, '').length >= 20) return 'wkb'
  if (/^[A-Za-z]/.test(s)) return 'wkt'
  return 'unknown'
})
const fmtLabel = computed(() => ({
  '': '待输入', wkt: '识别为：WKT', wkb: '识别为：WKB Hex',
  geojson: '识别为：GeoJSON', unknown: '无法识别'
}[fmt.value]))
const fmtTagType = computed(() => ({ '': 'info', wkt: 'success', wkb: 'success', geojson: 'success', unknown: 'danger' }[fmt.value]))

/* ---------- GeoJSON → WKT ---------- */
function geojsonToWkt(obj) {
  if (obj.type === 'FeatureCollection') {
    const wkts = (obj.features || [])
      .map(f => geomToWkt(f.type === 'Feature' ? f.geometry : f))
      .filter(Boolean)
    if (!wkts.length) throw new Error('FeatureCollection 中没有可转换的几何')
    return wkts.length === 1 ? wkts[0] : `GEOMETRYCOLLECTION (${wkts.join(', ')})`
  }
  if (obj.type === 'Feature') {
    const w = geomToWkt(obj.geometry)
    if (!w) throw new Error('Feature.geometry 无法转换')
    return w
  }
  const w = geomToWkt(obj)
  if (!w) throw new Error('无法识别的 GeoJSON 几何类型')
  return w
}

async function convert() {
  const f = fmt.value
  if (!f) return ElMessage.warning('请先输入待转换的几何')
  if (f === 'unknown') return ElMessage.error('无法识别输入格式（支持 WKT / WKB Hex / GeoJSON）')
  busy.value = true
  try {
    // 1) 归一化为 WKT
    let wkt
    if (f === 'wkt') {
      wkt = input.value.trim()
    } else if (f === 'wkb') {
      const res = await geosApi.geometry({ op: 'from_wkb', wkb_hex: input.value.replace(/\s+/g, '') })
      wkt = res.result
    } else {
      wkt = geojsonToWkt(JSON.parse(input.value))
    }
    // 2) WKT → WKB（上游）
    const res2 = await geosApi.geometry({ op: 'to_wkb', wkt })
    // 3) WKT → GeoJSON（本地）
    const parsed = parseWKT(wkt)
    if (!parsed) throw new Error('归一化 WKT 解析失败')

    wktOut.value = wkt
    wkbOut.value = res2.result
    geojsonOut.value = JSON.stringify(toGeojson(parsed), null, 2)
    previewWkt.value = wkt
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = false
  }
}

function clearAll() {
  input.value = ''
  wktOut.value = ''
  wkbOut.value = ''
  geojsonOut.value = ''
  previewWkt.value = ''
  FEAT.sel = ''
}

async function copy(text) {
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制')
  } catch {
    ElMessage.warning('复制失败，请手动选择复制')
  }
}

onMounted(() => FEAT.load())
</script>

<style scoped>
.out-title { font-size: 13px; color: #606266; margin-bottom: 4px; }
</style>
