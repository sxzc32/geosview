<template>
  <el-card shadow="never">
    <el-alert
      type="info" :closable="false" show-icon style="margin-bottom: 14px"
      title="几何形态与三角网/泰森由上游 GEOS 算子计算；地形建模（TIN 高程插值）、站点服务范围划分与就近分配为组合分析。坐标为平面语义（局部坐标系或经纬度均可）。"
    />
    <el-tabs v-model="subTab" type="card" class="ana-tabs">
      <!-- ============ 几何形态 ============ -->
      <el-tab-pane label="几何形态" name="shape" lazy>
        <el-form label-width="120px" size="default">
          <!-- 需求 54/70：矢量数据列表 + 5 条分页，行首单选圈或点行选定回填输入几何，行内「预览」弹窗 -->
          <el-form-item label="矢量数据">
            <div style="width: 100%">
              <el-table :data="FEAT.rows" v-loading="FEAT.loading" size="small" style="width: 100%"
                        highlight-current-row @row-click="FEAT.choose">
                <!-- 需求 70：行首单选空心圆，风格同「空间判断」列表 -->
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
              <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，WKT 自动填入「输入几何」输入框</div>
            </div>
          </el-form-item>
          <el-form-item label="输入几何">
            <el-input v-model="shapeWkt" type="textarea" :rows="3" class="mono"
                      placeholder="POLYGON / LINESTRING / MULTIPOINT …" />
            <div class="wkt-import">
              <!-- 需求 54：导入仅回填本输入框，不入库 -->
              <el-upload :show-file-list="false" accept=".csv" :http-request="importWktFile">
                <el-button>导入 WKT 文件</el-button>
              </el-upload>
              <span class="hint">支持矢量数据「导出」的 .csv（fclass,wkt 两列），取第一条几何；仅回填输入框，不入库</span>
            </div>
          </el-form-item>
          <el-form-item label="凹包参数">
            <span class="hint" style="margin-right: 8px">ratio（0~1，越小越贴近）</span>
            <el-input-number v-model="hullRatio" :min="0.01" :max="1" :step="0.05" style="width: 120px" />
            <el-checkbox v-model="hullHoles" style="margin-left: 16px">允许内环孔洞</el-checkbox>
          </el-form-item>
          <el-form-item>
            <!-- 需求 55：哪个操作被选中执行哪个点亮（shapeOp 记录最近一次执行的操作） -->
            <el-button :type="shapeOp === 'convex_hull' ? 'primary' : ''" :loading="busy === 'convex_hull'" @click="runShape('convex_hull', {})">凸包</el-button>
            <el-button :type="shapeOp === 'concave_hull' ? 'primary' : ''" :loading="busy === 'concave_hull'" @click="runShape('concave_hull', { ratio: hullRatio, allow_holes: hullHoles ? 1 : 0 })">凹包</el-button>
            <el-button :type="shapeOp === 'envelope' ? 'primary' : ''" :loading="busy === 'envelope'" @click="runShape('envelope', {})">外接矩形</el-button>
            <el-button :type="shapeOp === 'centroid' ? 'primary' : ''" :loading="busy === 'centroid'" @click="runShape('centroid', {})">质心</el-button>
            <el-button @click="shapeWkt = SAMPLES.shape">示例：L 形面</el-button>
            <!-- 需求 42：预览按钮带开关功能，点击展开/收起地图预览 -->
            <el-button class="btn-3d" @click="openPreviewMap('shape')">{{ showShapeMap ? '收起预览' : '预览' }}</el-button>
          </el-form-item>
        </el-form>
        <template v-if="shapeRes">
          <el-divider content-position="left">分析结果（{{ opLabel[shapeOp] }}）</el-divider>
          <el-input :model-value="shapeRes" type="textarea" :rows="3" readonly class="mono" />
        </template>
        <!-- 点击「预览」后才显示地图与几何体叠加（需求 5） -->
        <template v-if="showShapeMap">
          <el-divider content-position="left">地图预览</el-divider>
          <!-- 需求 110：质心操作时地图上同时显示输入矢量图（几何 A）与质心结果 -->
          <MapPreview :key="`shape-${shapeEpoch}`" :wkt-a="shapeOp === 'centroid' ? shapeWkt : ''"
                      legend-a="输入几何（矢量图）" :wkt-r="shapeRes" :height="300" tab-name="analysis"
                      legend-r="分析结果" />
        </template>
      </el-tab-pane>

      <!-- ============ 三角网与泰森 ============ -->
      <el-tab-pane label="三角网与泰森" name="mesh" lazy>
        <el-form label-width="120px" size="default">
          <!-- 需求 99：矢量下拉改列表（几何形态同款）：行首单选圈或点行选定回填，行内「预览」弹窗 -->
          <el-form-item label="点集输入">
            <div style="width: 100%">
              <el-table :data="MESH.rows" v-loading="MESH.loading" size="small" style="width: 100%"
                        highlight-current-row @row-click="MESH.choose">
                <el-table-column width="44" align="center">
                  <template #default="{ row }">
                    <el-radio v-model="MESH.sel" :value="row.id"><span></span></el-radio>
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
              <el-pagination background layout="prev, pager, next, total" :total="MESH.total"
                             :page-size="MESH.pageSize" :current-page="MESH.page"
                             style="margin-top: 6px; justify-content: flex-end" @current-change="MESH.onPage" />
              <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，WKT 自动填入「点集输入」输入框</div>
            </div>
            <el-input v-model="meshWkt" type="textarea" :rows="3" class="mono" style="margin-top: 8px"
                      placeholder="MULTIPOINT ((x y), (x y), …)，至少 3 个点" />
          </el-form-item>
          <el-form-item>
            <el-checkbox v-model="meshEdges">只输出边框（线框）</el-checkbox>
          </el-form-item>
          <el-form-item>
            <el-button :type="meshOp === 'delaunay' ? 'primary' : ''" :loading="busy === 'delaunay'" @click="runMesh('delaunay')">德劳内三角网</el-button>
            <el-button :type="meshOp === 'voronoi' ? 'primary' : ''" :loading="busy === 'voronoi'" @click="runMesh('voronoi')">泰森多边形</el-button>
            <el-button @click="meshWkt = SAMPLES.mesh">示例：5 点</el-button>
            <el-button class="btn-3d" @click="openPreviewMap('mesh')">{{ showMeshMap ? '收起预览' : '预览' }}</el-button>
          </el-form-item>
        </el-form>
        <template v-if="meshRes">
          <el-divider content-position="left">分析结果（{{ opLabel[meshOp] }}）</el-divider>
          <el-input :model-value="meshRes" type="textarea" :rows="4" readonly class="mono" />
        </template>
        <template v-if="showMeshMap">
          <el-divider content-position="left">地图预览</el-divider>
          <MapPreview :key="`mesh-${meshEpoch}`" :wkt-r="meshRes" :height="300" tab-name="analysis"
                      legend-r="分析结果" />
        </template>
      </el-tab-pane>

      <!-- ============ 地形建模 ============ -->
      <el-tab-pane label="地形建模" name="terrain" lazy>
        <el-form label-width="120px" size="default">
          <!-- 需求 99：矢量下拉改列表（几何形态同款） -->
          <el-form-item label="高程点集">
            <div style="width: 100%">
              <el-table :data="TERR.rows" v-loading="TERR.loading" size="small" style="width: 100%"
                        highlight-current-row @row-click="TERR.choose">
                <el-table-column width="44" align="center">
                  <template #default="{ row }">
                    <el-radio v-model="TERR.sel" :value="row.id"><span></span></el-radio>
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
              <el-pagination background layout="prev, pager, next, total" :total="TERR.total"
                             :page-size="TERR.pageSize" :current-page="TERR.page"
                             style="margin-top: 6px; justify-content: flex-end" @current-change="TERR.onPage" />
              <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，WKT 自动填入「高程点集」输入框</div>
            </div>
            <el-input v-model="terrainWkt" type="textarea" :rows="3" class="mono" style="margin-top: 8px"
                      placeholder="MULTIPOINT Z ((x y z), …)，至少 3 个不共线高程点" />
          </el-form-item>
          <el-form-item label="查询点（可选）">
            <el-input v-model="terrainQWkt" type="textarea" :rows="2" class="mono"
                      placeholder="MULTIPOINT ((x y), …)：对每个查询点做 TIN 线性高程插值" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="busy === 'terrain'" @click="runTerrain">生成 TIN 并插值</el-button>
            <el-button @click="fillTerrainSample">示例：5 高程点 + 2 查询点</el-button>
            <el-button class="btn-3d" @click="openPreviewMap('terrain')">{{ showTerrainMap ? '收起预览' : '预览' }}</el-button>
          </el-form-item>
        </el-form>
        <template v-if="terrainRes">
          <el-divider content-position="left">建模结果</el-divider>
          <el-descriptions :column="4" border size="small">
            <el-descriptions-item label="三角形数">{{ terrainRes.triangles }}</el-descriptions-item>
            <el-descriptions-item label="TIN 面积">{{ terrainRes.tin_area }}</el-descriptions-item>
            <el-descriptions-item label="最低高程">{{ terrainRes.zmin }}</el-descriptions-item>
            <el-descriptions-item label="最高高程">{{ terrainRes.zmax }}</el-descriptions-item>
          </el-descriptions>
          <div v-if="terrainRes.elevations.length" style="margin-top: 12px">
            <div class="hint" style="margin-bottom: 6px">查询点插值结果（TIN 线性插值；TIN 外的点无法插值）</div>
            <el-table :data="terrainRes.elevations" size="small" border max-height="260">
              <el-table-column prop="name" label="点号" width="80" />
              <el-table-column prop="x" label="X" width="120" />
              <el-table-column prop="y" label="Y" width="120" />
              <el-table-column label="插值高程" width="140">
                <template #default="{ row }">
                  <el-tag v-if="row.outside" type="info" size="small">TIN 外</el-tag>
                  <span v-else class="mono">{{ row.z }}</span>
                </template>
              </el-table-column>
            </el-table>
          </div>
          <el-collapse style="margin-top: 10px">
            <el-collapse-item title="TIN 几何（WKT，带 Z）">
              <pre class="mono pre">{{ terrainRes.tin }}</pre>
            </el-collapse-item>
          </el-collapse>
        </template>
        <template v-if="showTerrainMap">
          <el-divider content-position="left">地图预览</el-divider>
          <MapPreview :key="`terrain-${terrainEpoch}`" :wkt-r="terrainTin" :layers="terrainQLayers" :height="300"
                      tab-name="analysis" legend-r="TIN 三角网" />
        </template>
      </el-tab-pane>

      <!-- ============ 站点服务 ============ -->
      <el-tab-pane label="站点服务" name="sites" lazy>
        <el-form label-width="120px" size="default">
          <!-- 需求 99：矢量下拉改列表（几何形态同款） -->
          <el-form-item label="站点">
            <div style="width: 100%">
              <el-table :data="SITES.rows" v-loading="SITES.loading" size="small" style="width: 100%"
                        highlight-current-row @row-click="SITES.choose">
                <el-table-column width="44" align="center">
                  <template #default="{ row }">
                    <el-radio v-model="SITES.sel" :value="row.id"><span></span></el-radio>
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
              <el-pagination background layout="prev, pager, next, total" :total="SITES.total"
                             :page-size="SITES.pageSize" :current-page="SITES.page"
                             style="margin-top: 6px; justify-content: flex-end" @current-change="SITES.onPage" />
              <div class="hint" style="margin-top: 4px">点击行或行首单选圈选定该矢量，WKT 自动填入「站点」输入框</div>
            </div>
            <el-input v-model="sitesWkt" type="textarea" :rows="3" class="mono" style="margin-top: 8px"
                      placeholder="MULTIPOINT ((x y), …)，≥2 个站点；自动编号 S1、S2…" />
          </el-form-item>
          <el-form-item label="目标点（可选）">
            <el-input v-model="targetsWkt" type="textarea" :rows="2" class="mono"
                      placeholder="MULTIPOINT ((x y), …)：就近分配时必填，自动编号 T1、T2…" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="busy === 'service'" @click="runServiceArea">生成服务范围（泰森）</el-button>
            <el-button type="success" :loading="busy === 'assign'" @click="runAssign">就近分配</el-button>
            <el-button @click="sitesWkt = SAMPLES.sites; targetsWkt = SAMPLES.targets">示例：3 站点 + 4 目标</el-button>
            <el-button class="btn-3d" @click="openPreviewMap('site')">{{ showSiteMap ? '收起预览' : '预览' }}</el-button>
          </el-form-item>
        </el-form>

        <template v-if="cells.length">
          <el-divider content-position="left">服务范围（单元面积单位与坐标系一致）</el-divider>
          <el-table :data="cells" size="small" border max-height="220">
            <el-table-column label="" width="48">
              <template #default="{ row }">
                <span class="dot" :style="{ background: colorOf[row.name] }"></span>
              </template>
            </el-table-column>
            <el-table-column prop="name" label="站点" width="100" />
            <el-table-column label="站点坐标" min-width="160">
              <template #default="{ row }"><span class="mono">({{ row.x }}, {{ row.y }})</span></template>
            </el-table-column>
            <el-table-column prop="area" label="服务单元面积" width="140" />
            <el-table-column label="WKT" min-width="200" show-overflow-tooltip>
              <template #default="{ row }"><span class="mono">{{ row.wkt }}</span></template>
            </el-table-column>
          </el-table>
        </template>

        <template v-if="assignRes">
          <el-divider content-position="left">就近分配结果</el-divider>
          <div style="margin-bottom: 8px">
            <el-tag v-for="s in assignRes.summary" :key="s.name" size="small" style="margin-right: 8px"
                    :color="colorOf[s.name]" class="sum-tag">
              {{ s.name }}：{{ s.count }} 个目标
            </el-tag>
          </div>
          <el-table :data="assignRes.assignments" size="small" border max-height="260">
            <el-table-column label="" width="48">
              <template #default="{ row }">
                <span class="dot" :style="{ background: colorOf[row.site] }"></span>
              </template>
            </el-table-column>
            <el-table-column prop="name" label="目标" width="90" />
            <el-table-column label="目标坐标" min-width="140">
              <template #default="{ row }"><span class="mono">({{ row.x }}, {{ row.y }})</span></template>
            </el-table-column>
            <el-table-column label="就近站点" width="110">
              <template #default="{ row }">
                <el-tag size="small" effect="dark" :color="colorOf[row.site]" class="sum-tag">{{ row.site }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="distance" label="距离" width="120" />
          </el-table>
        </template>

        <template v-if="showSiteMap">
          <el-divider content-position="left">地图预览</el-divider>
          <MapPreview :key="`site-${siteEpoch}`" :layers="siteLayers" :height="320" tab-name="analysis" :legend="false" />
        </template>
      </el-tab-pane>
    </el-tabs>

    <!-- 需求 70：矢量数据行内「预览」弹窗（带底图，默认 9 级，仅显示当前对象几何） -->
    <el-dialog v-model="pvDlg.visible" :title="pvDlg.title" width="720px" destroy-on-close>
      <MapPreview :wkt-a="pvDlg.wkt" :height="360" :tab-name="'analysis'" legend-a="矢量几何" />
    </el-dialog>
  </el-card>
</template>

<script setup>
import { ref, reactive, computed, provide, watch, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { geosApi, analysisApi, featureApi } from '../api'
import { parseWKT } from '../wkt'
import MapPreview from './components/MapPreview.vue'

/** 需求 5：各子页签点击「预览」后才显示地图叠加 */
const showShapeMap = ref(false)
const showMeshMap = ref(false)
const showTerrainMap = ref(false)
const showSiteMap = ref(false)

/* 需求 17：每次点击「预览」递增 epoch 强制 MapPreview 重挂载（全量清空上次图层缓存，防叠加） */
const shapeEpoch = ref(0)
const meshEpoch = ref(0)
const terrainEpoch = ref(0)
const siteEpoch = ref(0)

/** 需求 42：各子页签「预览」按钮带开关功能——点击展开（epoch 递增强制重挂载防叠加）、再点收起 */
function openPreviewMap(which) {
  if (which === 'shape') { showShapeMap.value = !showShapeMap.value; if (showShapeMap.value) shapeEpoch.value++ }
  else if (which === 'mesh') { showMeshMap.value = !showMeshMap.value; if (showMeshMap.value) meshEpoch.value++ }
  else if (which === 'terrain') { showTerrainMap.value = !showTerrainMap.value; if (showTerrainMap.value) terrainEpoch.value++ }
  else if (which === 'site') { showSiteMap.value = !showSiteMap.value; if (showSiteMap.value) siteEpoch.value++ }
}

const PALETTE = ['#1e6fff', '#e64340', '#18a058', '#f0a020', '#9254de', '#13c2c2', '#eb2f96', '#a0d911', '#fa8c16', '#2f54eb']

const SAMPLES = {
  shape: 'POLYGON ((116.28 39.88, 116.34 39.88, 116.34 39.91, 116.31 39.91, 116.31 39.94, 116.28 39.94, 116.28 39.88))',
  mesh: 'MULTIPOINT ((116.28 39.88), (116.34 39.88), (116.34 39.94), (116.28 39.94), (116.31 39.91))',
  terrainPts: 'MULTIPOINT Z ((116.28 39.88 10), (116.34 39.88 30), (116.34 39.94 60), (116.28 39.94 20), (116.31 39.91 45))',
  terrainQ: 'MULTIPOINT ((116.30 39.90), (116.33 39.92))',
  sites: 'MULTIPOINT ((116.28 39.88), (116.34 39.88), (116.32 39.94))',
  targets: 'MULTIPOINT ((116.29 39.89), (116.33 39.90), (116.32 39.93), (116.30 39.92))'
}

const opLabel = {
  convex_hull: '凸包', concave_hull: '凹包', envelope: '外接矩形', centroid: '质心',
  delaunay: '德劳内三角网', voronoi: '泰森多边形'
}

const subTab = ref('shape')
provide('activeSubTab', subTab)
// 需求 57：切换子页签时所有预览重置为关闭状态
watch(subTab, () => {
  showShapeMap.value = false
  showMeshMap.value = false
  showTerrainMap.value = false
  showSiteMap.value = false
})

const busy = ref('')

/* ---------- 点集解析辅助 ---------- */
function collectPts(parsed, out) {
  const { type, coordinates } = parsed
  if (type === 'POINT') out.push(coordinates)
  else if (type === 'MULTIPOINT') out.push(...coordinates)
  else if (type === 'GEOMETRYCOLLECTION') coordinates.forEach(g => collectPts(g, out))
  else throw new Error(`需要点集输入，收到 ${type}`)
}

function ptsFromWkt(text, needZ = false) {
  const parsed = parseWKT(text)
  if (!parsed) throw new Error('WKT 解析失败')
  const raw = []
  collectPts(parsed, raw)
  if (!raw.length) throw new Error('未解析到任何点')
  return raw.map((c, i) => {
    const [x, y, z] = c
    if (!Number.isFinite(x) || !Number.isFinite(y)) throw new Error(`第 ${i + 1} 个点坐标非法`)
    if (z !== undefined && !Number.isFinite(z)) throw new Error(`第 ${i + 1} 个点高程非法`)
    if (needZ && z === undefined) throw new Error(`第 ${i + 1} 个点缺少高程 Z（须为 MULTIPOINT Z）`)
    return { x, y, z: z || 0 }
  })
}

const f9 = n => String(Number(n.toFixed(9)))
function ptsToWkt(pts, dim3 = false) {
  const body = pts
    .map(p => dim3 ? `(${f9(p.x)} ${f9(p.y)} ${f9(p.z)})` : `(${f9(p.x)} ${f9(p.y)})`)
    .join(', ')
  return (dim3 ? 'MULTIPOINT Z (' : 'MULTIPOINT (') + body + ')'
}

/* ---------- 几何形态 ---------- */
const shapeWkt = ref('')
const shapeRes = ref('')
const shapeOp = ref('')
const hullRatio = ref(0.3)
const hullHoles = ref(false)

/* ---- 矢量数据选择（需求 54）：列表 + 5 条分页，「选用」回填输入几何（不入库） ---- */
const WKT_TYPES = 'POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION'
const wktType = wkt => (String(wkt || '').match(new RegExp(`^\\s*(${WKT_TYPES})`, 'i')) || ['', '-'])[1].toUpperCase()
const typeTag = wkt => {
  const t = wktType(wkt)
  return t.startsWith('POLYGON') || t === 'GEOMETRYCOLLECTION' ? 'success'
    : t.startsWith('LINE') ? 'warning' : t.startsWith('POINT') ? 'primary' : 'info'
}
const WKT_RE = /^\s*(POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION)\s/i

/** 导入 WKT 文件（需求 54）：.csv 与矢量「导出」结构一致，仅回填输入框，不入库 */
function importWktFile({ file }) {
  const parseCsvLine = line => {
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
  const reader = new FileReader()
  reader.onload = () => {
    let text = String(reader.result || '')
    if (text.charCodeAt(0) === 0xFEFF) text = text.slice(1) // 去 BOM
    const lines = text.split(/\r?\n/).map(l => l.trim()).filter(Boolean)
    // 跳过表头（fclass,wkt 或旧版 id,name,fclass,wkt）
    if (lines.length && /^(id|name|fclass)\s*,/i.test(lines[0])) lines.shift()
    for (const line of lines) {
      const wkt = (parseCsvLine(line).find(c => WKT_RE.test(c)) || '').trim()
      if (!wkt) continue
      shapeWkt.value = wkt
      ElMessage.success('已导入 WKT 到输入几何')
      return
    }
    ElMessage.warning('CSV 中未找到 WKT 几何（需 fclass,wkt 两列，wkt 以 POINT/LINESTRING/POLYGON… 开头）')
  }
  reader.readAsText(file)
}

/** 需求 99：矢量列表工厂（几何形态同款，5 条/页）：行首单选圈（sel）或点行选定，
 *  watch(sel) 收敛统一回填目标输入框——行点击与 radio v-model 双路径都改 sel，任一路径失效有另一条兜底 */
function useFeatList(target, label) {
  const L = reactive({
    rows: [], total: 0, page: 1, loading: false, pageSize: 5,
    sel: '',
    async load() {
      L.loading = true
      try {
        const data = await featureApi.list({ limit: L.pageSize, offset: (L.page - 1) * L.pageSize })
        L.rows = data.features || []
        L.total = data.total || 0
      } catch (e) { L.rows = []; L.total = 0 }
      finally { L.loading = false }
    },
    onPage(p) { L.page = p; L.load() },
    choose(row) {
      if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
      L.sel = row.id
    }
  })
  watch(() => L.sel, id => {
    if (id === '') return
    const row = L.rows.find(r => r.id === id)
    if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
    target.value = row.wkt
    ElMessage.success(`已选定「${row.name || '#' + row.id}」并填入${label}`)
  })
  return L
}

/** 需求 70：矢量数据行内「预览」，弹窗 MapPreview 带底图默认 9 级 */
const pvDlg = reactive({ visible: false, title: '', wkt: '' })
function previewFeat(row) {
  if (!row || !row.wkt) { ElMessage.warning('该矢量数据没有 WKT 几何'); return }
  pvDlg.title = '预览 - ' + (row.name || '#' + row.id)
  pvDlg.wkt = row.wkt
  pvDlg.visible = true
}

async function runShape(op, params) {
  if (!shapeWkt.value.trim()) return ElMessage.warning('请先输入几何（或点示例）')
  busy.value = op
  shapeOp.value = op // 需求 55：点击即点亮所选操作按钮
  try {
    const res = await geosApi.geometry({ op, wkt: shapeWkt.value.trim(), ...params })
    shapeRes.value = res.result
    if (/\bEMPTY\b/.test(res.result || '')) ElMessage.warning('结果为空：输入几何可能退化（如共线/重叠点），上游未生成有效图形') // 需求 94
    if (showShapeMap.value) shapeEpoch.value++ // 需求 56：重挂载确保预览只渲染最新结果
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = ''
  }
}

/* ---------- 三角网与泰森 ---------- */
const meshWkt = ref('')
const meshRes = ref('')
const meshOp = ref('')
const meshEdges = ref(false)

async function runMesh(op) {
  let wkt
  try {
    wkt = ptsToWkt(ptsFromWkt(meshWkt.value))
  } catch (e) {
    return ElMessage.warning(e.message)
  }
  busy.value = op
  meshOp.value = op // 需求 55：点击即点亮所选操作按钮
  try {
    const res = await geosApi.geometry({ op, wkt, only_edges: meshEdges.value ? 1 : 0 })
    meshRes.value = res.result
    if (/\bEMPTY\b/.test(res.result || '')) ElMessage.warning('结果为空：点集可能共线，无法生成三角网/泰森单元') // 需求 94
    if (showMeshMap.value) meshEpoch.value++ // 需求 56：重挂载确保预览只渲染最新结果
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = ''
  }
}

/* ---------- 地形建模 ---------- */
const terrainWkt = ref('')
const terrainQWkt = ref('')
const terrainRes = ref(null)

const terrainTin = computed(() => (terrainRes.value ? terrainRes.value.tin : ''))
const terrainQLayers = computed(() => {
  if (!terrainRes.value || !terrainRes.value.elevations.length) return []
  const inside = terrainRes.value.elevations.filter(e => !e.outside)
  const outside = terrainRes.value.elevations.filter(e => e.outside)
  const items = []
  if (inside.length) items.push({ wkt: ptsToWkt(inside), color: '#111111', weight: 3 })
  if (outside.length) items.push({ wkt: ptsToWkt(outside), color: '#888888', weight: 2, dashArray: '4 4' })
  return items
})

function fillTerrainSample() {
  terrainWkt.value = SAMPLES.terrainPts
  terrainQWkt.value = SAMPLES.terrainQ
}

async function runTerrain() {
  let points = []
  let queries = []
  try {
    points = ptsFromWkt(terrainWkt.value, true)
    if (terrainQWkt.value.trim()) queries = ptsFromWkt(terrainQWkt.value)
  } catch (e) {
    return ElMessage.warning(e.message)
  }
  busy.value = 'terrain'
  try {
    terrainRes.value = await analysisApi.terrain({ points, queries })
    if (showTerrainMap.value) terrainEpoch.value++ // 需求 56：重挂载确保预览只渲染最新结果
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = ''
  }
}

/* ---------- 站点服务 ---------- */
const sitesWkt = ref('')
const targetsWkt = ref('')
const cells = ref([])
const assignRes = ref(null)

const colorOf = computed(() => {
  const m = {}
  cells.value.forEach((c, i) => { m[c.name] = PALETTE[i % PALETTE.length] })
  return m
})

const siteLayers = computed(() => {
  const items = cells.value.map(c => ({ wkt: c.wkt, color: colorOf.value[c.name] || '#9254de' }))
  if (sitesWkt.value.trim()) items.push({ wkt: sitesWkt.value, color: '#111111', weight: 3 })
  if (assignRes.value) {
    const groups = {}
    assignRes.value.assignments.forEach(a => (groups[a.site] = groups[a.site] || []).push(a))
    Object.entries(groups).forEach(([site, list]) => {
      items.push({ wkt: ptsToWkt(list), color: colorOf.value[site] || '#e64340' })
    })
  }
  return items
})

/** 拉取服务范围并刷新 cells；返回响应或 null。不清空就近分配结果（由调用方决定）。 */
async function fetchServiceArea() {
  let sites = []
  try {
    sites = ptsFromWkt(sitesWkt.value)
  } catch (e) {
    ElMessage.warning(e.message)
    return null
  }
  busy.value = 'service'
  try {
    const res = await analysisApi.serviceArea({ sites: sites.map((p, i) => ({ name: `S${i + 1}`, x: p.x, y: p.y })) })
    cells.value = res.cells
    if (!res.cells.length) ElMessage.warning('未生成服务单元')
    return res
  } catch (e) {
    ElMessage.error(e.message)
    return null
  } finally {
    busy.value = ''
  }
}

async function runServiceArea() {
  if (await fetchServiceArea()) assignRes.value = null
}

async function runAssign() {
  let sites = []
  let targets = []
  try {
    sites = ptsFromWkt(sitesWkt.value)
    targets = ptsFromWkt(targetsWkt.value)
  } catch (e) {
    return ElMessage.warning(e.message)
  }
  if (!targets.length) return ElMessage.warning('请填写目标点集（就近分配必填）')
  busy.value = 'assign'
  try {
    assignRes.value = await analysisApi.assign({
      sites: sites.map((p, i) => ({ name: `S${i + 1}`, x: p.x, y: p.y })),
      targets: targets.map((p, i) => ({ name: `T${i + 1}`, x: p.x, y: p.y }))
    })
    if (!cells.value.length) await fetchServiceArea()
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = ''
  }
}

/* ---------- 矢量数据列表实例（需求 99：四个子页签共用工厂，几何形态同款） ---------- */
const FEAT = useFeatList(shapeWkt, '输入几何')
const MESH = useFeatList(meshWkt, '「点集输入」输入框')
const TERR = useFeatList(terrainWkt, '「高程点集」输入框')
const SITES = useFeatList(sitesWkt, '「站点」输入框')
onMounted(() => { FEAT.load(); MESH.load(); TERR.load(); SITES.load() })
</script>

<style scoped>
.ana-tabs :deep(.el-tabs__content) { padding-top: 10px; }
.dot { display: inline-block; width: 12px; height: 12px; border-radius: 2px; }
.sum-tag { border: none; color: #fff; }
</style>
