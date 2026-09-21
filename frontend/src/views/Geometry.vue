<template>
  <el-card shadow="never">
    <el-form label-width="120px" size="default">
      <el-form-item label="操作">
        <el-select v-model="op" filterable style="width: 320px" @change="resetParams">
          <el-option-group v-for="g in groups" :key="g.label" :label="g.label">
            <el-option v-for="o in g.options" :key="o" :value="o" :label="o" />
          </el-option-group>
        </el-select>
        <span class="hint" style="margin-left: 12px">{{ opDesc[op] || '' }}</span>
      </el-form-item>
      <el-form-item label="WKT 几何 A">
        <el-input v-model="wkt1" type="textarea" :rows="4" class="mono" placeholder="POINT (116.3 39.9)" />
      </el-form-item>
      <el-form-item v-if="needTwo" label="WKT 几何 B">
        <el-input v-model="wkt2" type="textarea" :rows="4" class="mono" placeholder="第二几何（二元操作 / 关系判断必填）" />
      </el-form-item>
      <el-form-item v-for="p in params" :key="p.key" :label="p.label">
        <el-switch v-if="p.type === 'switch'" v-model="dyn[p.key]" />
        <el-select v-else-if="p.type === 'select'" v-model="dyn[p.key]" style="width: 200px">
          <el-option v-for="o in p.options" :key="o" :value="o" :label="o" />
        </el-select>
        <el-input-number v-else v-model="dyn[p.key]" :controls="false" style="width: 200px" />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="loading" @click="run">执行</el-button>
        <el-button @click="fillSample('polygon')">示例：面</el-button>
        <el-button @click="fillSample('line')">示例：线</el-button>
        <el-button @click="fillSample('point')">示例：点</el-button>
      </el-form-item>
    </el-form>

    <template v-if="resultText !== null">
      <el-divider content-position="left">计算结果</el-divider>
      <el-input :model-value="resultText" type="textarea" :rows="6" readonly class="mono" />
      <div style="margin-top: 8px">
        <el-button size="small" @click="copy(resultText)">复制结果</el-button>
      </div>
      <el-collapse class="raw">
        <el-collapse-item title="原始响应 JSON">
          <pre class="mono pre">{{ rawJson }}</pre>
        </el-collapse-item>
      </el-collapse>
    </template>
  </el-card>
</template>

<script setup>
import { ref, reactive, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { geosApi } from '../api'

const groups = [
  {
    label: '类型与量值',
    options: ['type', 'num_points', 'area', 'length', 'perimeter', 'distance']
  },
  {
    label: '构造变换',
    options: ['buffer', 'convex_hull', 'concave_hull', 'envelope', 'centroid', 'simplify', 'make_valid']
  },
  {
    label: '有效性',
    options: ['is_valid', 'is_simple', 'is_empty', 'is_closed']
  },
  {
    label: '叠置分析',
    options: ['intersection', 'union', 'difference', 'sym_difference']
  },
  {
    label: '关系判断',
    options: ['intersects', 'contains', 'within', 'equals', 'touches', 'crosses', 'overlaps', 'disjoint', 'covers', 'covered_by']
  }
]

const opDesc = {
  type: '几何类型名称', num_points: '顶点数', area: '面积（坐标系单位平方）',
  length: '线长度', perimeter: '周长', distance: '两几何最小距离',
  buffer: '缓冲区分析', convex_hull: '凸包', concave_hull: '凹包',
  envelope: '外包矩形', centroid: '质心', simplify: '几何简化', make_valid: '修复无效几何',
  is_valid: '是否有效', is_simple: '是否简单', is_empty: '是否为空', is_closed: '线是否闭合',
  intersection: '交集', union: '并集', difference: '差集 A-B', sym_difference: '对称差',
  intersects: '相交？', contains: '包含？（A 含 B）', within: '被包含？（A 在 B 内）',
  equals: '相等？', touches: '邻接？', crosses: '穿越？', overlaps: '叠置？',
  disjoint: '相离？', covers: '覆盖？', covered_by: '被覆盖？'
}

// 需要第二个几何的操作
const TWO_GEOS = new Set([
  'intersection', 'union', 'difference', 'sym_difference', 'distance',
  'intersects', 'contains', 'within', 'equals', 'touches', 'crosses',
  'overlaps', 'disjoint', 'covers', 'covered_by'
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
  ]
}

const SAMPLES = {
  polygon: 'POLYGON ((116.30 39.90, 116.50 39.90, 116.50 40.10, 116.30 40.10, 116.30 39.90))',
  line: 'LINESTRING (116.30 39.90, 116.45 40.00, 116.60 39.95)',
  point: 'POINT (116.40 40.00)'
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

function resetParams() {
  Object.keys(dyn).forEach(k => delete dyn[k])
  for (const p of OP_PARAMS[op.value] || []) dyn[p.key] = p.def
  resultText.value = null
}
resetParams()

function fillSample(kind) {
  wkt1.value = SAMPLES[kind]
}

async function run() {
  const wkt = wkt1.value.trim()
  if (!wkt) {
    ElMessage.warning('请输入 WKT 几何 A')
    return
  }
  const payload = { op: op.value, wkt }
  if (needTwo.value) {
    if (!wkt2.value.trim()) {
      ElMessage.warning(`操作 ${op.value} 需要第二个 WKT 几何`)
      return
    }
    payload.wkt2 = wkt2.value.trim()
  }
  for (const p of params.value) payload[p.key] = dyn[p.key]

  loading.value = true
  try {
    const res = await geosApi.geometry(payload)
    if (res.result !== undefined) resultText.value = res.result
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
</style>
