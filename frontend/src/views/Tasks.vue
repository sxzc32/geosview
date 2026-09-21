<template>
  <el-card shadow="never">
    <div class="toolbar">
      <el-switch v-model="auto" active-text="自动刷新" />
      <el-button size="small" style="margin-left: 16px" @click="load(true)">刷新</el-button>
      <span class="hint">每 3 秒轮询上游任务列表</span>
    </div>

    <el-table :data="tasks" v-loading="loading" size="small" border>
      <el-table-column label="任务 ID" width="300">
        <template #default="{ row }">
          <el-tooltip :content="row.task_id" placement="top">
            <span class="mono">{{ row.task_id }}</span>
          </el-tooltip>
        </template>
      </el-table-column>
      <el-table-column prop="type" label="类型" width="110" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="statusType(row.status)" size="small">{{ row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="耗时(ms)" width="100">
        <template #default="{ row }">{{ row.elapsed_ms == null ? '-' : row.elapsed_ms }}</template>
      </el-table-column>
      <el-table-column label="创建时间" width="180">
        <template #default="{ row }">{{ fmtTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作">
        <template #default="{ row }">
          <el-button text type="primary" size="small" @click="showDetail(row.task_id)">详情</el-button>
          <el-button v-if="row.type === 'coverage' && row.status === 'done'" text type="primary" size="small" @click="viewMap(row.task_id)">地图查看</el-button>
          <el-button text type="primary" size="small" :disabled="row.status !== 'done'" @click="dlZip(row.task_id)">下载 ZIP</el-button>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="暂无任务" :image-size="60" />
      </template>
    </el-table>

    <el-dialog v-model="detailVisible" :title="`任务详情 ${detail.task_id || ''}`" width="720px">
      <template v-if="detail.task_id">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="类型">{{ detail.type }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag :type="statusType(detail.status)" size="small">{{ detail.status }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="耗时(ms)">{{ detail.elapsed_ms == null ? '-' : detail.elapsed_ms }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ fmtTime(detail.created_at) }}</el-descriptions-item>
          <el-descriptions-item label="输出目录" :span="2">
            <span class="mono">{{ detail.output_dir || '-' }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="消息" :span="2">{{ detail.message || '-' }}</el-descriptions-item>
        </el-descriptions>

        <h4 class="sec">参数</h4>
        <pre class="mono pre">{{ JSON.stringify(detail.params || {}, null, 2) }}</pre>

        <h4 class="sec">产物文件</h4>
        <ul class="files">
          <li v-for="f in detail.files || []" :key="fname(f)">
            <a :href="taskFileUrl(detail.task_id, fname(f))" target="_blank">{{ fname(f) }}</a>
          </li>
          <li v-if="!(detail.files || []).length" class="hint">无产物文件</li>
        </ul>

        <el-button v-if="detail.zip || detail.status === 'done'" type="primary" size="small" @click="dlZip(detail.task_id)">
          下载任务 ZIP
        </el-button>
        <el-button v-if="detail.type === 'coverage' && detail.status === 'done'" size="small" @click="viewMap(detail.task_id)">
          地图查看
        </el-button>
      </template>
    </el-dialog>

    <MapCoverage v-model:visible="mapVisible" :task-id="mapTaskId" />
  </el-card>
</template>

<script setup>
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { geosApi, taskFileUrl, taskZipUrl } from '../api'
import MapCoverage from './components/MapCoverage.vue'

const INTERVAL = 3000
const tasks = ref([])
const loading = ref(false)
const auto = ref(true)
const detailVisible = ref(false)
const detail = ref({})
const mapVisible = ref(false)
const mapTaskId = ref('')

function viewMap(id) {
  mapTaskId.value = id
  mapVisible.value = true
}

let timer = null

function statusType(s) {
  return { pending: 'info', running: 'warning', done: 'success', error: 'danger' }[s] || 'info'
}

function fmtTime(v) {
  if (v == null || v === '') return '-'
  if (typeof v === 'number' && v > 1e9) {
    return new Date(v < 1e12 ? v * 1000 : v).toLocaleString('zh-CN', { hour12: false })
  }
  return v
}

function fname(f) {
  return typeof f === 'string' ? f : (f.name || JSON.stringify(f))
}

async function load(manual = false) {
  if (manual) loading.value = true
  try {
    const data = await geosApi.tasks()
    tasks.value = data.tasks || []
  } catch (e) {
    // 轮询失败静默（服务重启/网络抖动），手动刷新时提示
    if (manual) ElMessage.error(e.message)
  } finally {
    if (manual) loading.value = false
  }
}

function startTimer() {
  stopTimer()
  timer = setInterval(() => load(false), INTERVAL)
}
function stopTimer() {
  if (timer) { clearInterval(timer); timer = null }
}

watch(auto, v => (v ? startTimer() : stopTimer()))

async function showDetail(id) {
  try {
    detail.value = await geosApi.task(id)
    detailVisible.value = true
  } catch (e) {
    ElMessage.error(e.message)
  }
}

function dlZip(id) {
  window.open(taskZipUrl(id))
}

onMounted(() => {
  load(true)
  if (auto.value) startTimer()
})
onBeforeUnmount(stopTimer)
</script>

<style scoped>
.toolbar { display: flex; align-items: center; margin-bottom: 12px; }
.toolbar .hint { margin-left: 12px; }
.sec { margin: 16px 0 8px; }
.files { margin: 0; padding-left: 18px; }
.files li { line-height: 1.9; }
</style>
