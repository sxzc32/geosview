<template>
  <el-card shadow="never">
    <el-alert
      type="info" :closable="false" show-icon style="margin-bottom: 14px"
      title="由上游 GEOS 仿射算子计算：支持点/线/面/集合递归变换，输入带 Z 时输出保持 3D 维度。旋转正角度为逆时针；缩放可指定中心（按等效矩阵换算）。"
    />
    <el-form label-width="120px" size="default">
      <el-form-item label="输入几何">
        <el-select v-model="selFeat" filterable clearable placeholder="从矢量数据选择…"
                   style="width: 260px; margin-right: 10px" @change="w => (wktIn = w || '')">
          <el-option v-for="f in feats" :key="f.id" :value="f.wkt"
                     :label="`${f.name}（${f.fclass || '未分类'} #${f.id}）`" />
        </el-select>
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
          <span class="hint" style="margin-left: 10px">缺省绕原点 (0, 0)</span>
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
  </el-card>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { geosApi, featureApi } from '../api'
import MapPreview from './components/MapPreview.vue'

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
  scale: 'sx/sy 分别为 X/Y 方向缩放因子；勾选后绕指定中心缩放',
  rotate: '绕原点或指定中心旋转，单位为度',
  affine: '通用 2D 仿射矩阵，缺省为单位阵'
}

const LABELS = { translate: '平移', scale: '缩放', rotate: '旋转', affine: '通用矩阵' }

const wktIn = ref('')
const selFeat = ref('')
const feats = ref([])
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

function buildPayload(wkt) {
  if (mode.value === 'translate') {
    return { op: 'translate', wkt, dx: n(p.value.dx), dy: n(p.value.dy) }
  }
  if (mode.value === 'scale') {
    if (useCenter.value) {
      // 绕中心缩放换算为等效仿射矩阵：x′ = cx + sx·(x−cx)
      const sx = n(p.value.sx), sy = n(p.value.sy)
      const cx = n(p.value.cx), cy = n(p.value.cy)
      return { op: 'affine', wkt, a: sx, b: 0, d: 0, e: sy,
               xoff: cx * (1 - sx), yoff: cy * (1 - sy) }
    }
    return { op: 'scale', wkt, sx: n(p.value.sx), sy: n(p.value.sy) }
  }
  if (mode.value === 'rotate') {
    const payload = { op: 'rotate', wkt, angle: n(p.value.angle) }
    if (useCenter.value) {
      payload.cx = n(p.value.cx)
      payload.cy = n(p.value.cy)
    }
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

async function loadFeats() {
  try {
    const data = await featureApi.list({ limit: 200 })
    feats.value = data.features || []
  } catch (e) { /* 矢量数据不可用时下拉留空即可 */ }
}
onMounted(loadFeats)
</script>
