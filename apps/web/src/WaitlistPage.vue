<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { api, newKey } from './api'

const props = defineProps<{ token: string; canManage: boolean }>()
const loading = ref(false), error = ref(''), notice = ref('')
const ws = ref<any>(null), list = ref<any[]>([])
const customer = ref(''), serviceId = ref(''), staffId = ref('')
const wantDate = ref(''), startTime = ref('14:00'), note = ref('')
const matchDate = ref(''), matches = ref<any>(null)

async function load() {
  loading.value = true; error.value = ''
  try {
    const [w, rows] = await Promise.all([api(props.token, '/workspace'), api(props.token, '/waitlist')])
    ws.value = w; list.value = rows
    if (!customer.value) customer.value = w.options?.customers?.[0]?.id || ''
    if (!serviceId.value) serviceId.value = w.options?.services?.[0]?.id || ''
    if (!wantDate.value) wantDate.value = w.today || new Date().toISOString().slice(0, 10)
    if (!matchDate.value) matchDate.value = wantDate.value
  } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

async function act(fn: () => Promise<void>) {
  error.value = ''; notice.value = ''; loading.value = true
  try { await fn() } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

async function create() { await act(async () => {
  const row = await api(props.token, '/waitlist', {
    customer: customer.value, serviceId: serviceId.value, staffId: staffId.value || null,
    wantDate: wantDate.value, startTime: startTime.value || null, note: note.value, requestKey: newKey('wl'),
  })
  notice.value = '候补已登记：' + row.id + (row.status === 'waiting' ? '（等待中）' : ''); note.value = ''; await load()
}) }

async function cancel(id: string) { await act(async () => {
  await api(props.token, `/waitlist/${id}/cancel`, { requestKey: newKey('wlc') })
  notice.value = '候补已取消'; await load()
}) }

async function loadMatches() { await act(async () => {
  matches.value = await api(props.token, '/waitlist/matches?date=' + encodeURIComponent(matchDate.value))
}) }

onMounted(load)
</script>

<template>
  <section class="waitlist-page">
    <div class="page-heading">
      <span class="eyebrow">P2b · 预约排班与候补</span>
      <h1>候补登记与空档提示</h1>
      <p>满档时可登记候补；取消或改期释放后给出匹配提示，只提示不自动占位、不自动通知。</p>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>

    <div class="two-col">
      <div class="panel block">
        <div class="panel-title"><h2>登记候补</h2><span class="subtle">{{ canManage ? '店长与前台可登记' : '当前身份只读' }}</span></div>
        <template v-if="canManage">
          <label>顾客<select v-model="customer"><option v-for="c in ws?.options?.customers || []" :key="c.id" :value="c.id">{{ c.name }}</option></select></label>
          <label>服务项目<select v-model="serviceId"><option v-for="s in ws?.options?.services || []" :key="s.id" :value="s.id">{{ s.name }}</option></select></label>
          <label>意向美容师<select v-model="staffId"><option value="">任意在岗美容师</option><option v-for="p in ws?.options?.staff || []" :key="p.id" :value="p.id">{{ p.name }}</option></select></label>
          <div class="inline-two">
            <label>期望日期<input v-model="wantDate" type="date"></label>
            <label>期望开始<input v-model="startTime" type="time"></label>
          </div>
          <label>备注<input v-model="note" maxlength="300" placeholder="例如：下午方便到店"></label>
          <button :disabled="loading || !customer || !serviceId || !wantDate" @click="create">登记候补</button>
        </template>
        <p v-else class="subtle">当前身份只能查看候补与匹配提示。</p>
      </div>
      <div class="panel block">
        <div class="panel-title"><h2>空档与候补匹配提示</h2></div>
        <label>查询日期<input v-model="matchDate" type="date"></label>
        <button :disabled="loading || !matchDate" @click="loadMatches">查看匹配提示</button>
        <template v-if="matches">
          <p class="subtle" style="margin-top:12px">{{ matches.notice }}</p>
          <div v-for="m in matches.released || []" :key="m.appointment + m.start" class="simple-row"><b>释放空档</b><small>{{ m.kind }} · {{ m.start }} · 美容师 {{ m.staff }}</small></div>
          <div v-for="e in matches.entries || []" :key="e.id" class="simple-row">
            <b>{{ e.customerName }} · {{ e.serviceName }} · {{ e.wantDate }} {{ e.startTime || '任意时间' }}</b>
            <small>{{ e.staffId || '任意美容师' }} · {{ e.canOffer ? '可提示：' + (e.offerStaffId || '') + (e.offerBed ? ' / 床位 ' + e.offerBed : '') : (e.reasons || []).join('；') }}</small>
          </div>
          <p v-if="!(matches.entries || []).length" class="subtle">当日没有等待中的候补。</p>
        </template>
      </div>
    </div>

    <div class="panel block">
      <div class="panel-title"><h2>候补列表</h2><button class="text-button" :disabled="loading" @click="load">刷新</button></div>
      <div class="table-wrap"><table>
        <thead><tr><th>编号</th><th>顾客</th><th>项目</th><th>意向美容师</th><th>期望日期</th><th>期望开始</th><th>状态</th><th>版本</th><th>操作</th></tr></thead>
        <tbody><tr v-for="w in list" :key="w.id">
          <td><code>{{ w.id }}</code></td><td>{{ w.customerName || w.customer }}</td><td>{{ w.serviceName || w.serviceId }}</td><td>{{ w.staffId || '任意' }}</td><td>{{ w.wantDate }}</td><td>{{ w.startTime || '任意' }}</td>
          <td><span class="status-tag">{{ w.status }}</span></td><td>{{ w.revision }}</td>
          <td><button v-if="canManage && w.status === 'waiting'" class="secondary" :disabled="loading" @click="cancel(w.id)">取消</button><span v-else class="subtle">—</span></td>
        </tr></tbody>
      </table></div>
      <p v-if="!list.length" class="subtle">还没有候补记录。</p>
    </div>
  </section>
</template>

<style scoped>
.block{margin-bottom:18px}.two-col{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:18px}.inline-two{display:grid;grid-template-columns:1fr 1fr;gap:12px}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:10px 8px;border-bottom:1px solid #f0e9e5;vertical-align:top}th{color:var(--color-muted);font-size:12px;font-weight:600;white-space:nowrap}code{font-size:12px;color:#A8434F;background:#FBF0EE;padding:1px 5px;border-radius:5px;overflow-wrap:anywhere}.simple-row{padding:9px 0;border-bottom:1px solid #f5eeea}.simple-row small{display:block;margin-top:3px;line-height:1.7}@media(max-width:950px){.two-col{grid-template-columns:1fr}}@media(max-width:600px){.inline-two{grid-template-columns:1fr}}
</style>
