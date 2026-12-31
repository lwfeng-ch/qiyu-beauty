<script setup lang="ts">
import { ref, computed, nextTick, onMounted, watch } from 'vue'
import { api, newKey, fen } from './api'
import StatusDistribution from './StatusDistribution.vue'
import UiIcon from './UiIcon.vue'

const props = defineProps<{ token: string; canWrite: boolean }>()
type Flow = { id: string; orderId: string; appointmentId?: string; amountFen: number; time: string
  kind: 'payment' | 'refund'; voucher?: string; reason?: string; paymentId?: string }
type Shift = { day: string; start: string; end: string; snapshot: string; paidFen: number; refundedFen: number
  netFen: number; rows: Flow[]; history: { id: string; name: string; current: boolean }[] }
type Owner = { id: string; name: string }
type Issue = { id: string; category: string; status: 'open' | 'assigned' | 'closed'; version: number
  flowId?: string; orderId?: string; remainingGapFen?: number
  label?: string; voucher?: string; amountFen?: number; paymentId?: string; statementFen?: number; ledgerFen?: number
  history: { actor: string; owner?: Owner; action: string; note: string; at: string }[] }
type Check = { id: string; sourceName: string; owners: Owner[]; issues: Issue[]; entries?: Flow[]
  paidFen?: number; refundedFen?: number; actualPaidFen?: number; actualRefundedFen?: number
  statementTotalFen?: number; ledgerTotalFen?: number }
const orderLabel: Record<string, string> = { unpaid:'待收款', partial_paid:'部分收款', paid:'已收款',
  partial_refund:'部分退款', refunded:'已退款', redeemed:'已核销', returned:'已退次', waived:'已免单' }
const issueLabel = { open:'待指派', assigned:'待复核', closed:'已结案' }
const day = ref(''), start = ref('00:00'), end = ref('24:00')
const shift = ref<Shift>(), check = ref<Check>(), editing = ref<Issue>(), checkEl = ref<HTMLElement>()
const countedPaid = ref(''), countedRefunded = ref(''), owner = ref(''), comment = ref(''), search = ref('')
const filtered = computed(() => orders.value.filter(order =>
  [order.id, order.serviceName, order.appointmentId].join(' ').toLowerCase().includes(search.value.trim().toLowerCase())))
const changed = computed(() => day.value !== shift.value?.day || start.value !== shift.value?.start || end.value !== shift.value?.end)
const current = computed(() => shift.value?.history.find(row => row.current))
const lineAmounts = ref<Record<string, string>>({})
const validCounts = computed(() => [countedPaid.value, countedRefunded.value, ...Object.values(lineAmounts.value).filter(Boolean)]
  .every(n => /^\d{1,10}(\.\d{1,2})?$/.test(n)))
function cents(value: string) {
  const [integer, fraction = ''] = value.split('.')
  return Number(integer) * 100 + Number(fraction.padEnd(2, '0'))
}
const query = () => new URLSearchParams({ ...(day.value ? { day: day.value } : {}), start: start.value, end: end.value })
let closeKey = ''

async function readShift() {
  const data: Shift = await api(props.token, '/ledger/shifts?' + query())
  shift.value = data
  day.value = data.day
  countedPaid.value = countedRefunded.value = ''
  lineAmounts.value = {}
  closeKey = newKey('shift')
}
async function showCheck(data: Check) {
  check.value = data
  editing.value = undefined
  comment.value = owner.value = ''
  await nextTick()
  checkEl.value?.scrollIntoView({ block: 'nearest' })
}
async function viewCheck(id: string) {
  await act(async () => showCheck(await api(props.token, '/ledger/checks/' + encodeURIComponent(id))))
}
async function saveShift() {
  if (!shift.value || changed.value || !validCounts.value || loading.value) return
  const { day, start, end, snapshot } = shift.value
  const paidFen = cents(countedPaid.value), refundedFen = cents(countedRefunded.value)
  const lines = shift.value.rows.flatMap(row => {
    const input = lineAmounts.value[row.kind + row.id]
    return input ? [{ id: row.id, kind: row.kind, countedFen: cents(input) }] : []
  })
  if (!window.confirm(day + ' ' + start + '–' + end + '，确认实际收款 ¥' + fen(paidFen) + '、实际退款 ¥' + fen(refundedFen) + '？')) return
  await act(async () => {
    const result = await api(props.token, '/ledger/shifts',
      { day, start, end, snapshot, paidFen, refundedFen, lines, requestKey: closeKey, confirmed: true })
    await showCheck(result)
    await readShift()
  })
}
function editIssue(issue: Issue) {
  editing.value = issue
  owner.value = comment.value = ''
}
async function handleIssue(action: 'assign' | 'close') {
  if (!check.value || !editing.value || !comment.value.trim() || loading.value) return
  const { id: issueId, version } = editing.value
  const target = check.value.owners.find(x => x.id === owner.value)
  if (action === 'assign' && !target) return
  if (!window.confirm(action === 'close' ? '确定已核实原因并结案？' : '确认指派给' + target?.name + '？')) return
  const path = '/ledger/checks/' + encodeURIComponent(check.value.id) + '/issues'
  await act(async () => {
    const updated = await api(props.token, path, { issueId, version, action, confirmed: true,
      note: comment.value.trim(), owner: action === 'assign' ? owner.value : undefined })
    await showCheck(updated)
  })
}
const loading = ref(false), error = ref(''), notice = ref('')
const ws = ref<any>(null), orders = ref<any[]>([]), summary = ref<any>(null), recs = ref<any[]>([])
const orderGroups = computed(() => {
  const counts = summary.value?.statusCounts ?? {}
  return [
    { label: '已收款', count: counts.paid ?? 0, color: '#387b68' },
    { label: '待收或部分收款', count: (counts.unpaid ?? 0) + (counts.partial_paid ?? 0), color: '#cf9d60' },
    { label: '已核销或免单', count: (counts.redeemed ?? 0) + (counts.waived ?? 0), color: '#9d869b' },
    { label: '退款或退次', count: (counts.refunded ?? 0) + (counts.partial_refund ?? 0) + (counts.returned ?? 0), color: '#923b51' },
  ]
})
const flows = computed(() => {
  const current = shift.value
  if (!current) return []
  const max = Math.max(current.paidFen, current.refundedFen, 1)
  return [
    { label: '实收', value: current.paidFen, width: current.paidFen * 100 / max },
    { label: '实退', value: current.refundedFen, width: current.refundedFen * 100 / max },
  ]
})
const selected = ref<any>(null)
const customerId = ref(''), serviceId = ref(''), orderNote = ref('')
const payAmount = ref(''), payChannel = ref('cash'), payVoucher = ref(''), payNote = ref('')
const refundAmount = ref(''), refundReason = ref(''), refundNote = ref('')
watch(search,()=>{ selected.value=null })
watch(()=>selected.value?.id,()=>{
  payAmount.value=payVoucher.value=payNote.value=''
  refundAmount.value=refundReason.value=refundNote.value=''
})
const recSource = ref('收银机 CSV'), recCsv = ref('voucher,amountFen,channel\n'), recResult = ref<any>(null)

async function load() {
  loading.value = true; error.value = ''
  try {
    const [w, o, s, r] = await Promise.all([
      api(props.token, '/workspace'), api(props.token, '/ledger/orders'),
      api(props.token, '/ledger/summary'), api(props.token, '/ledger/reconciliations'),
    ])
    ws.value = w; orders.value = o; summary.value = s; recs.value = r
    if (!customerId.value) customerId.value = w.options?.customers?.[0]?.id || ''
    if (!serviceId.value) serviceId.value = w.options?.services?.[0]?.id || ''
    if (selected.value) selected.value = o.find((x: any) => x.id === selected.value.id) || null
    await readShift()
  } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

async function act(fn: () => Promise<void>) {
  error.value = ''; notice.value = ''; loading.value = true
  try { await fn() } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

async function createOrder() { await act(async () => {
  const o = await api(props.token, '/ledger/orders', { serviceId: serviceId.value, customer: customerId.value || null, note: orderNote.value, requestKey: newKey('ledger') })
  notice.value = '订单已登记：' + o.id; orderNote.value = ''; selected.value = o; await load()
}) }

async function pay() { if (!selected.value) return; await act(async () => {
  await api(props.token, `/ledger/orders/${selected.value.id}/payments`, { amountFen: Number(payAmount.value), channel: payChannel.value || null, voucher: payVoucher.value || null, note: payNote.value, requestKey: newKey('pay') })
  notice.value = '收款已登记'; payAmount.value = ''; payVoucher.value = ''; await load()
}) }

async function refund() { if (!selected.value) return; await act(async () => {
  await api(props.token, `/ledger/orders/${selected.value.id}/refunds`, { amountFen: Number(refundAmount.value), reason: refundReason.value, note: refundNote.value, requestKey: newKey('refund') })
  notice.value = '退款已登记'; refundAmount.value = ''; refundReason.value = ''; await load()
}) }

async function importReconciliation() { await act(async () => {
  recResult.value = await api(props.token, '/ledger/reconciliations/import', { sourceName: recSource.value, csvText: recCsv.value, requestKey: newKey('rec') })
  notice.value = '对账导入完成：匹配 ' + (recResult.value.matched?.length || 0) + ' 条，差异 ' + (recResult.value.mismatched?.length || 0) + ' 条，账本缺失 ' + (recResult.value.missingInLedger?.length || 0) + ' 条'
  await load()
  await viewCheck(recResult.value.id)
}) }

onMounted(load)
</script>

<template>
  <section class="ledger-page">
    <div class="ledger-heading">
      <h1>交易账本与对账</h1>
      <p>预约订单请到「完工结算」核对。这里可登记独立订单、核对班次和收银账单。</p>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>

    <div v-if="summary" class="balances">
      <article class="balance">
        <span><UiIcon name="chart" :size="18"/>本店累计净额</span>
        <strong>¥{{ fen(summary.netFen) }}</strong>
        <div><span>累计实收<b>¥{{ fen(summary.paidFen) }}</b></span><span>累计实退<b>¥{{ fen(summary.refundedFen) }}</b></span></div>
      </article>
      <article class="panel order-status">
        <StatusDistribution label="订单总数" :items="orderGroups"/>
      </article>
    </div>

    <div class="panel block shift">
      <div class="panel-title"><h2>日结与班次核对</h2><span class="subtle">上海时间 · 截止时刻不计入本班</span>
        <span v-if="shift && !changed" class="shift-status" :class="{ checked: current }">{{ current ? '已核对' : '待核对' }}</span>
      </div>
      <form class="inline-form" @submit.prevent="act(readShift)">
        <label>营业日<input type="date" v-model="day" required></label>
        <label>开始时间<input type="time" v-model="start" required></label>
        <label>截止时间<input v-model="end" placeholder="全天填 24:00" pattern="([01][0-9]|2[0-3]):[0-5][0-9]|24:00" required></label>
        <button :disabled="loading">查询班次</button>
      </form>
      <p v-if="changed && shift" class="subtle">日期或时段已修改，查询后再核对。</p>
      <template v-else-if="shift">
        <div class="shift-data">
          <div><span>本班净收</span><strong>¥{{ fen(shift.netFen) }}</strong></div>
          <div class="flow-chart">
            <div v-for="flow in flows" :key="flow.label">
              <span>{{ flow.label }}</span>
              <div class="flow-track"><i :style="{ width: flow.width + '%' }"></i></div>
              <b>¥{{ fen(flow.value) }}</b>
            </div>
          </div>
        </div>
        <details>
          <summary>查看收退款流水 · {{ shift.rows.length }} 笔</summary>
          <article v-for="row in shift.rows" :key="row.kind + row.id">
            <b>{{ row.time.slice(11,19) }} · {{ row.kind === 'refund' ? '退款' : '收款' }} ¥{{ fen(row.amountFen) }}</b>
            <p>{{ row.orderId }} · {{ row.id }} {{ row.appointmentId }}</p>
            <p class="subtle">{{ row.paymentId }} {{ row.reason || row.voucher }}</p>
            <label v-if="canWrite && !current">该笔线下金额（元）<input v-model="lineAmounts[row.kind + row.id]" inputmode="decimal" placeholder="有差异时填写，缺失填 0"></label>
          </article>
        </details>
        <form v-if="canWrite && !current" class="inline-form count-form" @submit.prevent="saveShift">
          <label>线下实收（元）<input v-model="countedPaid" inputmode="decimal" required></label>
          <label>线下实退（元）<input v-model="countedRefunded" inputmode="decimal" required></label>
          <p v-if="validCounts" class="subtle">实收差 ¥{{ fen(cents(countedPaid) - shift.paidFen) }}<br>实退差 ¥{{ fen(cents(countedRefunded) - shift.refundedFen) }}</p>
          <button :disabled="loading || !validCounts">核对并保存</button>
        </form>
        <p v-if="shift.history.length" class="subtle">当日核对记录</p>
        <button v-for="h in shift.history" :key="h.id" class="text-button" :disabled="loading" @click="viewCheck(h.id)">{{ h.name }} · {{ h.current ? '当前明细已核对' : '查看历史' }}</button>
      </template>
    </div>

    <div v-if="check" ref="checkEl" class="panel block shift">
      <div class="panel-title"><h2>差异处理 · {{ check.sourceName }}</h2><button class="text-button" :disabled="loading" @click="viewCheck(check.id)">刷新</button></div>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <template v-if="check.entries">
        <p>账本收 ¥{{ fen(check.paidFen) }}、退 ¥{{ fen(check.refundedFen) }}。线下收 ¥{{ fen(check.actualPaidFen) }}、退 ¥{{ fen(check.actualRefundedFen) }}。</p>
        <details><summary>核对时的明细 · {{ check.entries.length }} 笔</summary>
          <article v-for="e in check.entries" :key="e.kind + e.id">{{ e.time.slice(11,19) }} · {{ e.kind === 'refund' ? '退款' : '收款' }} ¥{{ fen(e.amountFen) }} · {{ e.id }} · {{ e.orderId }} {{ e.reason || e.voucher }}</article>
        </details>
      </template>
      <p v-else>账单 ¥{{ fen(check.statementTotalFen) }} · 账本有凭证收款 ¥{{ fen(check.ledgerTotalFen) }}</p>
      <p class="subtle">{{ check.issues.length ? '差异处理保留记录，结案不变动收付款。' : '本次核对没有差异。' }}</p>
      <article v-for="issue in check.issues" :key="issue.id">
        <b>{{ issue.category }} · {{ issue.label || issue.voucher }} · {{ issueLabel[issue.status] }}</b>
        <p v-if="issue.flowId" class="subtle">流水 {{ issue.flowId }} · 订单 {{ issue.orderId }}</p>
        <p v-if="issue.remainingGapFen != null">未定位差额 ¥{{ fen(issue.remainingGapFen) }}</p>
        <p v-if="issue.ledgerFen != null">账本 ¥{{ fen(issue.ledgerFen) }} · 线下 ¥{{ fen(issue.statementFen) }}</p>
        <p v-if="issue.amountFen">金额 ¥{{ fen(issue.amountFen) }}</p>
        <p v-if="issue.paymentId" class="subtle">关联收款 {{ issue.paymentId }}</p>
        <p v-for="(h, i) in issue.history" :key="i" class="subtle">{{ h.at.slice(0,16).replace('T', ' ') }} · {{ h.actor }} {{ h.owner ? '指派给' + h.owner.name : '复核结案' }} · {{ h.note }}</p>
        <template v-if="canWrite && issue.status !== 'closed'">
          <button v-if="editing?.id !== issue.id" class="text-button" @click="editIssue(issue)" :disabled="loading">处理差异</button>
          <div v-else class="inline-form">
            <label>负责人<select v-model="owner"><option value="">指派时选择</option><option v-for="p in check.owners" :key="p.id" :value="p.id">{{ p.name }}</option></select></label>
            <label>说明或复核结果<input v-model="comment" maxlength="300"></label>
            <button class="secondary" :disabled="loading || !comment.trim() || !owner" @click="handleIssue('assign')">指派</button>
            <button v-if="issue.status === 'assigned'" :disabled="loading || !comment.trim()" @click="handleIssue('close')">复核结案</button>
          </div>
        </template>
      </article>
    </div>

    <div class="panel block">
      <div class="panel-title"><h2>订单与收退款</h2><button class="text-button" :disabled="loading" @click="load">刷新</button></div>
      <div v-if="canWrite" class="inline-form">
        <label>顾客<select v-model="customerId"><option value="">不指定顾客</option><option v-for="c in ws?.options?.customers || []" :key="c.id" :value="c.id">{{ c.name }}</option></select></label>
        <label>服务项目<select v-model="serviceId"><option v-for="s in ws?.options?.services || []" :key="s.id" :value="s.id">{{ s.name }} · ¥{{ fen(s.priceFen) }}</option></select></label>
        <label>备注<input v-model="orderNote" maxlength="300" placeholder="例如：到店消费"></label>
        <button :disabled="loading || !serviceId" @click="createOrder">登记独立订单</button>
      </div>
      <label>查最近 200 笔订单<input v-model="search" type="search" placeholder="预约号、订单号或项目"></label>
      <div class="table-wrap"><table>
        <thead><tr><th>订单号 / 预约号</th><th>项目</th><th>标价</th><th>实收</th><th>实退</th><th>净额</th><th>状态</th></tr></thead>
        <tbody><tr v-for="o in filtered" :key="o.id" :class="{selected: selected?.id === o.id}" @click="selected = o">
          <td><code>{{ o.id }}</code><p>{{ o.appointmentId || '独立订单' }}</p></td><td>{{ o.serviceName || '—' }}</td><td>¥{{ fen(o.amountFen) }}</td><td>¥{{ fen(o.paidFen) }}</td><td>¥{{ fen(o.refundedFen) }}</td><td>¥{{ fen(o.netFen) }}</td>
          <td><span class="status-tag" :data-status="o.status">{{ orderLabel[o.status] }}</span></td>
        </tr></tbody>
      </table></div>
      <p v-if="!filtered.length" class="subtle">暂无匹配的订单。</p>
    </div>

    <p v-if="selected?.appointmentId" class="panel block">关联预约 {{ selected.appointmentId }}。请在完工结算中查看收据、退款或退次。</p>
    <div v-else-if="selected" class="two-col">
      <div class="panel block">
        <div class="panel-title"><h2>收款登记</h2><span class="subtle">{{ selected.id }}</span></div>
        <p class="subtle">可收余额 ¥{{ fen((selected.amountFen || 0) - (selected.paidFen || 0)) }}</p>
        <template v-if="canWrite">
          <label>收款金额（分）<input v-model="payAmount" type="number" min="1"></label>
          <label>渠道<select v-model="payChannel"><option value="cash">现金</option><option value="wechat">微信</option><option value="alipay">支付宝</option><option value="card">银行卡</option></select></label>
          <label>凭证号<input v-model="payVoucher" maxlength="64" placeholder="同店凭证号不可重复"></label>
          <label>备注<input v-model="payNote" maxlength="300"></label>
          <button :disabled="loading || !Number(payAmount)" @click="pay">登记收款</button>
        </template>
        <p v-else class="subtle">当前身份只有查看权限，不能登记收款。</p>
      </div>
      <div class="panel block">
        <div class="panel-title"><h2>退款登记</h2><span class="subtle">退款不超过实收</span></div>
        <p class="subtle">可退余额 ¥{{ fen((selected.paidFen || 0) - (selected.refundedFen || 0)) }}</p>
        <template v-if="canWrite">
          <label>退款金额（分）<input v-model="refundAmount" type="number" min="1"></label>
          <label>退款原因<input v-model="refundReason" maxlength="300" placeholder="必填"></label>
          <label>备注<input v-model="refundNote" maxlength="300"></label>
          <button :disabled="loading || !Number(refundAmount) || !refundReason.trim()" @click="refund">登记退款</button>
        </template>
      </div>
    </div>

    <div class="panel block">
      <div class="panel-title"><h2>收银对账</h2><span class="subtle">CSV 需含 voucher / amountFen 两列</span></div>
      <p class="subtle">按本店全部有凭证的收款逐笔比对。按日或班次的退款请在上方日结中核对。</p>
      <div v-if="canWrite" class="recon-form">
        <label>来源名称<input v-model="recSource" maxlength="80"></label>
        <label>对账 CSV<textarea v-model="recCsv" rows="6" spellcheck="false" style="font-family:monospace"></textarea></label>
        <button :disabled="loading || !recCsv.trim()" @click="importReconciliation">导入并核对</button>
      </div>
      <p v-if="recResult" class="result-note">共 {{ recResult.rows }} 行 / 唯一凭证 {{ recResult.uniqueVouchers }} 个 · 匹配 {{ recResult.matched?.length || 0 }} · 差异 {{ recResult.mismatched?.length || 0 }} · 重复凭证 {{ (recResult.duplicates || []).join('、') || '无' }}</p>
      <div class="table-wrap"><table>
        <thead><tr><th>记录号</th><th>来源</th><th>行数</th><th>匹配</th><th>差异</th><th>账本缺失</th><th>对账缺失</th><th>创建时间</th></tr></thead>
        <tbody><tr v-for="r in recs" :key="r.id">
          <td><button class="text-button" :disabled="loading" @click="viewCheck(r.id)">查看差异</button><br><code>{{ r.id }}</code></td><td>{{ r.sourceName }}</td><td>{{ r.rows }}</td><td>{{ r.matched?.length || 0 }}</td><td>{{ r.mismatched?.length || 0 }}</td><td>{{ r.missingInLedger?.length || 0 }}</td><td>{{ r.missingInStatement?.length || 0 }}</td><td>{{ (r.createdAt || '').slice(0, 19).replace('T', ' ') }}</td>
        </tr></tbody>
      </table></div>
    </div>
  </section>
</template>

<style scoped>
.ledger-page { display:grid; grid-template-columns:minmax(0,1fr); gap:18px; container:ledger / inline-size; font-variant-numeric:tabular-nums }
.ledger-page,.ledger-page :is(.panel,label,.table-wrap,form,.inline-form) { min-width:0; overflow-wrap:anywhere }
.ledger-page .panel { padding:clamp(16px,2.3cqw,26px); border-radius:16px }
.ledger-heading p { color:var(--color-muted); font-size:13px; margin-top:4px }
.ledger-page .panel-title { flex-wrap:wrap }
.ledger-page .panel-title h2 { font-size:17px; flex-shrink:1 }
.ledger-page .text-button { font-size:13px; color:var(--color-cta); white-space:normal; text-align:left }
.balances,.two-col { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:18px }
.balance { padding:clamp(20px,2.5cqw,30px); border-radius:16px; background:radial-gradient(ellipse at 95% 130%,#8d4560,transparent 75%),#352330; color:#f4e6ec; display:grid; align-content:space-between; gap:12px; overflow-wrap:anywhere }
.balance>span { display:flex; gap:9px; align-items:center }
.balance strong { font:600 clamp(30px,3.7cqw,43px)/1.2 var(--qiyu-font-num); color:#fff; letter-spacing:-.02em }
.balance>div { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); border-top:1px solid #ffffff29; padding-top:13px; font-size:13px }
.balance b { display:block; color:#fff; font:550 20px/1.55 var(--qiyu-font-num) }
.order-status { display:flex; align-items:center }
.shift { display:grid; gap:16px; grid-template-columns:minmax(0,1fr) }
.shift .panel-title { margin-bottom:0 }
.shift-status,.ledger-page .status-tag { font-size:12px; background:#fcf3e7; color:#845226; padding:5px 10px; border-radius:8px }
.shift-status { margin-left:auto }
.shift-status.checked,.status-tag[data-status=paid],.status-tag[data-status=redeemed] { background:#edf6f1; color:#286854 }
.shift-data { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,2fr); align-items:center; padding:17px 20px; gap:18px; border-radius:13px; background:#f7f7f9; font-size:13px; color:var(--color-muted) }
.shift-data strong { display:block; color:#352330; font:600 25px/1.5 var(--qiyu-font-num) }
.flow-chart { display:grid; gap:10px }
.flow-chart>div { display:grid; grid-template-columns:auto minmax(0,1fr) minmax(60px,18%); gap:12px; align-items:center }
.flow-chart b { color:#352330; text-align:right }
.flow-track { background:#eae8ec; border-radius:8px; height:8px }
.flow-track i { display:block; background:#387b68; border-radius:inherit; height:100% }
.flow-chart>div+div i { background:#923b51 }
.shift .text-button { justify-self:start }
.shift summary { cursor:pointer; color:var(--color-cta); font-weight:550; padding:4px 0 }
.shift article { padding:13px 0; border-top:1px solid var(--color-border) }
.shift p { line-height:1.7 }
.shift article .inline-form { margin:10px 0 0 }
.inline-form { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)) auto; gap:12px; align-items:end; margin-bottom:14px }
.shift .inline-form { margin-bottom:0 }
.inline-form label { margin-bottom:0 }
.inline-form button { min-height:45px }
.count-form { border-top:1px solid #ecebf0; padding-top:16px }
.count-form button { grid-column:-2 }
.recon-form { display:grid; grid-template-columns:minmax(0,1fr); gap:10px; margin:16px 0 }
.recon-form button { justify-self:start }
.table-wrap { overflow:auto; max-height:420px }
table { width:100%; border-collapse:collapse; font-size:13px }
th,td { text-align:left; padding:12px 10px; border-bottom:1px solid #eeedf1; vertical-align:top; white-space:nowrap }
th { color:var(--color-muted); font-size:12px; font-weight:550; position:sticky; top:0; background:#f7f7f9 }
code { font-size:12px; color:#923b51 }
tbody tr { cursor:pointer }
tbody tr.selected,tbody tr:hover { background:#faf3f5 }
@container ledger (max-width:810px) {
  .inline-form { grid-template-columns:repeat(2,minmax(0,1fr)) }
  .balances,.two-col { grid-template-columns:minmax(0,1fr) }
}
@container ledger (max-width:540px) {
  .shift-data,.inline-form { grid-template-columns:minmax(0,1fr) }
  .shift-data { padding:14px; gap:10px }
  .shift-data strong { display:inline-block; margin-left:10px }
  .shift-status { margin-left:0 }
  .count-form { grid-template-columns:repeat(2,minmax(0,1fr)) }
  .count-form button { grid-column:1/-1 }
  .count-form p { grid-column:1/-1 }
}
</style>
