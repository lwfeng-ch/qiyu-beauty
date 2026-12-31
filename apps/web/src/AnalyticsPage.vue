<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, apiText, newKey, fen } from './api'
import StatusDistribution from './StatusDistribution.vue'
import UiIcon from './UiIcon.vue'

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
type DailyKey = 'netFen' | 'paidFen' | 'refundedFen' | 'ordersCount' | 'appointmentsTotal' | 'appointmentsCompleted'
type Daily = { date: string } & Record<DailyKey, number>
const overview = ref<{ from: string; to: string; metrics: Record<string, number> }>()
const trends = ref<{ days: number; daily: Daily[]; totals: Record<DailyKey, number> }>()
const dashboards = ref<any[]>([])
const selectedDash = ref<any>(null)
const newDash = ref({ name: '经营看板', cards: ['ordersCount', 'paidFen', 'refundedFen', 'netFen'] as string[] })
const exportText = ref(''), exportBytes = ref(0), exportBusy = ref(false)

const appointmentStatus = computed(() => {
  const m = overview.value?.metrics
  return [
    { label: '已完成', count: m?.appointmentsCompleted ?? 0, color: '#387b68' },
    { label: '服务中', count: m?.appointmentsInService ?? 0, color: '#8c3850' },
    { label: '已到店', count: m?.appointmentsArrived ?? 0, color: '#cf8995' },
    { label: '待服务', count: m?.appointmentsScheduled ?? 0, color: '#cf9d60' },
    { label: '已取消', count: m?.appointmentsCancelled ?? 0, color: '#cac8d1' },
  ]
})
const dailyKeys: DailyKey[] = ['netFen', 'paidFen', 'refundedFen', 'ordersCount', 'appointmentsTotal', 'appointmentsCompleted']
const series = ref<DailyKey>('netFen')
const cursor = ref(0)
const plot = computed(() => {
  const days = trends.value?.daily ?? []
  const values = days.map(day => day[series.value])
  const min = Math.min(...values, 0), max = Math.max(...values, 0)
  const raw = Math.max((max - min) / 4, 1)
  const unit = 10 ** Math.floor(Math.log10(raw))
  const step = Math.ceil(raw / unit) * unit
  const floor = Math.floor(min / step) * step
  const ceiling = max === min ? step : Math.ceil(max / step) * step
  const height = ceiling - floor || 1
  const y = (value: number) => (ceiling - value) / height * 100
  const ticks = Array.from({ length: (ceiling - floor) / step + 1 }, (_, i) => ceiling - i * step)
  const points = days.map((day, i) => ({
    date: day.date, value: values[i], x: days.length === 1 ? 50 : i * 100 / (days.length - 1), y: y(values[i]),
  }))
  const tickCount = Math.min(points.length, 5)
  const dates = Array.from({ length: tickCount }, (_, i) => points[Math.round(i * (points.length - 1) / Math.max(1, tickCount - 1))])
  const line = points.map(p => p.x + ',' + p.y).join(' ')
  return { points, dates, line, zero: y(0), flat: min === 0 && max === 0, ticks: ticks.map(value => ({ value, y: y(value) })) }
})
const point = computed(() => plot.value.points[cursor.value])
function readPoint(event: PointerEvent) {
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect()
  const position = Math.max(0, Math.min(1, (event.clientX - box.left) / box.width))
  cursor.value = Math.round(position * (plot.value.points.length - 1))
}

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
    cursor.value = Math.max(0, t.daily.length - 1)
    from.value = o.from; to.value = o.to
    exportText.value = ''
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
    notice.value = '报表已生成，可下载到本机。'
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
  notice.value = '已保存「' + newDash.value.name + '」草稿，可在下方预览并发布。'
  await load()
  selectedDash.value = dashboards.value.find((x: any) => x.id === d.id) || d
}) }

async function publishDash(d: any) { await act(async () => {
  const r = await api(props.token, `/dashboards/${d.id}/publish`, { note: '发布当前看板' })
  notice.value = '看板已发布，当前为第 ' + r.version + ' 版。'
  await load()
  selectedDash.value = dashboards.value.find((x: any) => x.id === d.id) || r
}) }

function selectDash(d: any) { selectedDash.value = d }

onMounted(load)
</script>

<template>
  <section class="analytics-page">
    <header class="analytics-head">
      <div>
        <h1>经营分析</h1>
        <p>本店收支与预约表现 · 按上海时间统计，最长 90 天</p>
      </div>
      <form class="range-bar" @submit.prevent="load">
        <label>开始日期<input v-model="from" type="date" :disabled="loading"></label>
        <label>结束日期<input v-model="to" type="date" :disabled="loading"></label>
        <button :disabled="loading">查询区间</button>
        <button class="secondary" type="button" :disabled="loading" @click="resetRange">最近 30 天</button>
      </form>
    </header>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>
    <p v-if="loading && !overview" role="status">正在读取门店经营数据…</p>

    <template v-if="overview && trends">
      <div class="stats">
        <article class="panel lead">
          <span><UiIcon name="chart" :size="17"/>区间净额</span>
          <strong>¥{{ fen(overview.metrics.netFen) }}</strong>
          <small>{{ overview.from }} 至 {{ overview.to }}</small>
        </article>
        <article v-for="key in ['paidFen', 'refundedFen', 'ordersCount']" :key="key" class="panel">
          <span><UiIcon :name="key === 'ordersCount' ? 'bag' : 'arrow'" :class="{ reverse: key === 'refundedFen' }" :size="17"/>{{ metricLabel(key) }}</span>
          <strong>{{ formatMetric(key, overview.metrics[key]) }}</strong>
          <small>{{ key === 'ordersCount' ? '区间内新建订单' : key === 'paidFen' ? '按收款日期统计' : '按退款日期统计' }}</small>
        </article>
      </div>

      <div class="two-col">
        <article class="panel trend-panel">
          <div class="panel-title">
            <h2>每日趋势</h2>
            <span class="subtle">{{ trends.days }} 天</span>
            <select v-model="series" aria-label="趋势指标">
              <option v-for="key in dailyKeys" :key="key" :value="key">{{ metricLabel(key) }}</option>
            </select>
          </div>
          <div v-if="point" class="reading">
            <time>{{ point.date }}</time><strong>{{ formatMetric(series, point.value) }}</strong>
            <span>合计 {{ formatMetric(series, trends.totals[series]) }}</span>
          </div>
          <div v-if="point" class="plot">
            <div v-for="tick in plot.ticks" :key="tick.value" class="grid-line" :style="{ top: tick.y + '%' }">
              <span>{{ formatMetric(series, tick.value) }}</span>
            </div>
            <svg v-if="plot.points.length > 1" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              <defs>
                <linearGradient id="analytics-fill" x1="0" y1="0" x2="0" y2="1">
                  <stop stop-color="#ab4561" stop-opacity=".25"/>
                  <stop offset="1" stop-color="#ab4561" stop-opacity=".03"/>
                </linearGradient>
              </defs>
              <polygon :points="'0,' + plot.zero + ' ' + plot.line + ' 100,' + plot.zero" fill="url(#analytics-fill)"/>
              <polyline :points="plot.line" stroke="#923b51" stroke-width="2.5" vector-effect="non-scaling-stroke" stroke-linejoin="round" fill="none"/>
            </svg>
            <span v-if="plot.flat" class="flat">所选日期内{{ metricLabel(series) }}均为 0</span>
            <div class="marker" :style="{ left: point.x + '%' }"><i :style="{ top: point.y + '%' }"></i></div>
            <time v-for="tick in plot.dates" :key="tick.date" :style="{ left: tick.x + '%' }">{{ tick.date.slice(5).replace('-', '/') }}</time>
            <input v-model.number="cursor" type="range" min="0" :max="plot.points.length - 1" aria-label="选择趋势日期"
              :aria-valuetext="point.date + ' ' + metricLabel(series) + formatMetric(series, point.value)" @pointermove="readPoint">
          </div>
        </article>
        <article class="panel booking-panel">
          <div class="panel-title"><h2>预约分布</h2><span class="subtle">按预约开始日</span></div>
          <StatusDistribution label="预约总数" :items="appointmentStatus"/>
        </article>
      </div>

      <article class="panel">
        <div class="panel-title"><h2>全部指标</h2><button class="text-button" :disabled="loading" @click="load">刷新</button></div>
        <div class="metric-table">
          <section v-for="group in [
            { title: '区间交易', items: METRICS.slice(0,4) },
            { title: '区间预约', items: METRICS.slice(4,10) },
            { title: '当前顾客', items: METRICS.slice(10,16) },
            { title: '内容与发布', items: METRICS.slice(16) },
          ]" :key="group.title">
            <h3>{{ group.title }}</h3>
            <div v-for="m in group.items" :key="m.key" class="metric-row">
              <span>{{ m.key === 'workflowRunsTotal' ? '区间工作流运行' : m.label }}</span>
              <b>{{ formatMetric(m.key, overview.metrics[m.key]) }}</b>
            </div>
          </section>
        </div>
      </article>
    </template>

    <div class="panel block">
      <div class="panel-title"><h2>每日明细</h2><span class="subtle">无记录的日期显示为 0</span></div>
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
      <div class="panel-title"><h2>看板配置</h2><span class="subtle">{{ canManage ? '保存草稿后可预览并发布' : '当前身份只读' }}</span></div>
      <template v-if="canManage">
        <label>看板名称<input v-model="newDash.name" maxlength="80"></label>
        <p class="subtle">选择指标，已选 {{ newDash.cards.length }} / 12 项</p>
        <div class="chip-row">
          <button v-for="m in METRICS" :key="m.key" type="button" class="chip-btn" :aria-pressed="newDash.cards.includes(m.key)" :disabled="loading || (newDash.cards.length >= 12 && !newDash.cards.includes(m.key))" @click="toggleCard(m.key)">{{ m.label }}</button>
        </div>
        <button :disabled="loading || !newDash.name.trim() || !newDash.cards.length" @click="createDash">保存看板草稿</button>
      </template>
      <div class="table-wrap" style="margin-top:12px">
        <table>
          <thead><tr><th>编号</th><th>名称</th><th>卡片</th><th>状态</th><th>版本</th><th>已发布版本</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="d in dashboards" :key="d.id" :class="{ selected: selectedDash && selectedDash.id === d.id }" @click="selectDash(d)">
              <td><code>{{ d.id }}</code></td>
              <td><button class="text-button" @click.stop="selectDash(d)">{{ d.name }}</button></td>
              <td><small>{{ (d.cards || []).map((c: any) => c.title || metricLabel(c.metric)).join('、') }}</small></td>
              <td><span class="status-tag">{{ d.status === 'published' ? '已发布' : '草稿' }}</span></td>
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
        <h3>{{ selectedDash.name }} · {{ selectedDash.status === 'published' ? '已发布' : '草稿' }} · 第 {{ selectedDash.version }} 版</h3>
        <div class="metric-grid inner">
          <article v-for="c in selectedDash.cards || []" :key="c.metric" class="metric-card panel">
            <span class="metric-heading">{{ c.title || metricLabel(c.metric) }}</span>
            <strong>{{ formatMetric(c.metric, overview?.metrics?.[c.metric]) }}</strong>
          </article>
        </div>
      </div>
    </div>

    <div class="panel block">
      <div class="panel-title"><h2>CSV 导出</h2><span class="subtle">包含所选日期的经营指标和每日明细</span></div>
      <div class="button-row">
        <button :disabled="exportBusy || loading" @click="exportCsv">{{ exportBusy ? '生成中…' : '生成报表' }}</button>
        <button class="secondary" type="button" :disabled="!exportText" @click="downloadCsv">下载 CSV</button>
      </div>
      <p v-if="exportText" class="subtle">{{ exportBytes }} 字节 · 预览（前 1200 字）：</p>
      <pre v-if="exportText" class="csv-preview">{{ exportText.slice(0, 1200) }}</pre>
    </div>
  </section>
</template>

<style scoped>
.analytics-page { display:grid; grid-template-columns:minmax(0,1fr); gap:18px; min-width:0; container:analytics / inline-size; font-variant-numeric:tabular-nums }
.analytics-page :is(.panel, label, section, form, .table-wrap) { min-width:0; overflow-wrap:anywhere }
.analytics-page .panel { padding:clamp(16px,2cqw,24px); border-radius:16px }
.analytics-page .panel-title { flex-wrap:wrap; gap:10px }
.analytics-page .panel-title h2 { font-size:17px }
.analytics-head,.range-bar,.reading,.chip-row,.button-row { display:flex; flex-wrap:wrap; gap:10px; align-items:center }
.analytics-head { justify-content:space-between; gap:16px }
.analytics-head p { color:var(--color-muted); margin-top:4px; font-size:13px }
.range-bar { align-items:end }
.range-bar label { margin:0; font-size:12px; gap:5px; color:var(--color-muted) }
.range-bar :is(input,button) { min-height:40px; padding:8px 13px; font-size:13px }
.range-bar input { color:var(--color-text) }
.stats,.metric-table { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:16px }
.stats article { display:grid; gap:8px; color:var(--color-muted); font-size:14px }
.stats article span { display:flex; align-items:center; gap:8px }
.stats svg { color:#923b51 }
.reverse { transform:rotate(180deg) }
.stats strong { font:600 clamp(24px,2.6cqw,32px)/1.3 var(--qiyu-font-num); color:#352330; letter-spacing:-.02em }
.stats .lead { background:radial-gradient(ellipse at 85% 135%,#8a4560,transparent 75%),#352330; border:0; color:#fbeef2 }
.stats .lead :is(svg,strong,small) { color:inherit }
.two-col { display:grid; grid-template-columns:minmax(0,1.7fr) minmax(330px,1fr); gap:18px }
.trend-panel select { width:auto; margin-left:auto; padding:7px 12px; font-size:13px; color:#6f3043 }
.trend-panel .panel-title { margin-bottom:10px }
.reading { font-size:13px; color:var(--color-muted) }
.reading strong { color:#923b51; font:600 20px/1.4 var(--qiyu-font-num) }
.reading span { margin-left:auto }
.plot { position:relative; height:166px; margin:26px 16px 32px 65px; color:#716973; font-size:12px }
.plot svg,.plot input,.flat { position:absolute; inset:0; width:100%; height:100%; padding:0; margin:0 }
.plot input { opacity:0; cursor:crosshair; touch-action:pan-y }
.plot:focus-within { outline:2px solid #953e56; outline-offset:6px }
.flat { display:grid; place-items:center }
.grid-line { position:absolute; width:100%; border-top:1px dashed #e6e5ea }
.grid-line span,.plot time { position:absolute; white-space:nowrap }
.grid-line span { right:calc(100% + 9px); transform:translateY(-50%) }
.plot time { top:calc(100% + 11px); transform:translateX(-50%) }
.marker { position:absolute; top:0; height:100%; border-left:1px dashed #c695a5 }
.marker i { position:absolute; width:10px; height:10px; transform:translate(-55%,-50%); border:2px solid #fff; border-radius:50%; background:#923b51; box-shadow:0 0 0 4px #923b5118 }
.booking-panel { display:flex; flex-direction:column }
.metric-table section { padding:14px 16px; background:#f8f8fa; border-radius:12px }
.metric-table h3 { margin-bottom:10px; font-size:14px }
.metric-row { display:flex; justify-content:space-between; padding:6px 0; gap:8px; font-size:13px; color:var(--color-muted) }
.metric-row b { color:#352330 }
.metric-grid.inner { grid-template-columns:repeat(auto-fill,minmax(min(170px,100%),1fr)); gap:10px; margin:12px 0 0 }
.metric-grid.inner .metric-card { padding:12px; gap:6px }
.metric-grid.inner strong { font-size:19px }
.table-wrap { overflow:auto; max-height:360px; max-width:100% }
table { width:100%; border-collapse:collapse; font-size:13px }
th,td { text-align:left; padding:11px 10px; border-bottom:1px solid #eeeef2; white-space:nowrap }
th { color:var(--color-muted); font-size:12px; font-weight:550; position:sticky; top:0; background:#f8f8fa }
code { font-size:12px; color:#923b51 }
tbody tr.selected,tbody tr:hover { background:#faf3f5 }
.chip-row { margin:12px 0 18px; gap:8px }
.chip-btn { background:#f8f8fa; color:#534751; border:1px solid #e6e5ea; padding:7px 12px; font-size:13px }
.chip-btn[aria-pressed=true] { background:#f9edf1; color:#87374b; border-color:#dcb9c5 }
.analytics-page .text-button { font-size:13px; color:#923b51 }
.dash-preview { margin-top:16px; padding-top:16px; border-top:1px solid #e6e5ea }
.csv-preview { background:#f7f7f9; border-radius:10px; padding:12px; font-size:12px; line-height:1.7; max-height:260px; overflow:auto; white-space:pre-wrap; word-break:break-all }
@container analytics (max-width:805px) {
  .two-col { grid-template-columns:minmax(0,1fr) }
  .stats,.metric-table { grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px }
  .range-bar { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); width:100% }
  .range-bar input { padding-inline:7px }
  .stats .panel { padding:14px; gap:5px }
  .stats small { font-size:12px }
  .stats strong { font-size:22px }
  .metric-table section { padding:12px }
  .metric-row { font-size:12px }
}
@container analytics (max-width:450px) {
  .plot { margin-left:52px; height:140px; font-size:11px }
  .plot time:nth-of-type(2),.plot time:nth-of-type(4):not(:last-of-type) { display:none }
  .plot time:last-of-type { display:block }
  .reading { gap:6px; font-size:12px }
  .reading strong { font-size:17px }
  .stats .lead small { font-size:11px }
}
</style>
