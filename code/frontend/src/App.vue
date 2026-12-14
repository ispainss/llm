<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import {
  AlertTriangle, ArrowDown, ArrowRight, ArrowUpRight, Building2, Check, ChevronDown,
  ClipboardCheck, ClipboardList, Clock3, FileCheck2, FileText, Gauge, Info, LoaderCircle,
  MapPin, Plus, RefreshCw, RotateCcw, Save, Search, Sparkles, Trash2, Wrench,
} from 'lucide-vue-next'
import { api } from './api'
import { buildAnalysis, emptyIncident, normalizeAnalysis } from './repair-analysis'
import { allowedNextStatuses, nextStatusLabels, priorityLabels, workOrderStatusLabels } from './work-orders'

const activeView = ref('triage')
const rawText = ref('')
const localOnly = ref(false)
const fields = ref(null)
const review = ref(null)
const reviewEdited = ref(false)
const similar = ref([])
const draft = ref(null)
const draftInvalidated = ref(false)
const selectedRelated = ref(null)
const selectedPriority = ref(null)
const searched = ref(false)
const orders = ref([])
const summary = ref({ reports: 0, open_work_orders: 0, high_priority: 0 })
const action = ref('')
const loadingWorkspace = ref(true)
const failure = ref('')
const workspaceError = ref('')
const notice = ref('')
const dbConnected = ref(false)
const databaseKnown = ref(false)
const statusFilter = ref('')
const priorityFilter = ref('')
const statusChanging = ref(null)
const reviewTitle = ref(null)
const draftTitle = ref(null)
const busy = computed(() => !!action.value)
const hasText = computed(() => rawText.value.trim().length >= 3)
const modelOverride = computed(() => localOnly.value ? false : undefined)
const generatedBy = computed(() => draft.value?.provider || 'template')
const generatorLabel = computed(() => generatedBy.value === 'template_fallback' ? '模型不可用 · 本地模板' : generatedBy.value === 'template' ? '本地模板' : `模型生成 · ${generatedBy.value}`)
const providerLabels = { qwen: '千问识别', rules: '本地规则', rules_fallback: '本地回退' }
const provider = computed(() => fields.value?.extraction_provider || 'rules')
const aiWarning = computed(() => {
  const hints = {
    timeout: '模型响应超时',
    connection_error: '无法连接模型服务',
    invalid_url: '模型服务地址配置有误',
    invalid_response: '模型未返回有效的结构化结果',
    unsubstantiated_response: '模型结果无法与原文核对',
    upstream_401: '模型服务认证失败，请检查 API Key',
    upstream_403: '模型服务拒绝访问，请检查账户权限',
    upstream_404: '找不到模型或接口，请检查配置',
    upstream_429: '模型服务限流或额度不足',
  }
  return hints[fields.value?.extraction_warning] || '千问暂不可用'
})
const suggestedPriority = computed(() => fields.value?.suggested_priority || fields.value?.priority || 'normal')
const incidents = computed(() => review.value?.incidents || [])
const hasDraftText = computed(() => draft.value?.title?.trim().length >= 2 && draft.value?.summary?.trim().length >= 2)
const metrics = [
  { key: 'reports', label: '报修记录', note: '系统累计收录', icon: FileText, color: 'teal' },
  { key: 'open_work_orders', label: '待处理工单', note: '尚未完结', icon: Clock3, color: 'blue' },
  { key: 'high_priority', label: '高优先级报修', note: '高或紧急', icon: Gauge, color: 'amber' },
]
const locationFields = [
  { key: 'building', label: '楼栋', placeholder: '如：融云楼', max: 60 },
  { key: 'room', label: '房间', placeholder: '如：302', max: 32 },
  { key: 'floor', label: '楼层', placeholder: '如：3F', max: 20 },
  { key: 'area', label: '区域', placeholder: '如：后排', max: 60 },
]
const samples = [
  { label: '多故障教室', text: '学生反馈融云楼302电脑有几台主机按钮失灵 开不了机 然后后排灯泡不亮 投影机接触有问题' },
  { label: '饮水机不出水', text: '图书馆二楼东侧饮水机按了没反应，不能出水' },
  { label: '食堂漏水', text: '食堂一楼东侧水龙头一直滴水，地面有积水' },
]
const steps = computed(() => [
  { label: '填写描述', done: hasText.value, current: !hasText.value },
  { label: '核对结果', done: !!review.value, current: hasText.value && !review.value },
  { label: '生成草稿', done: !!draft.value, current: !!review.value && !draft.value },
  { label: '提交工单', done: false, current: !!draft.value },
])

async function refreshWorkspace() {
  loadingWorkspace.value = true
  workspaceError.value = ''
  try {
    const health = await api.health()
    databaseKnown.value = true
    dbConnected.value = health.database === 'connected'
    if (!dbConnected.value) {
      workspaceError.value = '数据库未连接。仍可识别和整理草稿，历史查找与保存需先连库。'
      return
    }
    const [counts, workOrders] = await Promise.all([api.summary(), api.workOrders({ status: statusFilter.value, priority: priorityFilter.value })])
    summary.value = counts
    orders.value = workOrders
  } catch (error) {
    dbConnected.value = false
    databaseKnown.value = true
    workspaceError.value = error.message === 'Failed to fetch' ? '无法连接后端服务，请确认项目已启动。' : error.message
  } finally {
    loadingWorkspace.value = false
  }
}

function receiveExtraction(next) {
  fields.value = next
  review.value = normalizeAnalysis(next)
  selectedPriority.value = suggestedPriority.value
  reviewEdited.value = false
}

async function analyze(mode) {
  if (!hasText.value || busy.value) return
  action.value = mode
  failure.value = ''
  notice.value = ''
  try {
    if (mode === 'extract') {
      const result = await api.extract(rawText.value.trim(), { use_model: modelOverride.value })
      invalidateDraft()
      clearMatches()
      receiveExtraction(result.fields)
    } else {
      similar.value = (await api.search(rawText.value.trim(), buildAnalysis(review.value))).items
      searched.value = true
      if (!similar.value.some((item) => item.id === selectedRelated.value)) selectedRelated.value = null
    }
  } catch (error) {
    failure.value = error.message
  } finally {
    action.value = ''
  }
}

function currentPayload() {
  return {
    text: rawText.value.trim(),
    related_report_id: selectedRelated.value,
    priority: selectedPriority.value || suggestedPriority.value,
    analysis: buildAnalysis(review.value),
  }
}

async function makeDraft() {
  if (!hasText.value || busy.value) return
  action.value = 'draft'
  failure.value = ''
  notice.value = ''
  try {
    if (!review.value) {
      action.value = 'prepare-draft'
      const result = await api.extract(rawText.value.trim(), { use_model: modelOverride.value })
      receiveExtraction(result.fields)
      action.value = 'draft'
    }
    const result = await api.draft({ ...currentPayload(), use_model: modelOverride.value })
    draft.value = result.draft
    draftInvalidated.value = false
  } catch (error) {
    failure.value = error.message
  } finally {
    action.value = ''
  }
}

async function saveWorkOrder() {
  if (!draft.value || !hasDraftText.value || busy.value) return
  action.value = 'save'
  failure.value = ''
  notice.value = ''
  try {
    const order = await api.saveCase({
      ...currentPayload(),
      title: draft.value.title,
      summary: draft.value.summary,
      generation_provider: generatedBy.value,
    })
    resetForm()
    statusFilter.value = ''
    priorityFilter.value = ''
    notice.value = `工单 WO-${String(order.id).padStart(6, '0')} 已保存。`
    activeView.value = 'orders'
    await refreshWorkspace()
    window.scrollTo(0, 0)
  } catch (error) {
    failure.value = error.message
  } finally {
    action.value = ''
  }
}

function clearMatches() {
  similar.value = []
  searched.value = false
  selectedRelated.value = null
}

function invalidateDraft() {
  if (draft.value) draftInvalidated.value = true
  draft.value = null
}

function clearResults() {
  fields.value = null
  review.value = null
  reviewEdited.value = false
  clearMatches()
  draft.value = null
  draftInvalidated.value = false
  selectedPriority.value = null
  failure.value = ''
  notice.value = ''
}

function resetForm() {
  rawText.value = ''
  clearResults()
}

watch(rawText, clearResults, { flush: 'sync' })
watch(selectedRelated, invalidateDraft, { flush: 'sync' })

function setPriority(value) {
  selectedPriority.value = value
  invalidateDraft()
}

function reviewChanged() {
  reviewEdited.value = true
  invalidateDraft()
  clearMatches()
}

function addIncident() {
  if (!review.value || incidents.value.length >= 12 || busy.value) return
  review.value.incidents.push(emptyIncident())
  reviewChanged()
  nextTick(() => document.getElementById(`fault-device-${incidents.value.length - 1}`)?.focus())
}

function removeIncident(index) {
  if (!review.value || busy.value) return
  review.value.incidents.splice(index, 1)
  reviewChanged()
}

async function advanceOrder(order, status) {
  statusChanging.value = order.id
  failure.value = ''
  notice.value = ''
  try {
    const updated = await api.updateWorkOrderStatus(order.id, status)
    notice.value = `工单已更新为“${workOrderStatusLabels[updated.status]}”。`
    await refreshWorkspace()
  } catch (error) {
    failure.value = error.message
  } finally {
    statusChanging.value = null
  }
}

async function openView(view) {
  activeView.value = view
  failure.value = ''
  notice.value = ''
  if (view === 'orders') await refreshWorkspace()
}

function home() {
  openView('triage')
  window.scrollTo(0, 0)
}

function formatTime(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }).format(new Date(value))
}

function sourceLabel(value) {
  if (value === 'template') return '本地模板'
  if (value === 'template_fallback') return '本地回退'
  return value || '—'
}

onMounted(refreshWorkspace)
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="topbar-inner">
        <a class="brand" href="#top" aria-label="校园报修工作台首页" @click.prevent="home">
          <span class="brand-mark"><Wrench :size="21" aria-hidden="true" /></span>
          <span class="brand-copy"><strong>校园报修工作台</strong><span>CAMPUS FACILITIES</span></span>
        </a>
        <nav class="primary-nav" aria-label="主导航">
          <button :class="['nav-item', { selected: activeView === 'triage' }]" :aria-current="activeView === 'triage' ? 'page' : undefined" @click="openView('triage')">
            <Sparkles :size="16" aria-hidden="true" /> 报修分诊
          </button>
          <button :class="['nav-item', { selected: activeView === 'orders' }]" :aria-current="activeView === 'orders' ? 'page' : undefined" @click="openView('orders')">
            <ClipboardList :size="16" aria-hidden="true" /> 工单列表
          </button>
        </nav>

        <div class="topbar-actions">
          <span :class="['connection', { offline: databaseKnown && !dbConnected, pending: !databaseKnown }]" role="status">
            <span class="connection-mark" aria-hidden="true"></span>
            {{ !databaseKnown ? '检查连接中' : dbConnected ? 'MySQL 已连接' : '存储未就绪' }}
          </span>
          <button class="icon-button refresh-button" :disabled="busy || loadingWorkspace" @click="refreshWorkspace" aria-label="刷新数据" title="刷新数据">
            <RefreshCw :size="16" :class="{ spinning: loadingWorkspace }" aria-hidden="true" />
          </button>
        </div>
      </div>
    </header>

    <main id="top" class="workspace">
      <section :class="['page-heading', { 'orders-heading': activeView === 'orders' }]">
        <div class="hero-copy">
          <span class="eyebrow"><span></span>{{ activeView === 'triage' ? '报修分诊' : '维修跟进' }}</span>
          <h1>{{ activeView === 'triage' ? '校园设施维修工作台' : '工单列表' }}</h1>
          <p>{{ activeView === 'triage' ? '用你的话描述故障。系统识别地点、拆分多个问题，由你核对后生成维修工单。' : '查看报修正文、追踪处理状态，并按优先级安排后续工作。' }}</p>
        </div>
        <div v-if="activeView === 'triage'" class="hero-visual" aria-hidden="true">
          <img src="./assets/campus-workspace.webp" alt="" width="960" height="414" decoding="async" />
        </div>
      </section>

      <section class="metrics" aria-label="当前数据">
        <div v-for="metric in metrics" :key="metric.key" class="metric">
          <span :class="['metric-icon', metric.color]"><component :is="metric.icon" :size="19" aria-hidden="true" /></span>
          <div class="metric-copy"><span>{{ metric.label }}</span><small>{{ metric.note }}</small></div>
          <strong>{{ loadingWorkspace || !dbConnected ? '—' : summary[metric.key] }}</strong>
        </div>
      </section>

      <div v-if="workspaceError" class="message warning-message" role="status"><Info :size="18" aria-hidden="true" /><span>{{ workspaceError }}</span></div>
      <div v-if="failure" class="message error-message" role="alert"><AlertTriangle :size="18" aria-hidden="true" /><span>{{ failure }}</span></div>
      <div v-if="notice" class="message success-message" role="status"><Check :size="18" aria-hidden="true" /><span>{{ notice }}</span></div>

      <template v-if="activeView === 'triage'">
        <ol class="steps" aria-label="分诊进度">
          <li v-for="(step, index) in steps" :key="step.label" :class="{ current: step.current, complete: step.done }" :aria-current="step.current ? 'step' : undefined">
            <span class="step-number"><Check v-if="step.done" :size="13" aria-hidden="true" /><template v-else>{{ String(index + 1).padStart(2, '0') }}</template></span>
            <span>{{ step.label }}</span>
            <ArrowRight v-if="index < 3" class="step-arrow" :size="14" aria-hidden="true" />
          </li>
        </ol>

        <div class="triage-grid">
            <section class="panel intake-panel" aria-labelledby="intake-title">
              <div class="panel-heading">
                <div class="panel-label">
                  <span class="panel-icon"><FileText :size="18" aria-hidden="true" /></span>
                  <div><h2 id="intake-title">报修描述</h2><p>楼栋和房间名可以直接输入，无需从列表中选择。</p></div>
                </div>
                <button class="icon-button" aria-label="清空报修描述" title="清空报修描述" :disabled="busy || !rawText" @click="resetForm">
                  <RotateCcw :size="16" aria-hidden="true" />
                </button>
              </div>
              <label class="visually-hidden" for="report-text">报修描述</label>
              <textarea id="report-text" v-model="rawText" :disabled="busy" maxlength="2000" placeholder="例如：融云楼 302 几台电脑主机开不了机，后排灯泡不亮，投影机接触有问题。"></textarea>
              <div class="input-footer">
                <span class="input-length">{{ rawText.length }} / 2000</span>
                <details class="sample-details">
                  <summary>试用示例 <ChevronDown :size="13" aria-hidden="true" /></summary>
                  <div class="sample-list" aria-label="示例报修">
                    <button v-for="sample in samples" :key="sample.label" class="text-button" :disabled="busy" @click="rawText = sample.text">{{ sample.label }}</button>
                  </div>
                </details>
              </div>
              <div class="action-row">
                <button class="button button-primary" aria-label="提取信息" :disabled="busy || !hasText" @click="analyze('extract')">
                  <LoaderCircle v-if="action === 'extract'" class="spinning" :size="17" aria-hidden="true" />
                  <Sparkles v-else :size="17" aria-hidden="true" />
                  {{ action === 'extract' ? '正在识别…' : '提取信息' }}
                </button>
                <button class="button button-secondary" aria-label="查找相似报修" :disabled="busy || !hasText || !dbConnected" @click="analyze('search')">
                  <LoaderCircle v-if="action === 'search'" class="spinning" :size="17" aria-hidden="true" />
                  <Search v-else :size="17" aria-hidden="true" />
                  {{ action === 'search' ? '正在检索…' : '查找相似报修' }}
                </button>
                <button class="button button-secondary" aria-label="生成工单草稿" :disabled="busy || !hasText" @click="makeDraft">
                  <LoaderCircle v-if="['draft', 'prepare-draft'].includes(action)" class="spinning" :size="17" aria-hidden="true" />
                  <ClipboardCheck v-else :size="17" aria-hidden="true" />
                  {{ action === 'prepare-draft' ? '先识别报修…' : action === 'draft' ? '正在生成…' : '生成工单草稿' }}
                </button>
              </div>
              <div class="privacy-setting">
                <label class="privacy-toggle" for="local-only">
                  <input id="local-only" v-model="localOnly" type="checkbox" role="switch" :disabled="busy" aria-describedby="processing-info" />
                  <span>仅本地处理</span>
                </label>
                <p id="processing-info" class="micro-note privacy-note" aria-live="polite">
                  <Info :size="14" aria-hidden="true" />
                  <span>
                    {{ localOnly ? '后续提取使用本地规则，草稿使用本地模板。' : '启用千问时，报修描述会提交给已配置的模型服务。请勿填写密码、学号或联系方式。' }}
                    <template v-if="review">切换仅影响后续操作。</template>
                  </span>
                </p>
              </div>
              <p v-if="reviewEdited" class="micro-note"><Info :size="14" aria-hidden="true" />重新提取会覆盖手动核对的字段。</p>
              <button v-if="review" class="mobile-jump text-button" type="button" @click="reviewTitle?.focus()">查看提取结果 <ArrowDown :size="14" aria-hidden="true" /></button>
            </section>

            <section class="panel extraction-panel" aria-labelledby="extract-title">
              <div class="panel-heading">
                <div class="panel-label">
                  <span class="panel-icon"><Sparkles :size="18" aria-hidden="true" /></span>
                  <div><h2 id="extract-title" ref="reviewTitle" tabindex="-1">提取结果</h2><p>核对地点与每条故障，所有结果都可手动修正。</p></div>
                </div>
                <span v-if="fields" :class="['chip', provider === 'rules_fallback' ? 'amber' : 'teal']">{{ providerLabels[provider] || '规则识别' }}</span>
              </div>
              <div v-if="!review" class="empty-state" aria-live="polite">
                <span class="empty-icon"><Sparkles :size="24" aria-hidden="true" /></span>
                <strong>{{ ['extract', 'prepare-draft'].includes(action) ? '正在理解报修描述' : '等待提取报修信息' }}</strong>
                <span>提取后可核对楼栋、房间和独立故障项。</span>
              </div>
              <template v-else>
                <p v-if="provider === 'rules_fallback'" class="micro-note fallback-note"><Info :size="15" aria-hidden="true" />{{ aiWarning }}。已改用本地规则，请核对遗漏信息。</p>
                <p v-if="fields?.location_conflicts?.length" class="micro-note fallback-note"><AlertTriangle :size="15" aria-hidden="true" />原文有多个可能地点，请核对。若是不同地点的故障，建议分别报修。</p>
                <div class="section-label"><MapPin :size="16" aria-hidden="true" /><h3>故障地点</h3></div>
                <div class="location-grid">
                  <label v-for="field in locationFields" :key="field.key" :for="`location-${field.key}`">
                    <span>{{ field.label }}</span>
                    <input :id="`location-${field.key}`" v-model="review[field.key]" :maxlength="field.max" :placeholder="field.placeholder" :disabled="busy" @input="reviewChanged" />
                  </label>
                </div>

                <div class="incident-heading">
                  <div class="section-label"><Wrench :size="16" aria-hidden="true" /><h3>故障明细</h3><span class="mini-count">{{ incidents.length }} 项</span></div>
                  <button class="text-button add-incident" type="button" :disabled="busy || incidents.length >= 12" @click="addIncident">
                    <Plus :size="15" aria-hidden="true" /> 添加故障
                  </button>
                </div>
                <p v-if="!incidents.length" class="review-note">未识别到明确故障，可以手动添加，或先在工单原文中保留待核实。</p>
                <p v-else-if="incidents.length >= 12" class="review-note">已达每张工单 12 项上限，请核对是否有遗漏；其余故障可另建工单。</p>
                <div v-for="(item, index) in incidents" :key="index" class="incident-card">
                  <div class="incident-top">
                    <span class="fault-index">{{ String(index + 1).padStart(2, '0') }}</span>
                    <strong>{{ item.device || '待核实设备' }}</strong>
                    <button class="icon-button remove-incident" type="button" :aria-label="`删除故障 ${index + 1}`" :disabled="busy" @click="removeIncident(index)">
                      <Trash2 :size="15" aria-hidden="true" />
                    </button>
                  </div>
                  <div class="fault-grid">
                    <label :for="`fault-device-${index}`"><span>设备</span><input :id="`fault-device-${index}`" v-model="item.device" placeholder="待核实" maxlength="60" :disabled="busy" @input="reviewChanged" /></label>
                    <label :for="`fault-issue-${index}`"><span>故障现象</span><input :id="`fault-issue-${index}`" v-model="item.issue" placeholder="待核实" maxlength="120" :disabled="busy" @input="reviewChanged" /></label>
                  </div>
                  <p v-if="item.evidence" class="evidence"><span>原文</span>{{ item.evidence }}</p>
                </div>

                <div class="priority-picker">
                  <div><label for="priority-select">最终优先级</label><p>系统建议：{{ priorityLabels[suggestedPriority] || '普通' }}</p></div>
                  <select id="priority-select" :value="selectedPriority || suggestedPriority" :disabled="busy" @change="setPriority($event.target.value)">
                    <option v-for="(label, value) in priorityLabels" :key="value" :value="value">{{ label }}</option>
                  </select>
                  <p v-if="selectedPriority === 'urgent'" class="urgent-guidance" role="alert">涉及人身或公共安全时，请立即联系值班人员。</p>
                </div>
                <div class="review-actions">
                  <button class="button button-secondary" :disabled="busy || !hasText" @click="makeDraft">
                    <Sparkles :size="16" aria-hidden="true" /> 用核对结果生成草稿
                  </button>
                  <button v-if="draft" class="text-button" @click="draftTitle?.focus()">查看草稿 <ArrowDown :size="14" aria-hidden="true" /></button>
                </div>
              </template>
            </section>

            <section class="panel results-panel" aria-labelledby="matches-title">
              <div class="panel-heading">
                <div class="panel-label">
                  <span class="panel-icon subdued"><Search :size="18" aria-hidden="true" /></span>
                  <div><h2 id="matches-title">相似报修</h2><p>按文本与地点、设备的相似度匹配历史记录，关联由你确认。</p></div>
                </div>
                <span v-if="searched" class="chip neutral">{{ similar.length }} 条候选</span>
              </div>
              <div v-if="!dbConnected" class="empty-state">
                <span class="empty-icon"><Search :size="23" aria-hidden="true" /></span>
                <strong>等待数据库连接</strong>
                <span>连库后才能查找历史报修。</span>
              </div>
              <div v-else-if="action === 'search'" class="empty-state" role="status">
                <span class="empty-icon"><LoaderCircle class="spinning" :size="23" aria-hidden="true" /></span>
                <strong>正在匹配报修记录</strong>
              </div>
              <div v-else-if="!similar.length" class="empty-state">
                <span class="empty-icon"><Search :size="23" aria-hidden="true" /></span>
                <strong>{{ searched ? '没有找到足够相似的报修' : '尚未查找历史记录' }}</strong>
                <span>{{ searched ? '无需关联，可以直接生成新工单。' : '如需确认是否已有同类工单，点击「查找相似报修」。' }}</span>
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
                    <span v-if="item.match_reasons?.length || item.matched_incident" class="reason-list">
                      <span v-if="item.matched_incident">匹配故障 {{ item.matched_incident }}</span>
                      <span v-for="reason in item.match_reasons" :key="reason">{{ reason }}</span>
                    </span>
                  </span>
                  <span class="match-score" :title="`相似度 ${Math.round(item.score * 100)}%`">{{ Math.round(item.score * 100) }}%</span>
                </label>
              </div>
            </section>

            <section class="panel draft-panel" aria-labelledby="draft-title">
              <div class="panel-heading">
                <div class="panel-label">
                  <span class="panel-icon"><FileCheck2 :size="18" aria-hidden="true" /></span>
                  <div><h2 id="draft-title" ref="draftTitle" tabindex="-1">工单草稿</h2><p>{{ draft ? '确认内容后保存为正式工单。' : '保留原文与待核实项，不猜测原因。' }}</p></div>
                </div>
                <span v-if="draft" :class="['chip', 'draft-source', generatedBy === 'template_fallback' ? 'amber' : 'teal']" :title="generatorLabel">{{ generatorLabel }}</span>
              </div>
              <div v-if="draft" class="draft-content">
                <label for="draft-title-input">工单标题</label>
                <input id="draft-title-input" v-model="draft.title" maxlength="160" :disabled="busy" />
                <label for="draft-summary-input">工单摘要</label>
                <textarea id="draft-summary-input" v-model="draft.summary" maxlength="12000" rows="9" :disabled="busy"></textarea>
                <p class="micro-note"><Info :size="14" aria-hidden="true" />故障清单以提取结果中的核对项为准；请在那里增删或修改。</p>
                <div class="draft-actions">
                  <button class="button button-primary" aria-label="保存草稿" :disabled="busy || !dbConnected || !hasDraftText" @click="saveWorkOrder">
                    <LoaderCircle v-if="action === 'save'" class="spinning" :size="17" aria-hidden="true" />
                    <Save v-else :size="17" aria-hidden="true" />
                    {{ action === 'save' ? '正在保存…' : '保存草稿' }}
                  </button>
                </div>
              </div>
              <div v-else class="empty-state compact" aria-live="polite">
                <span class="empty-icon"><FileText :size="21" aria-hidden="true" /></span>
                <strong>{{ ['draft', 'prepare-draft'].includes(action) ? '正在准备工单' : draftInvalidated ? '待重新生成' : '尚未生成草稿' }}</strong>
                <span>{{ draftInvalidated ? '提取结果、关联记录或优先级已变化。请按当前内容重新生成后保存。' : '核对故障后点击「生成工单草稿」。' }}</span>
              </div>
            </section>

        </div>
      </template>

      <section v-else class="panel orders-panel" aria-labelledby="orders-title">
        <div class="panel-heading">
          <div class="panel-label">
            <span class="panel-icon"><ClipboardList :size="19" aria-hidden="true" /></span>
            <div><h2 id="orders-title">已保存工单</h2><p>按优先级和处理状态跟进；每次状态变更都会保存。</p></div>
          </div>
          <span v-if="dbConnected" class="chip neutral">{{ orders.length }} 条</span>
        </div>
        <div class="order-filters">
          <label for="order-status-filter">处理状态
            <select id="order-status-filter" v-model="statusFilter">
              <option value="">全部状态</option>
              <option v-for="(label, value) in workOrderStatusLabels" :key="value" :value="value">{{ label }}</option>
            </select>
          </label>
          <label for="order-priority-filter">优先级
            <select id="order-priority-filter" v-model="priorityFilter">
              <option value="">全部级别</option>
              <option v-for="(label, value) in priorityLabels" :key="value" :value="value">{{ label }}</option>
            </select>
          </label>
          <button class="button button-secondary" :disabled="loadingWorkspace || !dbConnected" @click="refreshWorkspace">应用筛选</button>
          <button class="button button-quiet" :disabled="loadingWorkspace || !dbConnected" @click="statusFilter = ''; priorityFilter = ''; refreshWorkspace()">清除</button>
        </div>
        <div v-if="loadingWorkspace || !dbConnected || !orders.length" class="empty-state">
          <span class="empty-icon"><ClipboardList :size="22" aria-hidden="true" /></span>
          <strong>{{ loadingWorkspace ? '正在读取工单' : !dbConnected ? '等待数据库连接' : '没有符合条件的工单' }}</strong>
          <span v-if="dbConnected && !loadingWorkspace">在报修分诊页生成新工单，或清除筛选。</span>
        </div>
        <div v-else class="table-wrap" tabindex="0" aria-label="已保存工单列表，可横向滚动">
          <table role="table">
            <thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">工单与报修内容</th><th role="columnheader" scope="col">优先级</th><th role="columnheader" scope="col">处理状态</th><th role="columnheader" scope="col">生成方式</th><th role="columnheader" scope="col">创建时间</th><th role="columnheader" scope="col">操作</th></tr></thead>
            <tbody role="rowgroup">
              <tr role="row" v-for="order in orders" :key="order.id">
                <td role="cell">
                  <span class="order-code">WO-{{ String(order.id).padStart(6, '0') }}</span>
                  <strong>{{ order.title }}</strong>
                  <details class="work-order-detail">
                    <summary>查看正式工单正文 <ArrowUpRight :size="13" aria-hidden="true" /></summary>
                    <pre>{{ order.summary }}</pre>
                  </details>
                </td>
                <td role="cell"><span class="cell-label">优先级</span><span :class="['priority-badge', `priority-${order.priority}`]">{{ priorityLabels[order.priority] || order.priority }}</span></td>
                <td role="cell"><span class="cell-label">处理状态</span><span :class="['status-badge', `status-${order.status}`]">{{ workOrderStatusLabels[order.status] || order.status }}</span></td>
                <td role="cell" class="source-cell"><span class="cell-label">生成方式</span>{{ sourceLabel(order.generation_provider) }}</td>
                <td role="cell" class="num"><span class="cell-label">创建时间</span>{{ formatTime(order.created_at) }}</td>
                <td role="cell" v-if="allowedNextStatuses(order.status).length"><div class="order-actions"><button v-for="next in allowedNextStatuses(order.status)" :key="next" class="text-button" :disabled="statusChanging !== null" @click="advanceOrder(order, next)">{{ nextStatusLabels[next] }}</button></div></td>
                <td role="cell" v-else></td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </main>
    <footer class="app-footer">
      <span><Building2 :size="15" aria-hidden="true" /> 校园设施报修管理</span>
      <span>自动识别仅供参考，处理前请核对现场情况</span>
      <span v-if="activeView === 'triage'" class="photo-credit">
        校园配图 <a href="http://www.cfec.edu.cn/articles/91394312999513089.html" target="_blank" rel="noopener noreferrer">重庆财经学院官网 · 融艺楼</a> · 已裁剪和压缩
      </span>
    </footer>
  </div>
</template>
