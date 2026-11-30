// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

import axios from 'axios'

const api = axios.create({ baseURL: '/api', timeout: 65000 })

api.interceptors.response.use(
  resp => resp.data,
  err => {
    const data = err.response && err.response.data
    const msg = (data && (data.error || data.message)) || err.message
    return Promise.reject(new Error(msg))
  }
)

export const geosApi = {
  ping: () => api.get('/geos/ping'),
  tasks: () => api.get('/geos/tasks'),
  task: id => api.get(`/geos/task/${id}`),
  deleteTask: id => api.delete(`/geos/task/${id}`),
  clearTasks: () => api.delete('/geos/tasks'),
  integrate: data => api.post('/geos/integrate', data),
  geometry: data => api.post('/geos/geometry', data)
}

export const judgeApi = {
  run: data => api.post('/geos/judge', data, { timeout: 120000 })
}

export const analysisApi = {
  terrain: data => api.post('/analysis/terrain', data, { timeout: 120000 }),
  serviceArea: data => api.post('/analysis/service-area', data, { timeout: 120000 }),
  assign: data => api.post('/analysis/assign', data, { timeout: 120000 })
}

export const featureApi = {
  list: params => api.get('/geos/features', { params }),
  get: id => api.get(`/geos/features/${id}`),
  create: data => api.post('/geos/features', data),
  update: (id, data) => api.put(`/geos/features/${id}`, data),
  remove: id => api.delete(`/geos/features/${id}`),
  query: data => api.post('/geos/features/query', data)
}

export const demApi = {
  list: () => api.get('/dem/list'),
  // 分片上传（需求 20）：30K 切片顺序追加，规避大文件整体上传触发 413；
  // onProgress(百分比) 可选回调
  upload: async (file, onProgress) => {
    if (!file.size) throw new Error('文件为空')
    const CHUNK = 30 * 1024
    const total = Math.ceil(file.size / CHUNK)
    const prep = await api.post('/dem/upload/prepare', { name: file.name })
    const uid = prep.upload_id
    for (let seq = 0; seq < total; seq++) {
      const blob = file.slice(seq * CHUNK, Math.min((seq + 1) * CHUNK, file.size))
      await api.post(`/dem/upload/chunk?upload_id=${uid}&seq=${seq}`, blob, {
        headers: { 'Content-Type': 'application/octet-stream' },
        timeout: 120000
      })
      if (onProgress) onProgress(Math.round(((seq + 1) / total) * 100))
    }
    return api.post('/dem/upload/finish', { upload_id: uid, name: file.name })
  },
  remove: name => api.delete(`/dem/${encodeURIComponent(name)}`),
  preview: name => api.get('/dem/preview', { params: { name } }),
  // 渲染元信息（高程范围/出图尺寸）；PNG 本体用 <img>/imageOverlay 直连 URL
  // 超大 TIF 首次解码可能数十秒，meta 放宽到 120s（需求 25）
  renderMeta: name => api.get('/dem/render', { params: { name, meta: 1 }, timeout: 120000 }),
  renderUrl: (name, mode = 'color') =>
    `/api/dem/render?name=${encodeURIComponent(name)}&mode=${mode}`,
  rename: (oldName, newName) =>
    api.post('/dem/rename', { old: oldName, new: newName }),
  coverage: data => api.post('/dem/coverage', data),
    coverageGeojson: taskId =>
    api.get('/dem/coverage-geojson', { params: { task_id: taskId } }),
  // 任务产物预览（需求 19）：渲染上游任务输出目录中的 TIF，与 DEM 渲染同管线
  taskRenderMeta: (taskId, name) =>
    api.get('/dem/task-render', { params: { task_id: taskId, name, meta: 1 } }),
  taskRenderUrl: (taskId, name, mode = 'color') =>
    `/api/dem/task-render?task_id=${encodeURIComponent(taskId)}&name=${encodeURIComponent(name)}&mode=${mode}`
}

export const taskFileUrl = (id, name) =>
  `/api/geos/task/${id}/file?name=${encodeURIComponent(name)}`
export const taskZipUrl = id => `/api/geos/task/${id}/zip`

// 空域叠加图层（etc/svr.cfg airspace_file 配置的 GeoJSON，缺失时返回空集）
export const airspaceApi = {
  get: () => api.get('/airspace')
}

// 数据融合：矢量库要素落盘 + DEM 目录 TIFF → 上游整合异步任务
export const integrateApi = {
  submit: data => api.post('/integrate', data)
}

export const configApi = {
  get: () => api.get('/config')
}
