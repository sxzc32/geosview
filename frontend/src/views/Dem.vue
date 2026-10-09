<template>
  <el-row :gutter="16">
    <!-- DEM 地图管理（需求 12：移除 DEM 高程融合功能，仅保留文件管理） -->
    <el-col :span="24">
      <el-card shadow="never" class="card">
        <template #header>DEM 地图管理</template>
        <div class="upload-row">
          <el-upload :show-file-list="false" :http-request="doUpload" accept=".tif,.tiff,.asc,.hgt,.img">
            <el-button type="primary" size="small" :loading="uploading">
              {{ uploading ? `上传中 ${uploadPct}%` : '导入 DEM' }}
            </el-button>
          </el-upload>
          <el-button size="small" @click="loadList">刷新</el-button>
          <span class="hint">支持 tif / tiff / asc / hgt / img</span>
        </div>
        <el-table :data="dems" v-loading="loadingList" size="small" border max-height="640">
          <el-table-column prop="name" label="文件名" show-overflow-tooltip />
          <el-table-column label="大小" width="120">
            <template #default="{ row }">{{ fmtSize(row.size) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="226" class-name="op-col">
            <template #default="{ row }">
              <el-button text type="success" size="small" @click="openPreview(row)">预览</el-button>
              <el-button text type="warning" size="small" @click="doDownload(row.name)">下载</el-button>
              <el-button text type="primary" size="small" @click="doRename(row.name)">修改</el-button>
              <el-popconfirm title="确认删除该 DEM？" @confirm="doDelete(row.name)">
                <template #reference>
                  <el-button text type="danger" size="small">删除</el-button>
                </template>
              </el-popconfirm>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无 DEM 文件" :image-size="60" />
          </template>
        </el-table>
      </el-card>
    </el-col>
  </el-row>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { demApi } from '../api'

const dems = ref([])
const loadingList = ref(false)
const uploading = ref(false)
const uploadPct = ref(0)

function fmtSize(n) {
  if (n == null) return '-'
  if (n > 1024 * 1024) return (n / 1024 / 1024).toFixed(1) + ' MB'
  if (n > 1024) return (n / 1024).toFixed(1) + ' KB'
  return n + ' B'
}

async function loadList() {
  loadingList.value = true
  try {
    const data = await demApi.list()
    dems.value = data.dems || []
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loadingList.value = false
  }
}

async function doUpload({ file }) {
  uploading.value = true
  uploadPct.value = 0
  try {
    // 需求 20：30K 分片上传，按钮显示进度百分比
    await demApi.upload(file, p => { uploadPct.value = p })
    ElMessage.success(`已上传 ${file.name}`)
    await loadList()
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    uploading.value = false
  }
}

/** 单条预览：新窗口打开整页预览（纯出图 + 元信息，不带地图） */
function openPreview(row) {
  window.open(location.origin + location.pathname + '#/preview/dem?name=' + encodeURIComponent(row.name), '_blank')
}

/** 需求 27：下载 DEM 原始文件（后端流式下载端点，Content-Disposition 触发保存） */
function doDownload(name) {
  const a = document.createElement('a')
  a.href = '/api/dem/download?name=' + encodeURIComponent(name)
  a.download = name
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
}

async function doDelete(name) {
  try {
    await demApi.remove(name)
    ElMessage.success(`已删除 ${name}`)
    await loadList()
  } catch (e) {
    ElMessage.error(e.message)
  }
}

/** 重命名（U）：扩展名自动保持不变 */
async function doRename(oldName) {
  try {
    const { value } = await ElMessageBox.prompt('请输入新文件名（扩展名自动保持不变）', `重命名 ${oldName}`, {
      inputValue: oldName,
      inputPattern: /^[\w\u4e00-\u9fa5\-. ]+$/,
      inputErrorMessage: '文件名含非法字符',
      confirmButtonText: '确定',
      cancelButtonText: '取消'
    })
    const newName = String(value || '').trim()
    // 未带扩展名时后端会沿用原扩展名，归一化后再比较，避免同名提交触发 409
    const oldExt = oldName.includes('.') ? oldName.slice(oldName.lastIndexOf('.')) : ''
    const normalized = oldExt && !newName.includes('.') ? newName + oldExt : newName
    if (normalized === oldName) {
      ElMessage.info('文件名没有改变')
      return
    }
    const res = await demApi.rename(oldName, newName)
    ElMessage.success(`已重命名为 ${res.name}`)
    await loadList()
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') ElMessage.error(e.message)
  }
}

onMounted(loadList)
</script>

<style scoped>
.card { margin-bottom: 16px; }
.upload-row { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
:deep(td.op-col .cell) { white-space: nowrap; }
</style>
