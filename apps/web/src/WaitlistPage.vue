<script setup lang="ts">
import { computed, ref, onMounted } from 'vue'
import { api, newKey } from './api'

import UiIcon from './UiIcon.vue'

const props = defineProps<{ token: string; canManage: boolean }>()
const loading = ref(false), error = ref(''), notice = ref('')
const ws = ref<any>(null), list = ref<any[]>([])
const customer = ref(''), serviceId = ref(''), staffId = ref('')
const wantDate = ref(''), startTime = ref('14:00'), note = ref('')
const matchDate = ref(''), matches = ref<any>(null)
const statusFilter = ref('')
const matching = ref<HTMLElement>()
const displayed = computed(() => list.value.filter(row => !statusFilter.value || row.status === statusFilter.value))
const statuses = computed(() => ['', 'waiting', 'matched', 'cancelled'].map(id => ({
  id, count: list.value.filter(row => !id || row.status === id).length,
})))
const dates = computed(() => {
  const counts = new Map<string, number>()
  for (const entry of list.value) {
    if (entry.status === 'waiting') counts.set(entry.wantDate, (counts.get(entry.wantDate) || 0) + 1)
  }
  return [...counts].sort(([a],[b]) => a.localeCompare(b))
})
function staffName(id?: string) {
  return id ? ws.value?.options?.staff?.find((s:{id:string}) => s.id === id)?.name || id : '任意美容师'
}
const statusName: Record<string, string> = { '': '全部候补', waiting: '等待中', cancelled: '已取消', matched: '已转预约' }
function windowLabel(row: { earliest?: string; latest?: string; startTime?: string }) {
  return row.earliest && row.latest ? row.earliest + '–' + row.latest : row.startTime || '任意时间'
}

async function load() {
  loading.value = true; error.value = ''
  try {
    const [w, rows] = await Promise.all([api(props.token, '/workspace'), api(props.token, '/waitlist')])
    ws.value = w; list.value = rows
    matches.value = null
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
  notice.value = '候补已登记 · ' + statusName[row.status]
  statusFilter.value = ''
  matchDate.value = row.wantDate
  note.value = ''
  await load()
}) }

async function cancel(id: string) { await act(async () => {
  await api(props.token, `/waitlist/${id}/cancel`, { requestKey: newKey('wlc') })
  notice.value = '候补已取消'; await load()
}) }

async function loadMatches(date: string) {
  if (loading.value || !date) return
  matchDate.value = date
  matches.value = null
  matching.value?.scrollIntoView({block:'nearest'})
  await act(async () => {
  matches.value = await api(props.token, '/waitlist/matches?date=' + encodeURIComponent(matchDate.value))
}) }

onMounted(load)
</script>

<template>
  <section class="waitlist-page">
    <div class="page-heading">
      <span class="eyebrow">预约排班</span>
      <h1>候补登记与空档提示</h1>
      <p>选择日期查看可回看的空档。登记候补不会占用时段，也不会自动通知顾客。</p>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>
    <div class="panel queue">
      <div class="heading"><h2><UiIcon name="clock"/>候补列表</h2><button class="text-button" :disabled="loading" @click="load">刷新</button></div>
      <div class="statuses">
        <button v-for="s in statuses" :key="s.id" :aria-pressed="statusFilter===s.id" @click="statusFilter=s.id">
          <span>{{ statusName[s.id] }}</span><strong>{{ s.count }}</strong>
        </button>
      </div>
      <div class="entries">
        <article v-for="w in displayed" :key="w.id" class="entry-row">
          <button class="date" :disabled="loading" :aria-label="'查询 '+w.wantDate+' 空档'" @click="loadMatches(w.wantDate)">
            <b>{{ w.wantDate.slice(5) }}</b><span>{{ windowLabel(w) }}</span>
          </button>
          <details>
            <summary><b>{{ w.customerName || w.customer }} · {{ w.serviceName || w.serviceId }}</b><small>{{ staffName(w.staffId) }}</small></summary>
            <small>期望日期 {{ w.wantDate }} · 版本 {{ w.revision }}</small>
            <small>候补编号 {{ w.id }}</small><small v-if="w.note">{{ w.note }}</small>
            <small v-if="w.matchedAppointment">关联预约 {{ w.matchedAppointment }}</small>
          </details>
          <span class="badge" :data-state="w.status">{{ statusName[w.status] }}</span>
          <button v-if="canManage && w.status==='waiting'" class="secondary" :disabled="loading" @click="cancel(w.id)">取消</button>
        </article>
      </div>
      <p v-if="!displayed.length" class="empty">{{ loading ? '正在读取候补…' : statusFilter ? '暂无该状态的候补。' : '还没有候补记录。' }}</p>
    </div>
    <div class="two-col">
      <section v-if="canManage" class="panel">
        <div class="heading"><h2><UiIcon name="plus"/>登记候补</h2></div>
        <div class="fields">
          <label>顾客<select v-model="customer"><option v-for="c in ws?.options?.customers || []" :key="c.id" :value="c.id">{{ c.name }}</option></select></label>
          <label>服务项目<select v-model="serviceId"><option v-for="s in ws?.options?.services || []" :key="s.id" :value="s.id">{{ s.name }}</option></select></label>
        </div>
        <label>意向美容师<select v-model="staffId"><option value="">任意在岗美容师</option><option v-for="p in ws?.options?.staff || []" :key="p.id" :value="p.id">{{ p.name }}</option></select></label>
        <div class="fields">
          <label>期望日期<input v-model="wantDate" type="date"></label>
          <label>期望开始<input v-model="startTime" type="time"></label>
        </div>
        <label>备注<input v-model="note" maxlength="300" placeholder="例如下午方便到店"></label>
        <button :disabled="loading || !customer || !serviceId || !wantDate" @click="create">登记候补</button>
      </section>
      <section ref="matching" class="panel match" :class="{wide:!canManage}">
        <div class="heading"><h2><UiIcon name="calendar"/>空档与候补匹配提示</h2></div>
        <div class="lookup">
          <label>查询日期<input v-model="matchDate" type="date" :disabled="loading" @change="matches=null"></label>
          <button :disabled="loading || !matchDate" @click="loadMatches(matchDate)">查看匹配提示</button>
        </div>
        <div v-if="dates.length" class="dates">
          <button v-for="[date,count] in dates" :key="date" class="secondary" :disabled="loading" @click="loadMatches(date)">{{ date.slice(5) }} · {{ count }} 条等待</button>
        </div>
        <template v-if="matches && matches.date === matchDate">
          <p class="subtle">{{ matches.notice }}</p>
          <div v-for="m in matches.released" :key="m.appointment + m.start" class="source">
            <b>释放空档 · {{ m.start.slice(11,16) }}</b><small>{{ m.kind === 'cancelled' ? '取消预约' : '预约改期' }} · {{ staffName(m.staff) }}</small>
          </div>
          <div v-for="e in matches.entries" :key="e.id" class="source">
            <b>{{ e.customerName }} · {{ e.serviceName }}</b>
            <small>{{ e.wantDate }} {{ windowLabel(e) }} · {{ staffName(e.staffId) }}</small>
            <p v-if="e.canOffer" class="offer">建议复核 {{ e.offerStart || e.startTime || '当日空档' }} · {{ staffName(e.offerStaffId) }} {{ e.offerBed ? ' · 床位 ' + e.offerBed : '' }}</p>
            <small v-if="!e.canOffer || (!e.startTime && !e.offerStart)">{{ e.reasons.join('，') }}</small>
          </div>
          <p v-if="!matches.entries.length" class="empty">当日没有等待中的候补。</p>
        </template>
        <div v-else class="empty"><UiIcon name="calendar" :size="27"/><p>查询后可查看取消、改期释放的空档和匹配情况。</p></div>
      </section>
    </div>
  </section>
</template>

<style scoped>
.waitlist-page{color:#352330;overflow-wrap:anywhere}
.queue,.result-note{margin-bottom:16px}
.heading,h2,.statuses button,.dates,.lookup{display:flex;align-items:center;gap:10px}
.heading{justify-content:space-between;margin-bottom:16px}
h2 svg,.text-button,.empty svg{color:#923b51}
.statuses,.two-col,.fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:start}
.statuses{grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-bottom:12px}
.statuses button{justify-content:space-between;color:#675d66;background:#f6f6f8;border:1px solid transparent;border-radius:12px;padding:11px 17px}
.statuses button strong{font-size:24px;font-weight:600;color:#352330;line-height:1.3}
.statuses button[aria-pressed=true],.statuses button[aria-pressed=true] strong{color:#923b51;background:#fbf2f5;border-color:#e2c8d2}
.entries{max-height:342px;overflow:auto;scrollbar-width:thin}
.entry-row{display:grid;grid-template-columns:132px minmax(0,1fr) auto 62px;align-items:center;gap:20px;padding:12px 0}
.entry-row+.entry-row,.source{border-top:1px solid var(--color-border)}
.date{display:grid;gap:2px;background:#f6f6f8;color:#352330;padding:7px 10px;line-height:1.45}
.date:hover{background:#f8ecf1}
.date b{color:#923b51}
.date span,.waitlist-page small,.text-button{font-size:13px}
.waitlist-page small{display:block;color:var(--color-muted);margin-top:4px}
.entry-row summary{cursor:pointer}
.entry-row summary small{padding-left:15px}
.badge{font-size:12px;padding:4px 9px;border-radius:7px;background:#f1f1f4;color:#615d65;white-space:nowrap}
.badge[data-state=waiting]{background:#fbf3e5;color:#825620}
.badge[data-state=matched],.offer{background:#eaf5ef;color:#286854}
.offer{padding:8px 11px;border-radius:8px;margin-top:8px;font-size:13px}
.empty{background:#f6f6f8;color:var(--color-muted);padding:24px 14px;border-radius:12px;text-align:center;font-size:13px}
.match{scroll-margin-top:90px}
.wide{grid-column:1/-1}
.lookup{align-items:end;margin-bottom:16px}
.lookup label{margin-bottom:0;flex:1;min-width:0}
.lookup button{white-space:nowrap}
.dates{flex-wrap:wrap;margin-bottom:15px;gap:7px;max-height:120px;overflow:auto}
.dates button{padding:9px 12px}
.source{padding:13px 0;margin-top:10px}
@media(max-width:1020px){.two-col{grid-template-columns:minmax(0,1fr)}.entry-row{gap:13px}}
@media(max-width:620px){
 .waitlist-page .panel{padding:16px}
 .statuses{gap:5px}.statuses button{flex-direction:column;gap:3px;font-size:12px;padding:10px 0}.statuses button strong{font-size:21px}
 .entry-row{grid-template-columns:96px minmax(0,1fr) auto;gap:8px 10px}
 .entry-row details{grid-column:2/-1;grid-row:1}.entry-row .badge{justify-self:center}.entry-row .secondary{grid-column:3;padding:7px 13px}
 .date{padding:7px 4px}.date span{font-size:12px}
 .fields{grid-template-columns:minmax(0,1fr);gap:0}
 .lookup button{font-size:13px;padding:12px}
}
</style>
