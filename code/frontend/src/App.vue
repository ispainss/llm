<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import {
  Activity, AlertTriangle, Check, ClipboardList, FileText,
  Layers, RotateCcw, Save, Search, Sparkles, Ticket,
} from 'lucide-vue-next'
import { api } from './api'
import { allowedNextStatuses, nextStatusLabels, priorityLabels, workOrderStatusLabels } from './work-orders'

const activeView = ref('triage')
const rawText = ref('')
const fields = ref(null)
const similar = ref([])
const draft = ref(null)
const selectedRelated = ref(null)
const selectedPriority = ref(null)
const priorityChoiceMade = ref(false)
const searched = ref(false)
const fieldNames = { building: '楼栋', floor: '楼层', area: '区域', device: '设备', issue: '故障现象' }
const orders = ref([])
const summary = ref({ reports: 0, open_work_orders: 0, high_priority: 0 })
const busy = ref(false)
const loadingWorkspace = ref(true)
const failure = ref('')
const notice = ref('')
const dbConnected = ref(false)
const statusFilter = ref('')
const priorityFilter = ref('')
const statusChanging = ref(null)
const generatedBy = computed(() => draft.value?.provider || 'template')
const generatorLabel = computed(() => generatedBy.value === 'template_fallback' ? '模型暂不可用，已使用正式模板' : generatedBy.value === 'template' ? '本地正式模板' : `模型润色：${generatedBy.value}`)

const samples = [
  '图书馆二楼东侧饮水机按了没反应，不能出水',
  '食堂一楼东侧水龙头一直滴水，地面有积水',
  '教学楼三楼西侧教室空调打不开',
]

async function refreshWorkspace() {
  loadingWorkspace.value = true
  failure.value = ''
  try {
    const health = await api.health()
    const [counts, workOrders] = await Promise.all([api.summary(), api.workOrders({ status: statusFilter.value, priority: priorityFilter.value })])
    dbConnected.value = health.database === 'connected'
    summary.value = counts
    orders.value = workOrders
  } catch (error) {
    dbConnected.value = false
    failure.value = error.message
  } finally {
    loadingWorkspace.value = false
  }
}

async function analyze(mode) {
  const text = rawText.value.trim()
  if (text.length < 3) {
    failure.value = '至少输入 3 个字的报修描述。'
    return
  }
  busy.value = true
  failure.value = ''
  notice.value = ''
  try {
    if (mode === 'extract') {
      fields.value = (await api.extract(text)).fields
      selectedPriority.value = fields.value.priority
      priorityChoiceMade.value = false
    }
    else {
      similar.value = (await api.search(text)).items
      searched.value = true
      if (!similar.value.some((item) => item.id === selectedRelated.value)) selectedRelated.value = null
    }
  } catch (error) {
    failure.value = error.message
  } finally {
    busy.value = false
  }
}

async function makeDraft() {
  busy.value = true
  failure.value = ''
  try {
    const result = await api.draft(rawText.value.trim(), selectedRelated.value, priorityChoiceMade.value ? selectedPriority.value : null)
    fields.value = result.fields
    selectedPriority.value = result.fields.priority
    draft.value = result.draft
  } catch (error) {
    failure.value = error.message
  } finally {
    busy.value = false
  }
}

async function saveWorkOrder() {
  if (!draft.value) return
  busy.value = true
  failure.value = ''
  notice.value = ''
  try {
    const order = await api.saveCase({
      text: rawText.value.trim(),
      related_report_id: selectedRelated.value,
      priority: selectedPriority.value || fields.value?.priority || 'normal',
      title: draft.value.title,
      summary: draft.value.summary,
      generation_provider: generatedBy.value,
    })
    resetForm()
    notice.value = `工单 #${order.id} 已写入 MySQL。`
    await refreshWorkspace()
    activeView.value = 'orders'
  } catch (error) {
    failure.value = error.message
  } finally {
    busy.value = false
  }
}

function clearResults() {
  fields.value = null
  similar.value = []
  draft.value = null
  searched.value = false
  selectedRelated.value = null
  selectedPriority.value = null
  priorityChoiceMade.value = false
  failure.value = ''
  notice.value = ''
}

function resetForm() {
  rawText.value = ''
  clearResults()
}

watch(rawText, clearResults, { flush: 'sync' })
watch(selectedRelated, () => { draft.value = null }, { flush: 'sync' })

function setPriority(value) {
  selectedPriority.value = value
  priorityChoiceMade.value = true
  if (fields.value) fields.value = { ...fields.value, priority: value }
  draft.value = null
}

async function filterWorkOrders() {
  await refreshWorkspace()
}

async function advanceOrder(order, status) {
  statusChanging.value = order.id
  failure.value = ''
  notice.value = ''
  try {
    const updated = await api.updateWorkOrderStatus(order.id, status)
    notice.value = `工单 #${updated.id} 已更新为“${workOrderStatusLabels[updated.status]}”。`
    await refreshWorkspace()
  } catch (error) {
    failure.value = error.message
  } finally {
    statusChanging.value = null
  }
}

function formatTime(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }).format(new Date(value))
}

onMounted(refreshWorkspace)
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <a class="brand" href="#top" aria-label="校园报修工作台首页">
        <span class="brand-mark"><Layers :size="18" aria-hidden="true" /></span>
        <span>校园报修工作台</span>
      </a>
      <nav class="primary-nav" aria-label="主导航">
        <button :class="['nav-item', { selected: activeView === 'triage' }]" @click="activeView = 'triage'">
          <Search :size="16" aria-hidden="true" /> 报修分诊
        </button>
        <button :class="['nav-item', { selected: activeView === 'orders' }]" @click="activeView = 'orders'; refreshWorkspace()">
          <ClipboardList :size="16" aria-hidden="true" /> 工单列表
        </button>
      </nav>
      <div class="connection" :class="{ offline: !dbConnected }" role="status">
        <span class="connection-mark" aria-hidden="true"></span>
        {{ dbConnected ? 'MySQL 已连接' : 'MySQL 未连接' }}
      </div>
    </header>

    <main id="top" class="workspace">
      <section class="page-heading">
        <div>
          <h1>{{ activeView === 'triage' ? '报修分诊' : '工单列表' }}</h1>
          <p class="lead">{{ activeView === 'triage' ? '从报修描述提取信息，匹配历史事件并生成工单草稿。' : '查看已保存的工单草稿与关联报修信息。' }}</p>
        </div>
        <button class="button button-quiet" :disabled="busy || loadingWorkspace" @click="refreshWorkspace" title="刷新数据">
          <RotateCcw :size="16" aria-hidden="true" /> 刷新
        </button>
      </section>

      <section class="metrics" aria-label="当前数据">
        <div class="metric"><span>报修记录</span><strong>{{ summary.reports }}</strong></div>
        <div class="metric"><span>待处理工单</span><strong>{{ summary.open_work_orders }}</strong></div>
        <div class="metric"><span>高优先级报修</span><strong>{{ summary.high_priority }}</strong></div>
      </section>

      <div v-if="failure" class="message error-message" role="alert">
        <AlertTriangle :size="17" aria-hidden="true" /> <span>{{ failure }}</span>
      </div>
      <div v-if="notice" class="message success-message" role="status">
        <Check :size="17" aria-hidden="true" /> <span>{{ notice }}</span>
      </div>

      <section v-if="activeView === 'triage'" class="triage-grid">
        <div class="main-column">
          <section class="panel intake-panel" aria-labelledby="intake-title">
            <div class="panel-heading">
              <div>
                <h2 id="intake-title">报修描述</h2>
                <p>输入一段自然语言报修内容，开始分诊。</p>
              </div>
              <button class="icon-button" aria-label="清空报修描述" title="清空" :disabled="busy" @click="resetForm">
                <RotateCcw :size="17" aria-hidden="true" />
              </button>
            </div>
            <label class="visually-hidden" for="report-text">报修描述</label>
            <textarea id="report-text" v-model="rawText" :disabled="busy" maxlength="2000" placeholder="例如：图书馆二楼东侧饮水机按了没反应，不能出水。"></textarea>
            <div class="input-footer">
              <span>{{ rawText.length }} / 2000</span>
              <div class="sample-list" aria-label="示例报修">
                <button v-for="(sample, index) in samples" :key="sample" class="text-button" :disabled="busy" @click="rawText = sample">示例 {{ index + 1 }}</button>
              </div>
            </div>
            <div class="action-row">
              <button class="button button-primary" :disabled="busy || rawText.trim().length < 3" @click="analyze('extract')">
                <FileText :size="16" aria-hidden="true" /> 提取信息
              </button>
              <button class="button button-secondary" :disabled="busy || rawText.trim().length < 3 || !dbConnected" @click="analyze('search')">
                <Search :size="16" aria-hidden="true" /> 查找相似报修
              </button>
              <button class="button button-secondary" :disabled="busy || rawText.trim().length < 3" @click="makeDraft">
                <Sparkles :size="16" aria-hidden="true" /> 生成工单草稿
              </button>
            </div>
          </section>

          <section class="panel results-panel" aria-labelledby="matches-title">
            <div class="panel-heading">
              <div>
                <h2 id="matches-title">相似报修</h2>
                <p>按文本相似度排序，并结合地点和设备信息。</p>
              </div>
              <span class="result-count">{{ similar.length }} 条候选</span>
            </div>
            <div v-if="!dbConnected" class="empty-state">
              <Activity :size="20" aria-hidden="true" />
              <strong>等待数据库连接</strong>
              <span>配置 MySQL 后，历史记录会显示在这里。</span>
            </div>
            <div v-else-if="busy && !similar.length" class="loading-state" aria-live="polite">正在分析报修内容…</div>
            <div v-else-if="!similar.length" class="empty-state">
              <Search :size="20" aria-hidden="true" />
              <strong>{{ searched ? '暂无足够相似的报修' : '尚未检索' }}</strong>
            </div>
            <div v-else class="match-list">
              <label class="match-row" :class="{ chosen: selectedRelated === null }">
                <input v-model="selectedRelated" type="radio" :value="null" name="related-report" :disabled="busy" />
                <span class="match-copy"><strong>不关联历史报修</strong></span>
              </label>
              <label v-for="item in similar" :key="item.id" class="match-row" :class="{ chosen: selectedRelated === item.id }">
                <input v-model="selectedRelated" type="radio" :value="item.id" name="related-report" :disabled="busy" />
                <span class="match-copy">
                  <strong>{{ item.raw_text }}</strong>
                  <span>{{ [item.building, item.floor, item.device, item.issue].filter(Boolean).join(' / ') }}</span>
                  <span v-if="item.match_reasons?.length" class="reason-list">{{ item.match_reasons.join('、') }}</span>
                </span>
                <span class="match-score">{{ Math.round(item.score * 100) }}%</span>
              </label>
            </div>
          </section>
        </div>

        <aside class="side-column">
          <section class="panel extraction-panel" aria-labelledby="extract-title">
            <div class="panel-heading">
              <div>
                <h2 id="extract-title">提取结果</h2>
                <p>系统给出建议，报修人确认最终级别</p>
              </div>
              <FileText :size="18" class="panel-icon" aria-hidden="true" />
            </div>
            <div v-if="!fields" class="empty-inline">解析后显示地点、设备和故障现象。</div>
            <dl v-else class="field-list">
              <div><dt>地点</dt><dd>{{ fields.location || '待补充' }}</dd></div>
              <div><dt>设备</dt><dd>{{ fields.device || '待补充' }}</dd></div>
              <div><dt>现象</dt><dd>{{ fields.issue || '待补充' }}</dd></div>
            </dl>
            <div v-if="fields" class="priority-picker">
              <label for="priority-select">最终优先级</label>
              <select id="priority-select" :value="selectedPriority || fields.priority" :disabled="busy" @change="setPriority($event.target.value)">
                <option v-for="(label, value) in priorityLabels" :key="value" :value="value">{{ label }}</option>
              </select>
              <p>规则建议：{{ priorityLabels[fields.suggested_priority || fields.priority] || '普通' }}。请根据现场风险确认或调整。</p>
              <p v-if="draft === null && priorityChoiceMade">优先级已调整，请重新生成工单草稿后再保存。</p>
              <p v-if="(selectedPriority || fields.priority) === 'urgent'" class="urgent-guidance" role="alert">紧急级别用于人身安全或重大公共安全风险；请立即联系值班人员，系统不会替代应急处置。</p>
            </div>
            <p v-if="fields?.missing_fields?.length" class="missing-fields">待补充：{{ fields.missing_fields.map((key) => fieldNames[key]).join('、') }}</p>
          </section>

          <section class="panel draft-panel" aria-labelledby="draft-title">
            <div class="panel-heading">
              <div>
                <h2 id="draft-title">工单草稿</h2>
                <p>{{ draft ? generatorLabel : '尚未生成' }}</p>
              </div>
              <Ticket :size="18" class="panel-icon" aria-hidden="true" />
            </div>
            <div v-if="draft" class="draft-content">
              <label for="draft-title-input">工单标题</label>
              <input id="draft-title-input" v-model="draft.title" maxlength="160" />
              <label for="draft-summary-input">工单摘要</label>
              <textarea id="draft-summary-input" v-model="draft.summary" maxlength="6000" rows="7"></textarea>
              <div class="draft-actions">
                <button class="button button-primary" :disabled="busy || !dbConnected || draft.title.trim().length < 2 || draft.summary.trim().length < 2" @click="saveWorkOrder">
                  <Save :size="16" aria-hidden="true" /> 保存草稿
                </button>
              </div>
            </div>
            <div v-else class="empty-inline">草稿会保留原文和待核实信息，不自动补写故障原因。</div>
          </section>
        </aside>
      </section>

      <section v-else class="panel orders-panel" aria-labelledby="orders-title">
        <div class="panel-heading">
          <div>
            <h2 id="orders-title">已保存工单</h2>
            <p>按优先级和处理状态跟进；每次状态变更都会保存到 MySQL。</p>
          </div>
          <span class="result-count">{{ orders.length }} 条</span>
        </div>
        <div class="order-filters">
          <label for="order-status-filter">处理状态</label>
          <select id="order-status-filter" v-model="statusFilter">
            <option value="">全部状态</option>
            <option v-for="(label, value) in workOrderStatusLabels" :key="value" :value="value">{{ label }}</option>
          </select>
          <label for="order-priority-filter">优先级</label>
          <select id="order-priority-filter" v-model="priorityFilter">
            <option value="">全部级别</option>
            <option v-for="(label, value) in priorityLabels" :key="value" :value="value">{{ label }}</option>
          </select>
          <button class="button button-secondary" :disabled="loadingWorkspace" @click="filterWorkOrders">应用筛选</button>
          <button class="button button-quiet" :disabled="loadingWorkspace" @click="statusFilter = ''; priorityFilter = ''; filterWorkOrders()">清除</button>
        </div>
        <div v-if="loadingWorkspace" class="loading-state">正在读取工单…</div>
        <div v-else-if="!orders.length" class="empty-state">
          <ClipboardList :size="20" aria-hidden="true" />
          <strong>还没有工单</strong>
          <span>在报修分诊页生成并保存一份草稿。</span>
        </div>
        <div v-else class="table-wrap">
          <table>
            <thead><tr><th>工单与报修内容</th><th>优先级</th><th>处理状态</th><th>生成方式</th><th>创建时间</th><th>操作</th></tr></thead>
            <tbody>
              <tr v-for="order in orders" :key="order.id">
                <td>
                  <strong>{{ order.title }}</strong>
                  <details class="work-order-detail">
                    <summary>查看正式工单正文</summary>
                    <pre>{{ order.summary }}</pre>
                  </details>
                </td>
                <td><span :class="['priority-badge', `priority-${order.priority}`]">{{ priorityLabels[order.priority] || order.priority }}</span></td>
                <td><span :class="['status-badge', `status-${order.status}`]">{{ workOrderStatusLabels[order.status] || order.status }}</span></td>
                <td>{{ order.generation_provider }}</td>
                <td class="num">{{ formatTime(order.created_at) }}</td>
                <td><div class="order-actions"><button v-for="next in allowedNextStatuses(order.status)" :key="next" class="text-button" :disabled="statusChanging === order.id" @click="advanceOrder(order, next)">{{ nextStatusLabels[next] }}</button></div></td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </main>
    <footer class="app-footer"><span>校园报修归并与工单生成系统</span><span>示例语料为模拟数据</span></footer>
  </div>
</template>
