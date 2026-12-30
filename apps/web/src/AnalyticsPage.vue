<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, apiText, newKey, fen } from './api'

const props = defineProps<{ token: string; canManage: boolean }>()
const loading = ref(false), error = ref(''), notice = ref('')

const METRICS: { key: string; label: string; money?: boolean }[] = [
  { key: 'ordersCount', label: '订单数' },
  { key: 'paidFen', label: '实收', money: true },
  { key: 'refundedFen', label: '实退', money: true },
  { key: 'netFen', label: '净额', money: true },
  { key: 'appointmentsTotal', label: '预约总数' },
  { key: 'appointmentsScheduled', label: '待服务预约' },
  { key: 'appointmentsArrived', label: '已到店' },
  { key: 'appointmentsInService', label: '服务中' },
  { key: 'appointmentsCompleted', label: '已完成预约' },
  { key: 'appointmentsCancelled', label: '已取消' },
  { key: 'customersTotal', label: '顾客总数' },
  { key: 'customersOk', label: '正常顾客' },
  { key: 'customersWatch', label: '关注顾客' },
  { key: 'customersRisk', label: '风险顾客' },
  { key: 'customersChurn', label: '流失顾客' },
  { key: 'customersNone', label: '无到店顾客' },
  { key: 'contentsTotal', label: '内容总数' },
  { key: 'contentsDraft', label: '草稿内容' },
  { key: 'contentsApproved', label: '已通过内容' },
  { key: 'contentsArchived', label: '已归档内容' },
  { key: 'publishRecordsTotal', label: '发布记录' },
  { key: 'workflowRunsTotal', label: '工作流运行' },
]
const MONEY_KEYS = new Set(METRICS.filter(m => m.money).map(m => m.key))
function formatMetric(key: string, value: any) {
  return MONEY_KEYS.has(key) ? '¥' + fen(value) : String(value ?? 0)
}
function metricLabel(key: string) {
  return METRICS.find(m => m.key === key)?.label || key
}

const from = ref(''), to = ref('')
const overview = ref<any>(null), trends = ref<any>(null), dashboards = ref<any[]>([])
const selectedDash = ref<any>(null)
const newDash = ref({ name: '经营看板', cards: ['ordersCount', 'paidFen', 'refundedFen', 'netFen'] as string[] })
const exportText = ref(''), exportBytes = ref(0), exportBusy = ref(false)

const maxPaid = computed(() => Math.max(1, ...((trends.value?.daily || []).map((d: any) => Number(d.paidFen || 0)))))
const barHeight = (d: any) => Math.max(3, Math.round((Number(d.paidFen || 0) / maxPaid.value) * 90)) + 'px'

function rangeQuery() {
  const parts: string[] = []
  if (from.value) parts.push('from=' + encodeURIComponent(from.value))
  if (to.value) parts.push('to=' + encodeURIComponent(to.value))
  return parts.length ? '?' + parts.join('&') : ''
}

async function act(fn: () => Promise<void>) {
  error.value = ''; notice.value = ''; loading.value = true
  try { await fn() } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

async function load() {
  loading.value = true; error.value = ''
  try {
    const q = rangeQuery()
    const [o, t, d] = await Promise.all([
      api(props.token, '/analytics/overview' + q),
      api(props.token, '/analytics/trends' + q),
      api(props.token, '/dashboards'),
    ])
    overview.value = o; trends.value = t; dashboards.value = d
    if (selectedDash.value) selectedDash.value = d.find((x: any) => x.id === selectedDash.value.id) || null
  } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

function resetRange() { from.value = ''; to.value = ''; load() }

async function exportCsv() {
  exportBusy.value = true; error.value = ''; notice.value = ''
  try {
    const body: any = {}
    if (from.value) body.from = from.value
    if (to.value) body.to = to.value
    const r = await apiText(props.token, '/analytics/export', body)
    exportText.value = r.text
    exportBytes.value = new Blob([r.text]).size
    notice.value = 'CSV 文本已生成（仅响应返回，不落盘、不外发）；可点击「下载 CSV」保存到本机。'
  } catch (e: any) { error.value = e.message } finally { exportBusy.value = false }
}

function downloadCsv() {
  if (!exportText.value) return
  const blob = new Blob([exportText.value], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = 'qiyu-analytics.csv'; document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1500)
}

function toggleCard(key: string) {
  const list = newDash.value.cards
  const i = list.indexOf(key)
  if (i >= 0) list.splice(i, 1)
  else if (list.length < 12) list.push(key)
}

async function createDash() { await act(async () => {
  const cards = newDash.value.cards.map((metric: string) => ({ metric }))
  const d = await api(props.token, '/dashboards', { name: newDash.value.name, cards, requestKey: newKey('db') })
  notice.value = '看板草稿已创建：' + d.id + '（可再发布为已发布版本）'
  await load()
  selectedDash.value = dashboards.value.find((x: any) => x.id === d.id) || d
}) }

async function publishDash(d: any) { await act(async () => {
  const r = await api(props.token, `/dashboards/${d.id}/publish`, { note: '发布当前看板' })
  notice.value = '看板已发布 v' + r.version + '（保留当前发布快照）'
  await load()
  selectedDash.value = dashboards.value.find((x: any) => x.id === d.id) || r
}) }

function selectDash(d: any) { selectedDash.value = d }

onMounted(load)
</script>

<template>
  <section class="analytics-page">
    <div class="page-heading">
      <span class="eyebrow">P6 · 经营分析与看板</span>
      <h1>经营分析</h1>
      <p>只读聚合本店真实事实：金额只取账本实收与实退、不读预约预估；区间按上海日分组，最长 90 天；看板可配置并发布快照；CSV 导出仅响应返回。</p>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>

    <div class="panel range-bar">
      <label>开始日期<input v-model="from" type="date"></label>
      <label>结束日期<input v-model="to" type="date"></label>
      <div class="range-actions">
        <button :disabled="loading" @click="load">查询区间</button>
        <button class="secondary" type="button" :disabled="loading" @click="resetRange">最近 30 天</button>
      </div>
      <span class="subtle">{{ overview?.from || '—' }} → {{ overview?.to || '—' }}（上海日 · 闭区间 · 缺省最近 30 天 · 最多 90 天）</span>
    </div>

    <div class="metric-grid">
      <article class="metric-card panel"><span class="metric-heading">订单数</span><strong>{{ overview?.metrics?.ordersCount ?? 0 }}<small>单</small></strong><span class="subtle">区间内账本订单</span></article>
      <article class="metric-card panel"><span class="metric-heading">实收</span><strong>¥{{ fen(overview?.metrics?.paidFen) }}</strong><span class="subtle">真实收款登记</span></article>
      <article class="metric-card panel"><span class="metric-heading">实退</span><strong>¥{{ fen(overview?.metrics?.refundedFen) }}</strong><span class="subtle">区间内退款登记</span></article>
      <article class="metric-card panel"><span class="metric-heading">净额</span><strong>¥{{ fen(overview?.metrics?.netFen) }}</strong><span class="subtle">实收 - 实退</span></article>
    </div>

    <div class="two-col">
      <div class="panel block">
        <div class="panel-title"><h2>全部指标</h2><span class="subtle">区间 {{ overview?.from }} → {{ overview?.to }}</span><button class="text-button" :disabled="loading" @click="load">刷新</button></div>
        <div class="metric-table">
          <div v-for="m in METRICS" :key="m.key" class="metric-row">
            <span>{{ m.label }}</span>
            <b>{{ formatMetric(m.key, overview?.metrics?.[m.key]) }}</b>
          </div>
        </div>
      </div>
      <div class="panel block">
        <div class="panel-title"><h2>区间趋势</h2><span class="subtle">共 {{ trends?.days || 0 }} 天</span></div>
        <div class="bars">
          <div v-for="d in trends?.daily || []" :key="d.date" :title="d.date + ' 实收 ¥' + fen(d.paidFen) + ' / 净额 ¥' + fen(d.netFen)">
            <b>{{ fen(d.paidFen) }}</b>
            <i :style="{ height: barHeight(d) }"></i>
            <small>{{ d.date.slice(5) }}</small>
          </div>
        </div>
        <div class="totals">
          <span>订单 <b>{{ trends?.totals?.ordersCount ?? 0 }}</b></span>
          <span>实收 <b>¥{{ fen(trends?.totals?.paidFen) }}</b></span>
          <span>实退 <b>¥{{ fen(trends?.totals?.refundedFen) }}</b></span>
          <span>净额 <b>¥{{ fen(trends?.totals?.netFen) }}</b></span>
          <span>预约 <b>{{ trends?.totals?.appointmentsTotal ?? 0 }}</b></span>
          <span>已完成 <b>{{ trends?.totals?.appointmentsCompleted ?? 0 }}</b></span>
        </div>
      </div>
    </div>

    <div class="panel block">
      <div class="panel-title"><h2>每日明细</h2><span class="subtle">缺失日补零；导出与此表同源</span></div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>日期</th><th>订单</th><th>实收</th><th>实退</th><th>净额</th><th>预约</th><th>已完成</th></tr></thead>
          <tbody>
            <tr v-for="d in trends?.daily || []" :key="d.date">
              <td>{{ d.date }}</td><td>{{ d.ordersCount }}</td><td>¥{{ fen(d.paidFen) }}</td><td>¥{{ fen(d.refundedFen) }}</td><td>¥{{ fen(d.netFen) }}</td><td>{{ d.appointmentsTotal }}</td><td>{{ d.appointmentsCompleted }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="panel block">
      <div class="panel-title"><h2>看板配置</h2><span class="subtle">{{ canManage ? '店长可创建与发布看板；前台只读' : '当前身份只读' }}</span></div>
      <template v-if="canManage">
        <label>看板名称<input v-model="newDash.name" maxlength="80"></label>
        <p class="subtle" style="margin-bottom:6px">选择指标卡片（1–12 张，不重复）：</p>
        <div class="chip-row">
          <button v-for="m in METRICS" :key="m.key" type="button" class="chip-btn" :class="{ on: newDash.cards.includes(m.key) }" :disabled="loading" @click="toggleCard(m.key)">{{ m.label }}</button>
        </div>
        <button :disabled="loading || !newDash.name.trim() || !newDash.cards.length" @click="createDash">保存看板草稿</button>
      </template>
      <div class="table-wrap" style="margin-top:12px">
        <table>
          <thead><tr><th>编号</th><th>名称</th><th>卡片</th><th>状态</th><th>版本</th><th>已发布版本</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="d in dashboards" :key="d.id" :class="{ selected: selectedDash && selectedDash.id === d.id }" @click="selectDash(d)">
              <td><code>{{ d.id }}</code></td>
              <td><b>{{ d.name }}</b></td>
              <td><small>{{ (d.cards || []).map((c: any) => c.title || metricLabel(c.metric)).join('、') }}</small></td>
              <td><span class="status-tag">{{ d.status }}</span></td>
              <td>{{ d.version }}</td>
              <td>{{ d.published ? 'v' + d.publishedVersion : '—' }}</td>
              <td>
                <button v-if="canManage" class="secondary" type="button" :disabled="loading" @click.stop="publishDash(d)">发布当前看板</button>
                <span v-else class="subtle">只读</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="!dashboards.length" class="subtle">还没有看板。</p>
      <div v-if="selectedDash" class="dash-preview">
        <h3>{{ selectedDash.name }} · {{ selectedDash.status }} v{{ selectedDash.version }}{{ selectedDash.published ? ' · 已发布 v' + selectedDash.publishedVersion : '' }}</h3>
        <div class="metric-grid inner">
          <article v-for="c in selectedDash.cards || []" :key="c.metric" class="metric-card panel">
            <span class="metric-heading">{{ c.title || metricLabel(c.metric) }}</span>
            <strong>{{ formatMetric(c.metric, overview?.metrics?.[c.metric]) }}</strong>
            <span class="subtle">{{ c.metric }}</span>
          </article>
        </div>
      </div>
    </div>

    <div class="panel block">
      <div class="panel-title"><h2>CSV 导出</h2><span class="subtle">UTF-8 BOM · 指标行 + 每日趋势行 · 不落盘、不外发</span></div>
      <div class="button-row">
        <button :disabled="exportBusy || loading" @click="exportCsv">{{ exportBusy ? '生成中…' : '生成 CSV 文本' }}</button>
        <button class="secondary" type="button" :disabled="!exportText" @click="downloadCsv">下载 CSV</button>
      </div>
      <p v-if="exportText" class="subtle">{{ exportBytes }} 字节 · 预览（前 1200 字）：</p>
      <pre v-if="exportText" class="csv-preview">{{ exportText.slice(0, 1200) }}</pre>
    </div>
  </section>
</template>

<style scoped>
.analytics-page{display:grid;gap:16px}.block{padding:18px}.range-bar{display:flex;flex-wrap:wrap;align-items:end;gap:12px;padding:14px 18px}.range-bar label{margin-bottom:0;min-width:150px}.range-actions{display:flex;gap:8px}.two-col{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr);gap:16px}.metric-grid.inner{grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px;margin-top:10px}.metric-grid.inner .metric-card{padding:12px;gap:6px}.metric-grid.inner strong{font-size:19px}.metric-table{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px 18px}.metric-row{display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid #f5eeea;font-size:13px}.metric-row b{color:#A8434F}.bars{display:flex;align-items:flex-end;gap:3px;height:150px;overflow-x:auto;padding-top:6px}.bars>div{display:flex;flex-direction:column;align-items:center;justify-content:flex-end;min-width:16px;flex:1;gap:2px}.bars b{font-size:8px;font-weight:400;color:var(--color-muted);white-space:nowrap}.bars i{display:block;width:10px;max-width:100%;border-radius:3px 3px 0 0;background:linear-gradient(#E3A0A8,#C25B6B)}.bars small{font-size:8px;color:var(--color-muted);white-space:nowrap;transform:rotate(-35deg);transform-origin:center;margin-bottom:6px}.totals{display:flex;flex-wrap:wrap;gap:8px 18px;margin-top:12px;font-size:12px;color:#7a6a64}.totals b{color:#A8434F}.table-wrap{overflow-x:auto;max-height:360px;overflow-y:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:8px 7px;border-bottom:1px solid #f0e9e5;white-space:nowrap}th{color:var(--color-muted);font-size:12px;font-weight:600;position:sticky;top:0;background:#fff}code{font-size:12px;color:#A8434F;background:#FBF0EE;padding:1px 5px;border-radius:5px;overflow-wrap:anywhere}tbody tr{cursor:pointer}tbody tr.selected{background:#FBF3EF}.chip-row{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}.chip-btn{background:#FBF3EF;color:#8a5a4e;border:1px solid #ead8d2;border-radius:999px;padding:6px 10px;font-size:12px}.chip-btn.on{background:#C25B6B;color:#fff;border-color:var(--color-cta)}.button-row{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px}.dash-preview{margin-top:14px;padding-top:12px;border-top:1px dashed #ead8d2}.dash-preview h3{font-size:14px;margin-bottom:6px}.csv-preview{background:#FBF7F3;border:1px solid #f0e9e5;border-radius:10px;padding:12px;font-size:11px;line-height:1.7;max-height:260px;overflow:auto;white-space:pre-wrap;word-break:break-all;margin:0}@media(max-width:950px){.two-col{grid-template-columns:1fr}.metric-table{grid-template-columns:1fr}}
</style>
