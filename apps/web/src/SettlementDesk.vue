<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, fen, newKey } from './api'
import StatusDistribution from './StatusDistribution.vue'
import UiIcon from './UiIcon.vue'

type Action = 'cash' | 'pass' | 'waiver' | 'refund' | 'return'
type Usage = { cardId: string; before: number; after: number; validThrough: string; at?: string; reason?: string }
type Change = { id: string; amountFen: number; at: string; voucher?: string; reason?: string }
type Item = {
  appointmentId: string; serviceName: string; customerName?: string; staffName?: string
  completedAt: string; version: number; status: string; priceFen: number; currentPriceFen?: number
  plannedCardId?: string; cards?: { id: string; remaining: number; validThrough: string }[]
  paidFen: number; refundedFen: number; netFen: number; reason?: string; currentAtSettlementFen?: number
  method?: Action; orderId?: string; settledAt?: string; payments?: Change[]; refunds?: Change[]
  usage?: Usage; restoration?: Usage
}
type Review = { reviewId: string; expires: string; item: Item; usage?: Usage
  input: { action: Action; amountFen: number; reason?: string; voucher?: string } }
const props = defineProps<{ token: string; role?: string }>()
const labels: Record<string, string> = {
  pending: '待结算', settled: '已交接', paid: '已收款', redeemed: '已核销', waived: '已免单',
  refunded: '已退款', partial_refund: '部分退款', returned: '已退次',
  cash: '现金收款', pass: '次卡核销', waiver: '免单', refund: '登记退款', return: '退回原卡',
}
const me = ref<{ role: string; roleCode: string; permissions: string[] }>()
const manager = computed(() => me.value?.role === 'manager')
const staff = computed(() => me.value?.role === 'staff')
const canWrite = computed(() => manager.value && me.value?.roleCode === 'store_manager' &&
  me.value.permissions.includes('ledger.write'))
const rows = ref<Item[]>([]), selected = ref<Item>(), review = ref<Review>()
const term = ref(''), filter = ref<'all' | 'pending' | 'done'>('all')
const visible = computed(() => rows.value.filter(x => (
  filter.value === 'all' || (filter.value === 'pending') === (x.status === 'pending')
) && [x.appointmentId, x.customerName, x.serviceName, x.orderId].join(' ').toLowerCase().includes(term.value.trim().toLowerCase())))
const pending = computed(() => rows.value.filter(x => x.status === 'pending').length)
const distribution = computed(() => {
  const waiting = { label: '待结算', count: pending.value, color: '#cf9d60' }
  if (staff.value) return [
    waiting, { label: '已交接', count: rows.value.length - pending.value, color: '#387b68' },
  ]
  const count = (...states: string[]) => rows.value.filter(row => states.includes(row.status)).length
  return [
    waiting,
    { label: '已收款', count: count('paid'), color: '#387b68' },
    { label: '核销或免单', count: count('redeemed', 'waived'), color: '#9d869b' },
    { label: '退款或退次', count: count('partial_refund', 'refunded', 'returned'), color: '#923b51' },
  ]
})
const busy = ref(false), error = ref(''), message = ref('')
const action = ref<Action>(), cardId = ref(''), voucher = ref(''), reason = ref(''), refund = ref('')
const needReason = computed(() => action.value === 'cash' ? !!selected.value?.plannedCardId : action.value !== 'pass')
const refundFen = computed(() => {
  const [units, cents = ''] = refund.value.split('.')
  return /^\d{1,7}(\.\d{1,2})?$/.test(refund.value) ? Number(units) * 100 + Number(cents.padEnd(2, '0')) : 0
})
const invalid = computed(() => (needReason.value && !reason.value.trim()) ||
  (action.value === 'refund' && (!refundFen.value || refundFen.value > (selected.value?.netFen || 0))) ||
  (action.value === 'pass' && !cardId.value))
const stamp = (value?: string) => value?.slice(0, 16).replace('T', ' ') || '—'
const failure = (e: unknown) => e instanceof Error ? e.message : '请求未完成，请刷新后再试'
let key = ''

function choose(item?: Item) {
  selected.value = item
  review.value = undefined
  action.value = undefined
  cardId.value = item?.cards?.[0]?.id || ''
  reason.value = voucher.value = error.value = message.value = ''
  refund.value = fen(item?.netFen)
}

async function load() {
  const token = props.token
  busy.value = true
  choose()
  rows.value = []
  me.value = undefined
  try {
    const [user, list] = await Promise.all([api(token, '/me'), api(token, '/settlements')])
    if (token !== props.token) return
    me.value = user
    rows.value = list.items
    choose(visible.value[0])
  } catch (e) { if (token === props.token) error.value = failure(e) }
  finally { if (token === props.token) busy.value = false }
}
watch(() => props.token, () => { filter.value = 'all'; term.value = ''; void load() }, { immediate: true })
watch([term, filter], () => choose(visible.value[0]), { flush: 'sync' })

async function check() {
  const item = selected.value, token = props.token
  if (!item || busy.value || !action.value || invalid.value) return
  busy.value = true
  error.value = ''
  try {
    const data = await api(token, '/settlements/' + encodeURIComponent(item.appointmentId) + '/review', {
      version: item.version, priceFen: item.priceFen, action: action.value,
      amountFen: action.value === 'cash' ? item.priceFen : action.value === 'refund' ? refundFen.value : 0,
      cardId: action.value === 'pass' ? cardId.value : undefined,
      reason: needReason.value ? reason.value.trim() : undefined,
      voucher: action.value === 'cash' ? voucher.value.trim() || undefined : undefined,
    })
    if (token !== props.token) return
    key = newKey('settle')
    review.value = data
  } catch (e) { if (token === props.token) error.value = failure(e) }
  finally { if (token === props.token) busy.value = false }
}

async function commit() {
  const check = review.value, token = props.token
  if (!check || busy.value) return
  error.value = ''
  busy.value = true
  try {
    const result: Item = await api(token, '/settlements/' + encodeURIComponent(check.item.appointmentId) + '/confirm',
      { reviewId: check.reviewId, requestKey: key, confirmed: true })
    if (token !== props.token) return
    rows.value = rows.value.map(x => x.appointmentId === result.appointmentId ? result : x)
    if (filter.value === 'pending') filter.value = 'all'
    choose(result)
    message.value = labels[check.input.action] + '已记录，收据已更新。'
  } catch (e) { if (token === props.token) error.value = failure(e) }
  finally { if (token === props.token) busy.value = false }
}
</script>

<template>
  <section class="settle" aria-label="完工与结算">
    <header>
      <div>
        <h1>{{ !me ? '服务结算' : manager ? '完工结算' : staff ? '交接状态' : '消费收据' }}</h1>
        <p v-if="manager">{{ canWrite ? '按预约逐单核对。仅登记线下收付，不发起支付。' : '当前身份可以查阅本店结算，收付由店长核对。' }}</p>
        <p v-else-if="me">{{ staff ? '仅展示你已完成的服务与交接进度。' : '查看每次服务的结算、退款与次卡变动。' }}</p>
      </div>
      <button class="secondary" :disabled="busy" @click="load">刷新</button>
    </header>
    <div v-if="me && rows.length" class="settlement-summary">
      <div class="progress-card">
        <span><UiIcon name="task" :size="18"/>{{ staff ? '服务交接进度' : '完工服务结算进度' }}</span>
        <div class="progress-value">
          <strong>{{ rows.length - pending }}<small> / {{ rows.length }} 单</small></strong>
          <span>{{ pending ? '待结算 ' + pending + ' 单' : (staff ? '已全部交接' : '已全部结算') }}</span>
        </div>
        <div class="progress-rail" aria-hidden="true"><i :style="{width: (rows.length - pending) * 100 / rows.length + '%'}"></i></div>
      </div>
      <article class="panel breakdown">
        <StatusDistribution label="完工服务" :items="distribution"/>
      </article>
    </div>
    <div v-if="me" class="controls">
      <select v-model="filter" aria-label="结算状态" :disabled="busy">
        <option value="all">全部服务 · {{ rows.length }}</option>
        <option value="pending">待结算 · {{ pending }}</option>
        <option value="done">已结算 · {{ rows.length - pending }}</option>
      </select>
      <input v-model="term" type="search" aria-label="搜索服务" :placeholder="manager ? '顾客、项目、预约号或订单号' : '项目或预约号'" :disabled="busy">
    </div>
    <p v-if="!me && busy" role="status">正在读取完工记录…</p>
    <p v-if="!me && error" role="alert" class="error">{{ error }}</p>
    <div v-if="me && !visible.length" class="panel empty">{{ rows.length ? '没有符合条件的记录。' : '暂无完工服务。完成服务后会在这里显示。' }}</div>
    <div v-else-if="me" class="settlement-list" :class="{ wide: staff }">
      <div class="panel queue">
        <button v-for="row in visible" :key="row.appointmentId" class="visit" :disabled="busy || staff"
          :aria-pressed="!staff && selected?.appointmentId === row.appointmentId" @click="choose(row)">
          <span><strong>{{ manager ? row.customerName + ' · ' : '' }}{{ row.serviceName }}</strong>
            <small>{{ stamp(row.completedAt) }} · {{ row.appointmentId }}</small></span>
          <span class="badge" :class="{ wait: row.status === 'pending' }">{{ labels[row.status] }}</span>
        </button>
      </div>

      <article v-if="selected && !staff" class="panel slip">
        <div class="heading"><h2>{{ selected.serviceName }}</h2><b class="badge" :class="{ wait: selected.status === 'pending' }">{{ labels[selected.status] }}</b></div>
        <p>{{ selected.customerName }} · {{ selected.staffName }} 服务 · {{ stamp(selected.completedAt) }}</p>
        <p>预约号 {{ selected.appointmentId }}</p>
        <div class="price"><span>预约原价</span><strong>¥{{ fen(selected.priceFen) }}</strong></div>
        <div v-if="selected.orderId" class="receipt">
          <p>订单号 {{ selected.orderId }}</p>
          <p>{{ stamp(selected.settledAt) }} · {{ labels[selected.method || ''] }}</p>
          <p v-if="selected.currentAtSettlementFen != null && selected.currentAtSettlementFen !== selected.priceFen">结算时项目现价 ¥{{ fen(selected.currentAtSettlementFen) }}，按预约原价核对。</p>
          <p v-if="selected.reason">说明 · {{ selected.reason }}</p>
          <div v-for="entry in selected.payments" :key="entry.id">
            <strong>实收 ¥{{ fen(entry.amountFen) }}</strong>
            <p>{{ stamp(entry.at) }} · {{ entry.id }} {{ entry.voucher && '· 凭证 ' + entry.voucher }}</p>
          </div>
          <div v-for="entry in selected.refunds" :key="entry.id">
            <strong>已退 ¥{{ fen(entry.amountFen) }}</strong>
            <p>{{ stamp(entry.at) }} · {{ entry.id }} {{ entry.reason && '· ' + entry.reason }}</p>
          </div>
          <div v-if="selected.usage"><strong>次卡 {{ selected.usage.cardId }} · 核销 1 次</strong>
            <p>核销前 {{ selected.usage.before }} 次，核销后 {{ selected.usage.after }} 次</p></div>
          <div v-if="selected.restoration"><strong>退回原卡 1 次 · {{ selected.restoration.before }} → {{ selected.restoration.after }} 次</strong>
            <p>{{ stamp(selected.restoration.at) }} {{ selected.restoration.reason }}</p></div>
          <div class="heading"><span>净收款</span><strong>¥{{ fen(selected.netFen) }}</strong></div>
        </div>
        <div v-else-if="manager" class="facts">
          <p v-if="selected.priceFen !== selected.currentPriceFen" class="warning">项目现价 {{ selected.currentPriceFen == null ? '待核实' : '¥' + fen(selected.currentPriceFen) }}，本单按预约原价核对。</p>
          <p v-if="selected.plannedCardId">原计划使用 {{ selected.plannedCardId }} {{ selected.cards?.length ? '' : '· 现已不可用，请先与顾客核实' }}</p>
        </div>
        <p v-else>服务已完成，结算后可查看完整收据。</p>
        <p v-if="message" role="status" class="ok">{{ message }}</p>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <fieldset v-if="canWrite" :disabled="busy">
          <div v-if="review" class="review">
            <h3>核对{{ labels[review.input.action] }}</h3>
            <p>{{ review.item.customerName }} · {{ review.item.serviceName }} · {{ review.item.appointmentId }}</p>
            <strong v-if="review.usage">{{ review.usage.cardId }} · {{ review.usage.before }} → {{ review.usage.after }} 次</strong>
            <strong v-else>{{ review.input.action === 'refund' ? '线下实退' : '线下实收' }} ¥{{ fen(review.input.amountFen) }}</strong>
            <p v-if="review.item.status === 'pending' && review.item.currentPriceFen !== review.item.priceFen" class="warning">项目现价 ¥{{ fen(review.item.currentPriceFen) }}，确认按预约价 ¥{{ fen(review.item.priceFen) }} 结算。</p>
            <p v-if="review.input.voucher">凭证 {{ review.input.voucher }}</p>
            <p v-if="review.input.reason">原因 · {{ review.input.reason }}</p>
            <p>核对单有效期为 10 分钟。提交会更新本店账本或次卡。</p>
            <div class="buttons"><button class="secondary" @click="review = undefined">返回修改</button>
              <button @click="commit">确认{{ labels[review.input.action] }}</button></div>
          </div>
          <template v-else>
            <div class="buttons" v-if="selected.status === 'pending'">
              <button v-if="selected.priceFen > 0" class="pick" :aria-pressed="action === 'cash'" @click="action = 'cash'">现金收款</button>
              <button v-if="selected.cards?.length" class="pick" :aria-pressed="action === 'pass'" @click="action = 'pass'">次卡核销</button>
              <button class="pick" :aria-pressed="action === 'waiver'" @click="action = 'waiver'">免单</button>
            </div>
            <button v-else-if="selected.netFen > 0 && !action" class="secondary" @click="action = 'refund'">登记退款</button>
            <button v-else-if="selected.status === 'redeemed' && !action" class="secondary" @click="action = 'return'">退回原卡</button>
            <form v-if="action" @submit.prevent="check">
              <label v-if="action === 'pass'">核销次卡<select v-model="cardId"><option v-for="c in selected.cards" :key="c.id" :value="c.id">{{ c.id }} · 余 {{ c.remaining }} 次 · 有效至 {{ c.validThrough }}</option></select></label>
              <label v-if="action === 'cash'">实收 ¥{{ fen(selected.priceFen) }} · 现金凭证号（选填）<input v-model="voucher" maxlength="64"></label>
              <label v-if="action === 'refund'">退款金额（元） · 最多 ¥{{ fen(selected.netFen) }}<input v-model="refund" inputmode="decimal" required></label>
              <label v-if="needReason">{{ action === 'cash' ? '改收现金' : labels[action] }}原因<input v-model="reason" maxlength="300" required></label>
              <div class="buttons"><button class="secondary" type="button" @click="choose(selected)">取消</button>
                <button :disabled="invalid">核对{{ labels[action] }}</button></div>
            </form>
          </template>
        </fieldset>
      </article>
    </div>
  </section>
</template>

<style scoped>
.settle{display:grid;grid-template-columns:minmax(0,1fr);gap:18px;container-type:inline-size;min-width:0;font-variant-numeric:tabular-nums}
.settle header,.controls,.heading,.price,.buttons{display:flex;align-items:center;gap:10px;justify-content:space-between}
.settle h1{font-size:26px}.settle h2{font-size:19px}.settle p,.visit small{font-size:13px;color:var(--color-muted);line-height:1.75;overflow-wrap:anywhere}
.settle p.error,.settle .warning{color:#8c324a}.settle .ok{color:#25694f}
.settlement-summary { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px }
.progress-card { padding:clamp(20px,2.6cqw,30px); display:grid; align-content:space-between; gap:16px; background:radial-gradient(ellipse at 95% 130%,#8d4560,transparent 75%),#352330; border-radius:16px; color:#fff }
.progress-card>span,.progress-value { display:flex; gap:10px; align-items:center; color:#efe2e8 }
.progress-value { justify-content:space-between; flex-wrap:wrap; font-size:14px }
.progress-value strong { font:600 clamp(32px,3.8cqw,42px)/1.2 var(--qiyu-font-num); color:white }
.progress-value small { font-size:17px; font-weight:400; color:#e5d3de }
.progress-rail { border-radius:8px; height:8px; background:#ffffff26 }
.progress-rail i { display:block; height:100%; border-radius:inherit; background:#b5dfce }
.breakdown { display:flex; align-items:center }
.controls{justify-content:flex-start}.controls select{width:auto}.controls input{max-width:370px;min-width:0}
.settlement-list{display:grid;grid-template-columns:minmax(280px, .9fr) minmax(0,1.15fr);gap:16px;align-items:start}
.settlement-list.wide{grid-template-columns:minmax(0,1fr)}
.settle .panel{border:1px solid var(--color-border);border-radius:16px;box-shadow:none;overflow-wrap:anywhere;min-width:0}
.settle .queue{padding:6px;max-height:68vh;overflow:auto}
.queue .visit{width:100%;display:flex;align-items:center;justify-content:space-between;gap:8px;background:#fff;color:var(--color-text);text-align:left;padding:16px 13px;border-radius:12px;box-shadow:none;border:1px solid transparent;white-space:normal}
.queue .visit[aria-pressed=true],.buttons .pick[aria-pressed=true]{background:#f9f1f4;border-color:#dbb5bf;color:#7a2e43}
.queue .visit:not(:disabled):hover{border-color:#c18698}.wide .visit:disabled{opacity:1;cursor:default}
.visit small{display:block;font-weight:400;margin-top:4px}.badge{font-size:12px;font-weight:500;color:#396254;background:#ebf4f0;padding:5px 9px;border-radius:9px;flex-shrink:0}
.badge.wait{background:#fff1e2;color:#87511a}
.slip{padding:clamp(17px,3cqw,30px)}.heading{margin-bottom:6px}.heading b{flex-shrink:0}
.price{background:#f7f7f9;border-radius:12px;padding:14px 16px;margin:17px 0}.price strong{font:600 24px/1.3 var(--qiyu-font-num);color:#352330}
.receipt,.review{display:grid;gap:9px}.receipt>div{border-bottom:1px solid var(--color-border);padding:7px 0 14px}
.slip fieldset{margin:14px 0 0;padding:0;border:0;min-width:0}.buttons{flex-wrap:wrap;justify-content:flex-start}
.buttons .pick{background:#fff;border:1px solid var(--color-border);color:var(--color-text);box-shadow:none;flex:1;white-space:nowrap}
.slip label{display:grid;gap:7px;margin:14px 0}.review{background:#f9f4f6;border-radius:12px;padding:18px}.review h3{font-size:16px;color:#7a2e43}
@container (max-width:720px){
  .settlement-list,.settlement-summary{grid-template-columns:minmax(0,1fr)}
  .settlement-list:not(.wide) .queue{max-height:228px}
  .controls select{max-width:45%;padding-inline:9px}
  .settle h1{font-size:22px}
  .settle header button{flex-shrink:0}
  .buttons .pick{padding-inline:10px}
  .progress-card{gap:11px;padding:17px}
  .breakdown{padding:15px}
  .visit small{font-size:12px}
}
</style>
