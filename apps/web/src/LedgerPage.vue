<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { api, newKey, fen } from './api'

const props = defineProps<{ token: string; canWrite: boolean }>()
const loading = ref(false), error = ref(''), notice = ref('')
const ws = ref<any>(null), orders = ref<any[]>([]), summary = ref<any>(null), recs = ref<any[]>([])
const selected = ref<any>(null)
const customerId = ref(''), serviceId = ref(''), orderNote = ref('')
const payAmount = ref(''), payChannel = ref('cash'), payVoucher = ref(''), payNote = ref('')
const refundAmount = ref(''), refundReason = ref(''), refundNote = ref('')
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
}) }

onMounted(load)
</script>

<template>
  <section class="ledger-page">
    <div class="page-heading">
      <span class="eyebrow">P2a · 门店交易账本</span>
      <h1>交易账本与对账</h1>
      <p>只登记真实收付事实：订单、收款、退款追加式入账（金额为整数分）；收银 CSV 与账本凭证比对，只报告差异不改账。</p>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>

    <div class="metric-grid">
      <article class="metric-card panel"><span class="metric-heading">订单数</span><strong>{{ summary?.ordersCount || 0 }}<small>单</small></strong><span class="subtle">来自本店账本</span></article>
      <article class="metric-card panel"><span class="metric-heading">实收</span><strong>¥{{ fen(summary?.paidFen) }}</strong><span class="subtle">真实收款登记</span></article>
      <article class="metric-card panel"><span class="metric-heading">实退</span><strong>¥{{ fen(summary?.refundedFen) }}</strong><span class="subtle">累计退款</span></article>
      <article class="metric-card panel"><span class="metric-heading">净额</span><strong>¥{{ fen(summary?.netFen) }}</strong><span class="subtle">实收 - 实退</span></article>
    </div>

    <div class="panel block">
      <div class="panel-title"><h2>订单与收退款</h2><button class="text-button" :disabled="loading" @click="load">刷新</button></div>
      <div v-if="canWrite" class="inline-form">
        <label>顾客<select v-model="customerId"><option value="">不指定顾客</option><option v-for="c in ws?.options?.customers || []" :key="c.id" :value="c.id">{{ c.name }}</option></select></label>
        <label>服务项目<select v-model="serviceId"><option v-for="s in ws?.options?.services || []" :key="s.id" :value="s.id">{{ s.name }} · ¥{{ fen(s.priceFen) }}</option></select></label>
        <label>备注<input v-model="orderNote" maxlength="300" placeholder="例如：到店消费"></label>
        <button :disabled="loading || !serviceId" @click="createOrder">登记订单</button>
      </div>
      <div class="table-wrap"><table>
        <thead><tr><th>订单号</th><th>项目</th><th>标价</th><th>实收</th><th>实退</th><th>净额</th><th>状态</th></tr></thead>
        <tbody><tr v-for="o in orders" :key="o.id" :class="{selected: selected?.id === o.id}" @click="selected = o">
          <td><code>{{ o.id }}</code></td><td>{{ o.serviceName || '—' }}</td><td>¥{{ fen(o.amountFen) }}</td><td>¥{{ fen(o.paidFen) }}</td><td>¥{{ fen(o.refundedFen) }}</td><td>¥{{ fen(o.netFen) }}</td>
          <td><span class="status-tag">{{ o.status }}</span></td>
        </tr></tbody>
      </table></div>
      <p v-if="!orders.length" class="subtle">还没有订单。登记一笔订单后，再在右侧登记收款或退款。</p>
    </div>

    <div v-if="selected" class="two-col">
      <div class="panel block">
        <div class="panel-title"><h2>收款登记</h2><span class="subtle">{{ selected.id }}</span></div>
        <p class="subtle">可收余额 ¥{{ fen((selected.amountFen || 0) - (selected.paidFen || 0)) }}</p>
        <template v-if="canWrite">
          <label>收款金额（分）<input v-model="payAmount" type="number" min="1"></label>
          <label>渠道<select v-model="payChannel"><option value="cash">现金</option><option value="wechat">微信</option><option value="alipay">支付宝</option><option value="card">银行卡</option></select></label>
          <label>凭证号<input v-model="payVoucher" maxlength="64" placeholder="同店重复凭证会被 409 拒绝"></label>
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
      <div v-if="canWrite" class="recon-form">
        <label>来源名称<input v-model="recSource" maxlength="80"></label>
        <label>对账 CSV<textarea v-model="recCsv" rows="6" spellcheck="false" style="font-family:monospace"></textarea></label>
        <button :disabled="loading || !recCsv.trim()" @click="importReconciliation">导入并核对</button>
      </div>
      <p v-if="recResult" class="result-note">共 {{ recResult.rows }} 行 / 唯一凭证 {{ recResult.uniqueVouchers }} 个 · 匹配 {{ recResult.matched?.length || 0 }} · 差异 {{ recResult.mismatched?.length || 0 }} · 重复凭证 {{ (recResult.duplicates || []).join('、') || '无' }}</p>
      <div class="table-wrap"><table>
        <thead><tr><th>记录号</th><th>来源</th><th>行数</th><th>匹配</th><th>差异</th><th>账本缺失</th><th>对账缺失</th><th>创建时间</th></tr></thead>
        <tbody><tr v-for="r in recs" :key="r.id">
          <td><code>{{ r.id }}</code></td><td>{{ r.sourceName }}</td><td>{{ r.rows }}</td><td>{{ r.matched?.length || 0 }}</td><td>{{ r.mismatched?.length || 0 }}</td><td>{{ r.missingInLedger?.length || 0 }}</td><td>{{ r.missingInStatement?.length || 0 }}</td><td>{{ (r.createdAt || '').slice(0, 19).replace('T', ' ') }}</td>
        </tr></tbody>
      </table></div>
    </div>
  </section>
</template>

<style scoped>
.block{margin-bottom:18px}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:10px 8px;border-bottom:1px solid #f0e9e5;vertical-align:top}th{color:var(--color-muted);font-size:12px;font-weight:600;white-space:nowrap}code{font-size:12px;color:#A8434F;background:#FBF0EE;padding:1px 5px;border-radius:5px;overflow-wrap:anywhere}tbody tr{cursor:pointer}tbody tr.selected{background:#FBF3EF}.two-col{display:grid;grid-template-columns:1fr 1fr;gap:18px}.inline-form{display:grid;grid-template-columns:repeat(3,minmax(0,1fr)) auto;gap:12px;align-items:end;margin-bottom:12px}.inline-form label{margin-bottom:0}.recon-form{display:grid;gap:10px;margin-bottom:12px}@media(max-width:950px){.inline-form{grid-template-columns:1fr 1fr}.two-col{grid-template-columns:1fr}}@media(max-width:600px){.inline-form{grid-template-columns:1fr}}
</style>
