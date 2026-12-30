<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { api, newKey, fen } from './api'

const props = defineProps<{ token: string; canManage: boolean; canView: boolean }>()
const loading = ref(false), error = ref(''), notice = ref('')
const customers = ref<any[]>([]), risks = ref<any>(null), suggestions = ref<any>(null), followUps = ref<any[]>([])
const selected = ref<any>(null), profile = ref<any>(null), history = ref<any>(null)
const prefsForm = ref({ allowMarketing: false, denied: false, manualTakeover: false, note: '' })
const fuForm = ref({ customer: '', kind: 'recall', dueDate: '', summary: '', note: '' })

async function load() {
  loading.value = true; error.value = ''
  try {
    const [c, r, s, f] = await Promise.all([
      api(props.token, '/customers'), api(props.token, '/retention/risks'),
      api(props.token, '/retention/suggestions'), api(props.token, '/follow-ups'),
    ])
    customers.value = c; risks.value = r; suggestions.value = s; followUps.value = f
    if (selected.value) selected.value = customers.value.find((x: any) => x.id === selected.value.id) || null
  } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

async function act(fn: () => Promise<void>) {
  error.value = ''; notice.value = ''; loading.value = true
  try { await fn() } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

async function selectCustomer(c: any) {
  await act(async () => {
    selected.value = c
    const [p, h] = await Promise.all([api(props.token, `/customers/${c.id}/profile`), api(props.token, `/customers/${c.id}/history`)])
    profile.value = p; history.value = h
    prefsForm.value = { allowMarketing: !!p.contactPrefs?.allowMarketing, denied: !!p.contactPrefs?.denied, manualTakeover: !!p.contactPrefs?.manualTakeover, note: p.contactPrefs?.note || '' }
    fuForm.value.customer = c.id
  })
}

async function savePrefs() { if (!selected.value) return; await act(async () => {
  const payload = { ...prefsForm.value, allowMarketing: prefsForm.value.denied ? false : prefsForm.value.allowMarketing }
  const r = await api(props.token, `/customers/${selected.value.id}/contact-prefs`, payload)
  prefsForm.value = { allowMarketing: !!r.contactPrefs.allowMarketing, denied: !!r.contactPrefs.denied, manualTakeover: !!r.contactPrefs.manualTakeover, note: r.contactPrefs.note || '' }
  notice.value = '联系许可已保存'; await load(); if (selected.value) await selectCustomer(selected.value)
}) }

async function createFollowUp() { await act(async () => {
  const customer = fuForm.value.customer || selected.value?.id
  await api(props.token, '/follow-ups', { customer, kind: fuForm.value.kind, dueDate: fuForm.value.dueDate || null, summary: fuForm.value.summary, note: fuForm.value.note, requestKey: newKey('fu') })
  notice.value = '随访草稿已创建（仅站内待确认，不外发）'; fuForm.value.summary = ''; fuForm.value.note = ''; await load()
}) }

async function fuAction(id: string, action: 'confirm' | 'cancel') { await act(async () => {
  await api(props.token, `/follow-ups/${id}/${action}`, { note: action === 'confirm' ? '站内确认' : '取消' })
  notice.value = action === 'confirm' ? '随访已确认' : '随访已取消'; await load()
}) }

const riskLabel: Record<string, string> = { ok: '正常', watch: '关注', risk: '风险', churn: '流失', none: '无到店' }
onMounted(load)
</script>

<template>
  <div class="retention">
    <div class="page-heading">
      <span class="eyebrow">P3 · 客户经营与留存</span>
      <h1>客户经营</h1>
      <p>顾客画像与历史只读聚合；联系许可与拒联在服务端强制；随访只落站内草稿不外发；流失分层与留存建议只提示不自动营销。</p>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>

    <div class="metric-grid">
      <article class="metric-card panel"><span class="metric-heading">顾客总数</span><strong>{{ risks?.counts ? (risks.counts.ok + risks.counts.watch + risks.counts.risk + risks.counts.churn + risks.counts.none) : 0 }}<small>位</small></strong><span class="subtle">本店启用中顾客</span></article>
      <article class="metric-card panel"><span class="metric-heading">流失 / 风险</span><strong>{{ (risks?.counts?.churn || 0) + (risks?.counts?.risk || 0) }}<small>位</small></strong><span class="subtle">churn ≥ 90 天 · risk ≥ 60 天</span></article>
      <article class="metric-card panel"><span class="metric-heading">关注</span><strong>{{ risks?.counts?.watch || 0 }}<small>位</small></strong><span class="subtle">45–59 天未到店</span></article>
      <article class="metric-card panel"><span class="metric-heading">随访草稿</span><strong>{{ followUps.filter((x: any) => x.status === 'draft').length }}<small>条</small></strong><span class="subtle">共 {{ followUps.length }} 条记录</span></article>
    </div>
    <p v-if="risks" class="subtle" style="margin-bottom:14px">{{ risks.notice }}</p>

    <div class="two-col">
      <div class="panel block">
        <div class="panel-title"><h2>本店顾客</h2><button class="text-button" :disabled="loading" @click="load">刷新</button></div>
        <div class="table-wrap"><table>
          <thead><tr><th>顾客</th><th>余额</th><th>最近到店</th><th>风险</th><th>拒联</th></tr></thead>
          <tbody><tr v-for="c in customers" :key="c.id" :class="{selected: selected?.id === c.id}" @click="selectCustomer(c)">
            <td><b>{{ c.name }}</b><br><code>{{ c.id }}</code></td><td>¥{{ fen(c.balanceFen) }}</td><td>{{ c.lastVisitDate || '—' }}</td>
            <td><span class="status-tag">{{ riskLabel[c.riskLevel] || c.riskLevel }}</span></td><td>{{ c.denied ? '已拒联' : '—' }}</td>
          </tr></tbody>
        </table></div>
        <p v-if="!customers.length" class="subtle">还没有顾客。</p>
      </div>
      <div class="panel block">
        <div class="panel-title"><h2>客户画像</h2><span class="subtle">{{ selected ? selected.name + ' · ' + selected.id : '从左侧选择顾客' }}</span></div>
        <template v-if="profile">
          <div class="metric-grid inner">
            <article class="metric-card panel"><span class="metric-heading">余额</span><strong>¥{{ fen(profile.balanceFen) }}</strong></article>
            <article class="metric-card panel"><span class="metric-heading">实收 / 实退</span><strong style="font-size:20px">¥{{ fen(profile.money?.paidFen) }} / ¥{{ fen(profile.money?.refundedFen) }}</strong></article>
          </div>
          <p class="subtle">最近到店：{{ profile.lastVisitDate || '—' }} · 距今 {{ profile.daysSinceLastVisit ?? '—' }} 天 · 风险 {{ riskLabel[profile.riskLevel] || profile.riskLevel }}</p>
          <div class="chip-row"><span v-for="c in profile.cards || []" :key="c.id || c.serviceId" class="chip">次卡 {{ c.serviceId }} 余 {{ c.remaining }} 次 · 至 {{ c.validThrough }}</span><span v-if="!(profile.cards || []).length" class="subtle">无次卡</span></div>
          <h3 style="margin:14px 0 8px">联系许可与拒联</h3>
          <template v-if="canManage">
            <label class="check"><input v-model="prefsForm.allowMarketing" type="checkbox" :disabled="prefsForm.denied">允许营销联系（默认不允许）</label>
            <label class="check"><input v-model="prefsForm.denied" type="checkbox" @change="prefsForm.denied && (prefsForm.allowMarketing = false)">顾客拒联（不可生成或确认随访）</label>
            <label class="check"><input v-model="prefsForm.manualTakeover" type="checkbox">人工接管中</label>
            <label>备注<input v-model="prefsForm.note" maxlength="300"></label>
            <button :disabled="loading" @click="savePrefs">保存联系许可</button>
          </template>
          <p v-else class="subtle">当前身份只读。</p>
          <h3 style="margin:16px 0 8px">到店与服务历史</h3>
          <div v-for="a in history?.appointments || []" :key="a.id" class="simple-row"><b>{{ a.serviceName }} · {{ a.status }}</b><small>{{ (a.start || '').slice(0, 16).replace('T', ' ') }} · {{ a.staffName || a.staff }} · ¥{{ fen(a.priceFen) }}</small></div>
          <p v-if="!(history?.appointments || []).length" class="subtle">暂无预约历史。</p>
        </template>
        <p v-else class="subtle">选择顾客后查看画像、许可与历史。</p>
      </div>
    </div>

    <div class="two-col">
      <div class="panel block">
        <div class="panel-title"><h2>随访草稿</h2><span class="subtle">仅站内待确认，不外发</span></div>
        <template v-if="canManage">
          <label>顾客<select v-model="fuForm.customer"><option v-for="c in customers" :key="c.id" :value="c.id">{{ c.name }}（{{ c.id }}）</option></select></label>
          <div class="inline-two">
            <label>类型<select v-model="fuForm.kind"><option value="recall">复约提醒</option><option value="care">护理回访</option><option value="manual">人工随访</option></select></label>
            <label>计划日期<input v-model="fuForm.dueDate" type="date"></label>
          </div>
          <label>随访内容<input v-model="fuForm.summary" maxlength="500" placeholder="必填"></label>
          <label>备注<input v-model="fuForm.note" maxlength="300"></label>
          <button :disabled="loading || !fuForm.customer || !fuForm.summary.trim()" @click="createFollowUp">创建随访草稿</button>
        </template>
        <p v-else class="subtle">当前身份只读。</p>
        <div class="table-wrap" style="margin-top:12px"><table>
          <thead><tr><th>顾客</th><th>类型</th><th>计划</th><th>状态</th><th>内容</th><th>操作</th></tr></thead>
          <tbody><tr v-for="f in followUps" :key="f.id">
            <td>{{ f.customerName || f.customer }}</td><td>{{ f.kind }}</td><td>{{ f.dueDate || '—' }}</td><td><span class="status-tag">{{ f.status }}</span></td><td>{{ f.summary }}</td>
            <td><template v-if="canManage"><button v-if="f.status === 'draft'" class="secondary" :disabled="loading" @click="fuAction(f.id, 'confirm')">确认</button><button v-if="f.status === 'draft'" class="secondary" :disabled="loading" @click="fuAction(f.id, 'cancel')">取消</button></template></td>
          </tr></tbody>
        </table></div>
        <p v-if="!followUps.length" class="subtle">还没有随访记录。</p>
      </div>
      <div class="panel block">
        <div class="panel-title"><h2>留存建议</h2><span class="subtle">只提示，不自动营销</span></div>
        <p class="subtle" style="margin-bottom:8px">{{ suggestions?.notice }}</p>
        <div v-for="s in suggestions?.suggestions || []" :key="s.customer" class="simple-row">
          <b>{{ s.name }} · {{ riskLabel[s.riskLevel] || s.riskLevel }} · {{ s.daysSinceLastVisit }} 天</b>
          <small>{{ s.suggestion }}{{ s.canAutoDraft ? '（可人工生成草稿）' : '' }}</small>
        </div>
        <p v-if="!(suggestions?.suggestions || []).length" class="subtle">暂无需要提示的顾客。</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.retention{display:grid;gap:16px}.block{padding:18px}.two-col{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}.metric-grid.inner{grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px}.metric-grid.inner .metric-card{padding:12px;gap:6px}.metric-grid.inner strong{font-size:18px}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:9px 7px;border-bottom:1px solid #f0e9e5;vertical-align:top}th{color:var(--color-muted);font-size:12px;font-weight:600;white-space:nowrap}code{font-size:12px;color:#A8434F;background:#FBF0EE;padding:1px 5px;border-radius:5px}tbody tr{cursor:pointer}tbody tr.selected{background:#FBF3EF}.chip-row{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}.chip{background:#FBF0EE;color:#A8434F;border-radius:999px;padding:4px 10px;font-size:12px}.simple-row{padding:8px 0;border-bottom:1px solid #f5eeea}.simple-row small{display:block;margin-top:3px;line-height:1.7}.check{display:flex;align-items:center;gap:8px;margin-bottom:8px}.check input{width:16px;margin:0}.inline-two{display:grid;grid-template-columns:1fr 1fr;gap:10px}@media(max-width:950px){.two-col{grid-template-columns:1fr}}@media(max-width:600px){.inline-two,.metric-grid.inner{grid-template-columns:1fr}}
</style>
