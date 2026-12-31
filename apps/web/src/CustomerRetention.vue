<script setup lang="ts">
import { computed, nextTick, ref, onMounted } from 'vue'
import { api, newKey, fen } from './api'

import CustomerBenefits from './CustomerBenefits.vue'
import VisitTimeline from './VisitTimeline.vue'
import UiIcon from './UiIcon.vue'

type Customer = {
  id: string; name: string; lastVisitDate?: string; balanceFen?: number; riskLevel: string; denied: boolean
}
type FollowUp = {
  id: string; customer: string; customerName: string; summary: string; kind: string
  status: string; dueDate?: string; outcome?: string; nextAppointment?: string
}
const props = defineProps<{
  token: string; canManage: boolean; canView: boolean; services?: {id: string; name: string}[]
}>()
const loading = ref(false), error = ref(''), notice = ref('')
const customers = ref<Customer[]>([]), risks = ref<any>(null), suggestions = ref<any>(null), followUps = ref<FollowUp[]>([])
const feedback = ref<Array<{appointment:string;name:string;service:string;rating:number;comment:string}>>([])
const outcomeNames:Record<string,string>={unreached:'未联系到',contacted:'已联系',interested:'有意复约',declined:'暂不需要'}
const results = ref<Record<string,string>>({})
const selected = ref<Customer | null>(null), profile = ref<any>(null), history = ref<any>(null)
const prefsForm = ref({ allowMarketing: false, denied: false, manualTakeover: false, note: '' })
const fuForm = ref({ customer: '', kind: 'recall', dueDate: '', summary: '', note: '' })

async function load() {
  loading.value = true; error.value = ''
  try {
    const [c, r, s, f, reviews] = await Promise.all([
      api(props.token, '/customers'), api(props.token, '/retention/risks'),
      api(props.token, '/retention/suggestions'), api(props.token, '/follow-ups'), api(props.token, '/journey/feedback'),
    ])
    customers.value = c; risks.value = r; suggestions.value = s; followUps.value = f; feedback.value=reviews
    if (selected.value) selected.value = customers.value.find(x => x.id === selected.value?.id) || null
  } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

async function act(fn: () => Promise<void>) {
  if (loading.value) return
  error.value = ''; notice.value = ''; loading.value = true
  try { await fn() } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

async function selectCustomer(c: Customer) {
  if(loading.value) return
  await act(async () => {
    selected.value = c
    profile.value = history.value = null
    const [p, h] = await Promise.all([api(props.token, `/customers/${encodeURIComponent(c.id)}/profile`), api(props.token, `/customers/${encodeURIComponent(c.id)}/history`)])
    if (p.id !== c.id || h.customer !== c.id) throw new Error('请重新选择顾客')
    profile.value = p; history.value = h
    prefsForm.value = { allowMarketing: !!p.contactPrefs?.allowMarketing, denied: !!p.contactPrefs?.denied, manualTakeover: !!p.contactPrefs?.manualTakeover, note: p.contactPrefs?.note || '' }
    if (!fuForm.value.summary && !fuForm.value.note) fuForm.value.customer = c.id
  })
}

async function savePrefs() { const customer = selected.value; if (loading.value || !customer || customer.id!==profile.value?.id) return; await act(async () => {
  const payload = { ...prefsForm.value, allowMarketing: prefsForm.value.denied ? false : prefsForm.value.allowMarketing }
  const r = await api(props.token, `/customers/${encodeURIComponent(customer.id)}/contact-prefs`, payload)
  prefsForm.value = { allowMarketing: !!r.contactPrefs.allowMarketing, denied: !!r.contactPrefs.denied, manualTakeover: !!r.contactPrefs.manualTakeover, note: r.contactPrefs.note || '' }
  notice.value = '联系许可已保存'; await load(); if (selected.value) await selectCustomer(selected.value)
}) }

async function createFollowUp() { await act(async () => {
  const customer = fuForm.value.customer
  await api(props.token, '/follow-ups', { customer, kind: fuForm.value.kind, dueDate: fuForm.value.dueDate || null, summary: fuForm.value.summary, note: fuForm.value.note, requestKey: newKey('fu') })
  notice.value = '随访草稿已创建（仅站内待确认，不外发）'; fuForm.value.summary = ''; fuForm.value.note = ''; taskFilter.value = ''; await load()
}) }

async function fuAction(id: string, action: 'confirm' | 'cancel') { await act(async () => {
  await api(props.token, `/follow-ups/${id}/${action}`, { note: action === 'confirm' ? '站内确认' : '取消' })
  notice.value = action === 'confirm' ? '随访已确认' : '随访已取消'; await load()
}) }

async function recordResult(id:string){
  const outcome=results.value[id]
  if(loading.value||!outcome||!window.confirm('确认登记实际结果为「'+outcomeNames[outcome]+'」？不会发送消息。'))return
  await act(async()=>{
    await api(props.token,'/follow-ups/'+id+'/outcome',{outcome,confirmed:true})
    notice.value='已保存随访结果。'
    await load()
  })
}

const group = ref(''), search = ref(''), taskFilter = ref('')
const detail = ref<HTMLElement>(), records = ref<HTMLElement>(), roster = ref<HTMLElement>()
const kinds: Record<string,string> = { recall: '复约提醒', care: '护理回访', manual: '人工随访' }
const taskStates: Record<string,string> = {
  draft: '待确认', confirmed: '待登记结果', done: '已登记', cancelled: '已取消', ignored: '已忽略',
}
const riskLabels: Record<string,string> = { ok:'正常', watch:'关注', risk:'风险', churn:'流失', none:'未到店' }
const total = computed(() => Object.values<number>(risks.value?.counts || {}).reduce((sum,n) => sum + n,0))
const segments = computed(() => {
  const thresholds = risks.value?.thresholds
  if (!thresholds) return []
  const { watchDays, riskDays, churnDays } = thresholds
  const ranges = [
    ['ok', watchDays + ' 天内', '#34755f'], ['watch', watchDays + '–' + (riskDays-1) + ' 天', '#bd8544'],
    ['risk', riskDays + '–' + (churnDays-1) + ' 天', '#c06a79'], ['churn', churnDays + ' 天及以上', '#81344b'],
    ['none', '无到店记录', '#c4c2cc'],
  ]
  let end = 0
  return ranges.map(([id,range,color]) => {
    const count = risks.value.counts[id] || 0
    const start = end
    end += total.value ? count * 100 / total.value : 0
    return { id, range, count, color, stop: color + ' ' + start + '% ' + end + '%' }
  })
})
const ring = computed(() => total.value ? 'conic-gradient(' + segments.value.map(s=>s.stop).join(',') + ')' : '#ecebf0')
const visibleCustomers = computed(() => customers.value.filter(c => (!group.value || c.riskLevel === group.value)
  && [c.name, c.id].some(value => value.toLowerCase().includes(search.value.trim().toLowerCase()))))
const customerById = computed(() => new Map(customers.value.map(c => [c.id, c])))
const denied = computed(() => !!customerById.value.get(fuForm.value.customer)?.denied)
const taskState = (item: FollowUp) => item.outcome ? 'done' : item.status
const visibleTasks = computed(() => followUps.value.filter(f => !taskFilter.value || taskState(f) === taskFilter.value))
const taskGroups = computed(() => ['draft','confirmed','done'].map(id => ({
  id, count: followUps.value.filter(f => taskState(f) === id).length,
})))
function filterGroup(id: string) {
  group.value = group.value === id ? '' : id
  search.value = ''
  if (!loading.value && selected.value && group.value && selected.value.riskLevel !== group.value) selected.value = null
  if (window.matchMedia('(max-width: 900px)').matches) roster.value?.scrollIntoView({block:'start'})
}
function showTasks(id: string) {
  taskFilter.value = id
  records.value?.scrollIntoView({block:'start'})
}
async function openProfile(id: string) {
  const customer = customerById.value.get(id)
  if (!customer || loading.value) return
  await selectCustomer(customer)
  await nextTick()
  detail.value?.scrollIntoView({block:'nearest'})
}
onMounted(load)
</script>

<template>
  <section class="retention">
    <div class="page-heading">
      <span class="eyebrow">顾客留存</span>
      <h1>客户经营</h1>
      <p>按最近到店时间查看顾客，跟进前请先核对联系许可。</p>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>
    <p v-if="loading && !risks" role="status" class="subtle">正在读取本店顾客…</p>

    <div v-if="risks" class="overview">
      <section class="panel">
        <div class="heading"><h2><UiIcon name="chart"/>到店分布</h2><span>截至 {{ risks.date }}</span></div>
        <div class="distribution">
          <button class="ring" :style="{background:ring}" aria-label="查看全部顾客" @click="filterGroup('')">
            <span><strong>{{ total }}</strong>本店顾客</span>
          </button>
          <div class="legend">
            <button v-for="s in segments" :key="s.id" :aria-pressed="s.id===group" @click="filterGroup(s.id)">
              <i :style="{background:s.color}"></i><b>{{ riskLabels[s.id] }}</b><span>{{ s.range }}</span><b>{{ s.count }} 位</b>
            </button>
          </div>
        </div>
      </section>
      <section class="panel follow-overview">
        <div class="heading"><h2><UiIcon name="task"/>随访进度</h2><button class="text-button" @click="showTasks('')">全部记录 <UiIcon name="arrow" :size="15"/></button></div>
        <div class="counts">
          <button v-for="item in taskGroups" :key="item.id" @click="showTasks(item.id)">
            <strong>{{ item.count }}</strong><span>{{ taskStates[item.id] }}</span>
          </button>
        </div>
        <p>登记「有意复约」后，30 天内的下一次自助预约会关联到随访记录。</p>
      </section>
    </div>

    <div class="two-col">
      <section ref="roster" class="panel">
        <div class="heading"><h2><UiIcon name="users"/>本店顾客 <span>{{ visibleCustomers.length }} 位</span></h2><button class="text-button" :disabled="loading" @click="load">刷新</button></div>
        <div class="search">
          <input v-model="search" type="search" placeholder="搜索顾客姓名或编号" aria-label="搜索本店顾客">
          <button v-if="group" class="secondary" @click="filterGroup('')">{{ riskLabels[group] }} ×</button>
        </div>
        <div class="roster">
          <button v-for="c in visibleCustomers" :key="c.id" class="customer" :disabled="loading" :aria-pressed="selected?.id===c.id" @click="openProfile(c.id)">
            <span class="avatar">{{ c.name.slice(0,1) }}</span>
            <span><b>{{ c.name }}</b><small>{{ c.lastVisitDate ? '上次 ' + c.lastVisitDate : '暂无到店记录' }}</small></span>
            <span class="money">¥{{ fen(c.balanceFen) }}<small>{{ c.denied ? '已拒联' : '余额' }}</small></span>
            <span class="badge" :data-state="c.riskLevel">{{ riskLabels[c.riskLevel] }}</span>
            <UiIcon name="chevron" :size="15"/>
          </button>
        </div>
        <p v-if="!visibleCustomers.length && !loading" class="empty">暂无符合条件的顾客。</p>
      </section>
      <section ref="detail" class="panel detail">
        <div class="heading">
          <h2><UiIcon name="heart"/>客户画像</h2>
          <button v-if="selected" class="text-button" :disabled="loading" @click="selected=null">收起</button>
        </div>
        <template v-if="profile && profile.id === selected?.id">
          <div class="identity-line"><b>{{ profile.name }}</b><span class="badge" :data-state="profile.riskLevel">{{ riskLabels[profile.riskLevel] }}</span><span>{{ profile.lastVisitDate ? '距上次到店 ' + profile.daysSinceLastVisit + ' 天' : '暂无到店记录' }}</span></div>
          <div class="amounts">
            <span>余额<b>¥{{ fen(profile.balanceFen) }}</b></span>
            <span>实收<b>¥{{ fen(profile.money?.paidFen) }}</b></span>
            <span>实退<b>¥{{ fen(profile.money?.refundedFen) }}</b></span>
          </div>
          <CustomerBenefits :cards="profile.cards || []" :services="services" :today="risks?.date"/>
          <details open>
            <summary>联系许可与拒联</summary>
            <template v-if="canManage">
              <label class="check"><input v-model="prefsForm.allowMarketing" type="checkbox" :disabled="prefsForm.denied">允许营销联系</label>
              <label class="check"><input v-model="prefsForm.denied" type="checkbox" @change="prefsForm.denied && (prefsForm.allowMarketing = false)">顾客拒联（不可生成或确认随访）</label>
              <label class="check"><input v-model="prefsForm.manualTakeover" type="checkbox">人工接管中</label>
              <label>备注<input v-model="prefsForm.note" maxlength="300"></label>
              <button :disabled="loading" @click="savePrefs">保存联系许可</button>
            </template>
            <p v-else class="subtle">{{ prefsForm.denied ? '已拒联' : prefsForm.allowMarketing ? '允许营销联系' : '仅必要联络' }} · 当前身份只读</p>
          </details>
          <h3>到店与服务历史</h3>
          <VisitTimeline :key="profile.id" :appointments="history?.appointments || []"/>
        </template>
        <p v-else-if="loading && selected" class="empty">正在读取顾客档案…</p>
        <div v-else class="empty"><UiIcon name="users" :size="28"/><p>选择顾客，查看权益、联系许可和到店记录。</p></div>
        <h3>留存建议</h3>
        <button v-for="s in suggestions?.suggestions || []" :key="s.customer" class="suggestion" :disabled="loading" @click="openProfile(s.customer)">
          <span><b>{{ s.name }} · {{ riskLabels[s.riskLevel] }} · {{ s.daysSinceLastVisit }} 天</b><small>{{ s.suggestion }}</small></span>
          <UiIcon name="chevron" :size="15"/>
        </button>
        <p v-if="!suggestions?.suggestions.length" class="subtle">暂无需要提示的顾客。</p>
      </section>
    </div>

    <div class="two-col">
      <section class="panel">
        <div class="heading"><h2><UiIcon name="chat"/>随访草稿</h2><span>仅站内记录，不外发</span></div>
        <template v-if="canManage">
          <label>顾客<select v-model="fuForm.customer">
            <option disabled value="">请选择顾客</option>
            <option v-for="c in customers" :key="c.id" :value="c.id">{{ c.name }}（{{ c.id }}）{{ c.denied ? ' · 已拒联' : '' }}</option>
          </select></label>
          <p v-if="denied" class="error">顾客已登记拒联，无法创建随访。</p>
          <div class="fields">
            <label>类型<select v-model="fuForm.kind"><option v-for="(name,id) in kinds" :key="id" :value="id">{{ name }}</option></select></label>
            <label>计划日期<input v-model="fuForm.dueDate" type="date" :min="risks?.date"></label>
          </div>
          <label>随访内容<input v-model="fuForm.summary" maxlength="500" placeholder="必填"></label>
          <label>备注<input v-model="fuForm.note" maxlength="300"></label>
          <button :disabled="loading || denied || !fuForm.customer || !fuForm.summary.trim()" @click="createFollowUp">创建随访草稿</button>
        </template>
        <p v-else class="subtle">当前身份只读。</p>
      </section>
      <section ref="records" class="panel">
        <div class="heading">
          <h2><UiIcon name="task"/>随访记录</h2>
          <select v-model="taskFilter" aria-label="随访状态">
            <option value="">全部状态</option>
            <option v-for="(name,id) in taskStates" :key="id" :value="id">{{ name }}</option>
          </select>
        </div>
        <article v-for="f in visibleTasks" :key="f.id" class="record">
          <div class="heading"><b>{{ f.customerName || f.customer }} · {{ kinds[f.kind] }}</b><span class="badge" :data-state="taskState(f)">{{ taskStates[taskState(f)] }}</span></div>
          <p>{{ f.summary }}</p>
          <small>计划日期　{{ f.dueDate || '待定' }}</small>
          <p v-if="f.outcome" class="outcome">{{ outcomeNames[f.outcome] }} <span v-if="f.nextAppointment"> · 后续预约 {{ f.nextAppointment }}</span></p>
          <template v-if="canManage">
            <div v-if="f.status==='confirmed' && !f.outcome" class="actions">
              <select v-model="results[f.id]" aria-label="随访结果">
                <option disabled :value="undefined">选择实际结果</option>
                <option v-for="(label,key) in outcomeNames" :key="key" :value="key">{{label}}</option>
              </select>
              <button class="secondary" :disabled="loading || !results[f.id]" @click="recordResult(f.id)">登记结果</button>
            </div>
            <div v-if="f.status==='draft'" class="actions">
              <button class="secondary" :disabled="loading || customerById.get(f.customer)?.denied" @click="fuAction(f.id,'confirm')">确认</button>
              <button class="secondary" :disabled="loading" @click="fuAction(f.id,'cancel')">取消</button>
              <span v-if="customerById.get(f.customer)?.denied">顾客已拒联</span>
            </div>
          </template>
        </article>
        <p v-if="!visibleTasks.length" class="empty">暂无{{ taskStates[taskFilter] || '' }}随访记录。</p>
      </section>
    </div>
    <section class="panel">
      <div class="heading"><h2><UiIcon name="heart"/>服务反馈</h2><span>{{ feedback.length }} 条</span></div>
      <p v-if="!feedback.length" class="subtle">暂时没有评价。</p>
      <article v-for="item in feedback" :key="item.appointment" class="record">
        <div class="heading"><b>{{ item.name }} · {{ item.service }}</b><span class="badge" data-state="done">{{ item.rating }} 分</span></div>
        <p>{{ item.comment || '仅评分' }}</p>
      </article>
    </section>
  </section>
</template>

<style scoped>
.retention{display:grid;grid-template-columns:minmax(0,1fr);gap:16px;color:#352330;overflow-wrap:anywhere}
.retention .page-heading,.retention .result-note{margin:0}
.retention .panel{min-width:0;scroll-margin-top:90px}
.two-col,.overview,.fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:start}
.overview{grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);align-items:stretch}
.heading,h2,.distribution,.legend button,.search,.identity-line,.suggestion,.actions,.check{display:flex;align-items:center;gap:10px}
.heading,.suggestion{justify-content:space-between}
.heading{margin-bottom:16px;flex-wrap:wrap}
.heading>span,h2 span,.retention small,.identity-line span{font-size:13px;color:var(--color-muted);font-weight:400}
.heading select{width:auto;font-size:13px;padding:8px 12px}
h2 svg,.text-button,.empty svg{color:#923b51}
.text-button,.secondary{font-size:13px}
.distribution{gap:clamp(18px,3vw,52px)}
.ring,.legend button,.counts button,.customer,.suggestion{color:inherit;background:transparent;box-shadow:none;text-align:left}
.ring{width:clamp(112px,12vw,156px);aspect-ratio:1;padding:14px;border-radius:50%;flex:none}
.ring span{width:100%;height:100%;border-radius:50%;background:white;display:grid;place-content:center;text-align:center;font-size:13px;color:var(--color-muted)}
.ring strong,.counts strong{font-size:29px;line-height:1.35;color:#352330;font-weight:600;font-variant-numeric:tabular-nums}
.legend{flex:1}
.legend button{width:100%;padding:6px 8px;font-size:13px;justify-content:flex-start;gap:9px}
.legend button span{color:var(--color-muted)}
.legend button b:last-child{margin-left:auto}
.legend i{width:9px;height:9px;border-radius:50%;flex:none}
.legend button:hover,.legend button[aria-pressed=true],.customer[aria-pressed=true],.customer:hover,.suggestion:hover,.counts button:hover{background:#f8eef2}
.follow-overview{display:flex;flex-direction:column}
.counts,.amounts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));align-items:center;flex:1;gap:6px}
.counts button{flex-direction:column;align-items:flex-start;padding:13px 12px;gap:2px;font-size:13px;background:#f6f6f8}
.counts button:first-child strong,.actions span{color:#923b51}
.counts button:last-child strong,.outcome{color:#286854}
.follow-overview p{color:var(--color-muted);font-size:13px;margin-top:15px}
.search{margin-bottom:10px}
.search button,.actions button{white-space:nowrap}
.roster{max-height:395px;overflow-y:auto;scrollbar-width:thin}
.customer{display:grid;grid-template-columns:auto minmax(0,1fr) minmax(48px,.65fr) auto auto;width:100%;gap:12px;padding:13px 9px}
.customer+.customer,.record+.record,.suggestion+.suggestion{border-top:1px solid var(--color-border)}
.customer:focus-visible{outline-offset:-3px}
.customer small,.suggestion small,.record small{display:block;margin-top:3px}
.money{text-align:right;font-variant-numeric:tabular-nums}
.avatar{display:grid;place-items:center;width:36px;height:36px;border-radius:50%;background:#f3e8ed;color:#923b51;font-weight:600}
.retention .badge{padding:4px 8px;border-radius:7px;font-size:12px;background:#f1f1f4;color:#605b64}
.retention [data-state=ok],.retention [data-state=done]{background:#eaf5ef;color:#286854}
.retention [data-state=watch],.retention [data-state=draft]{background:#fbf3e5;color:#825620}
.retention :is([data-state=risk],[data-state=churn],[data-state=confirmed]){background:#f8edf1;color:#923b51}
.identity-line{flex-wrap:wrap}
.identity-line b{font-size:17px}
.amounts,.empty{background:#f6f6f8;border-radius:12px;padding:16px;font-size:13px;color:var(--color-muted);margin:12px 0}
.amounts span b{display:block;margin-top:4px;font-size:16px;color:#352330}
.empty{text-align:center;padding:28px 10px;margin-bottom:0}
.detail h3,.detail summary{margin:20px 0 10px;padding-top:16px;border-top:1px solid var(--color-border);font-weight:600;font-size:15px}
.detail summary{cursor:pointer}
.check{margin-bottom:10px}
.check input{width:16px;height:16px;margin:0;accent-color:#923b51}
.suggestion{width:100%;padding:11px 6px}
.record{padding:13px 0}
.record .heading{margin-bottom:4px}
.record .outcome{margin-top:8px}
.actions{margin-top:12px}
.actions select{max-width:190px}
.fields{gap:12px}
@media(max-width:1020px){.overview,.two-col{grid-template-columns:minmax(0,1fr)}.counts button{align-items:center}.distribution{justify-content:space-evenly}.legend{max-width:420px}}
@media(max-width:600px){
 .retention,.two-col,.overview{gap:12px}
 .retention .panel{padding:16px}
 .ring{width:96px;padding:10px}
 .distribution{gap:10px}
 .legend button{gap:5px;padding:7px 0;font-size:12px}
 .legend i{width:7px;height:7px}
 .legend button span{font-size:12px}
 .counts button{padding:9px 3px}
 .customer{padding:12px 4px;gap:8px;grid-template-columns:minmax(0,1fr) minmax(50px,.6fr) auto auto}
 .customer .avatar{display:none}
 .amounts{padding:12px}
 .amounts span b{font-size:14px}
 .fields{grid-template-columns:minmax(0,1fr);gap:0}
}
@media(max-width:373px){.ring{width:78px;padding:8px}.ring strong{font-size:24px}.ring span{font-size:11px}.legend button span{display:none}}
</style>

