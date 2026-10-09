<template>
  <el-card shadow="never">
    <el-alert
      type="info" :closable="false" show-icon style="margin-bottom: 14px"
      title="拓扑关系为 GEOS DE-9IM 语义（2D，XY 平面）；3D 部分为距离类计算与阈值判定（按顶点 Z 插补的真 3D，几何无 Z 时按 0 高程计）。"
    />
    <el-form label-width="120px" size="default">
      <el-form-item label="WKT 几何 A">
        <el-select
          v-model="selA" filterable clearable placeholder="从矢量数据选择…"
          style="width: 260px; margin-right: 10px"
          @change="w => (wktA = w || '')"
        >
          <el-option v-for="f in feats" :key="f.id" :value="f.wkt"
                     :label="`${f.name}（${f.fclass || '未分类'} #${f.id}）`" />
        </el-select>
        <el-input v-model="wktA" type="textarea" :rows="3" class="mono"
                  placeholder="POINT (116.3 39.9) / POINT Z (116.3 39.9 100)" />
      </el-form-item>
      <el-form-item label="WKT 几何 B">
        <el-select
          v-model="selB" filterable clearable placeholder="从矢量数据选择…"
          style="width: 260px; margin-right: 10px"
          @change="w => (wktB = w || '')"
        >
          <el-option v-for="f in feats" :key="f.id" :value="f.wkt"
                     :label="`${f.name}（${f.fclass || '未分类'} #${f.id}）`" />
        </el-select>
        <el-input v-model="wktB" type="textarea" :rows="3" class="mono"
                  placeholder="第二几何（点 / 线 / 面，2D 或 3D）" />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="loading" @click="run">执行判断</el-button>
        <el-button @click="fillSample('point2d')">示例：2D 点</el-button>
        <el-button @click="fillSample('point3d')">示例：3D 点</el-button>
        <el-button @click="fillSample('line2d')">示例：2D 线</el-button>
        <el-button @click="fillSample('line3d')">示例：3D 线</el-button>
        <el-button @click="fillSample('poly2d')">示例：2D 面</el-button>
        <el-button @click="fillSample('poly3d')">示例：3D 面</el-button>
        <el-button class="btn-3d" @click="showMap = true">预览</el-button>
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
  </el-card>
</template>

<script setup>
import { ref, onMounted } from 'vue'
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
const selA = ref('')
const selB = ref('')
const feats = ref([])
const loading = ref(false)
const res = ref(null)
const threshold = ref(5)

function fillSample(kind) {
  const [a, b] = SAMPLES[kind]
  wktA.value = a
  wktB.value = b
  selA.value = ''
  selB.value = ''
}

const r6 = v => Number(v.toFixed(6))
const fmt = v => (v === null || v === undefined ? '—' : r6(v))

function fmtNearest(n) {
  if (!n) return '—'
  const p1 = n.z1 !== undefined ? `(${r6(n.x1)}, ${r6(n.y1)}, ${r6(n.z1)})` : `(${r6(n.x1)}, ${r6(n.y1)})`
  const p2 = n.z2 !== undefined ? `(${r6(n.x2)}, ${r6(n.y2)}, ${r6(n.z2)})` : `(${r6(n.x2)}, ${r6(n.y2)})`
  return `A${p1} ↔ B${p2}，距离 ${r6(n.distance)}`
}

async function loadFeats() {
  try {
    const data = await featureApi.list({ limit: 200 })
    feats.value = data.features || []
  } catch (e) { /* 矢量数据不可用时下拉留空即可 */ }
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

onMounted(loadFeats)
</script>

<style scoped>
.rel-tags { display: flex; flex-wrap: wrap; gap: 8px; }

/* 需求 29：预览立体按钮（渐变面 + 底部厚投影，按下时下陷） */
.btn-3d {
  color: #fff;
  background: linear-gradient(180deg, #36a3f7 0%, #1f8ce0 100%);
  border: none;
  border-radius: 6px;
  box-shadow: 0 4px 0 #16588f, 0 6px 10px rgba(22, 88, 143, 0.35);
  transition: transform 0.08s ease, box-shadow 0.08s ease;
}
.btn-3d:hover,
.btn-3d:focus {
  color: #fff;
  background: linear-gradient(180deg, #4db0f9 0%, #2b96ea 100%);
}
.btn-3d:active {
  transform: translateY(3px);
  box-shadow: 0 1px 0 #16588f, 0 2px 4px rgba(22, 88, 143, 0.35);
}
</style>
