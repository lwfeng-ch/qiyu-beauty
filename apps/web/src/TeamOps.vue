<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { api, fen, newKey } from './api'
import UiIcon from './UiIcon.vue'

type Tab = 'shifts' | 'handover' | 'workflow' | 'dispatch' | 'commission' | 'stock'
type Action = 'accept' | 'approve' | 'reject' | 'complete' | 'cancel'
interface Interval { start: string; end: string }
interface Hours { opens: string; closes: string; step: number }
interface Plan { intervals: Interval[]; leave: boolean }
interface Employee extends Plan {
  id: string; name: string; before: string; completed: number; eligible: number; basis: string
}
interface Visit extends Interval { id: string; name: string; staff: string; revision: number }
interface Grant { managerId: string; allow: boolean; version: number }
interface Suggestion { runId: string; nodeId: string; flow: string; label: string; time: string }
interface Item {
  id: string; version: number; status: string; kind: string; title: string; note: string
  day?: string; before?: Plan; other?: Plan; receipt: string; actions: Action[]
  count?: number; unitFen?: number; amountFen?: number; stale?: boolean; staff?: string
  runId?: string; flow?: string; nodeId?: string; updated: string; appointment?: string
  template?: Hours; incoming?: boolean
}
interface Board {
  day: string; today: string; manager: boolean; store: Hours & { name: string }
  people: Employee[]; peers: { id: string; name: string }[]; visits: Visit[]; items: Item[]; handover: string[]
  workflow: boolean; suggestions: Suggestion[]; branches: Record<string, string>; admin: boolean; grants: Grant[]
  balances: Record<string, number>; movements: { item: string; delta: number; balance: number; time: string }[]
  canCommission: boolean
}
interface Review { path: string; body: Record<string, unknown>; title: string; text: string; receipt?: boolean }

const props = defineProps<{ token: string; role: string }>()
const data = ref<Board>()
const tab = ref<Tab>('shifts')
const loading = ref(false)
const error = ref('')
const notice = ref('')
const dialog = ref<HTMLDialogElement>()
const review = ref<Review>()
const receipt = ref('')
const requestKind = ref<'leave' | 'swap'>('leave')
const employeeId = ref('')
const peer = ref('')
const start = ref('')
const end = ref('')
const rest = ref(false)
const reason = ref('')
const visitId = ref('')
const handover = ref('')
const selected = ref(0)
const assignee = ref('')
const branch = ref('')
const taskNote = ref('')
const dispatchNote = ref('')
const attachHours = ref(false)
const managerId = ref('')
const scopeReason = ref('')
const itemName = ref('')
const quantity = ref(1)
const direction = ref('in')
const rate = ref('')
const labels: Record<Action, string> = {
  accept: '核对无误', approve: '审批通过', reject: '退回', complete: '确认办结', cancel: '撤销',
}
const statuses: Record<string, string> = {
  pending: '待办理', offered: '待员工核对', approved: '已批准', rejected: '已退回',
  cancelled: '已撤销', completed: '已办结',
}
const tabs: { id: Tab; label: string; icon: string }[] = [
  { id: 'shifts', label: '排班与申请', icon: 'calendar' },
  { id: 'handover', label: '服务交接', icon: 'users' },
  { id: 'workflow', label: '站内任务', icon: 'task' },
  { id: 'dispatch', label: '连锁协作', icon: 'store' },
  { id: 'commission', label: '业绩与提成', icon: 'chart' },
  { id: 'stock', label: '耗材', icon: 'bag' },
]
const sections = computed(() => tabs.filter(t => data.value?.manager
  ? t.id !== 'workflow' || data.value.workflow
  : !['dispatch', 'stock'].includes(t.id)))
const dated = computed(() => ['shifts', 'handover', 'commission'].includes(tab.value))
const person = computed(() => data.value?.people.find(p => p.id === employeeId.value))
const visit = computed(() => data.value?.visits.find(v => v.id === visitId.value))
const suggestion = computed(() => data.value?.suggestions?.[selected.value])
const grant = computed(() => data.value?.grants?.find(g => g.managerId === managerId.value))
const canClaim = computed(() => person.value?.eligible && !data.value?.items.some(x =>
  x.kind === 'commission' && x.staff === employeeId.value && !['rejected', 'cancelled'].includes(x.status)))
function section(item: Item) { return ['leave', 'swap'].includes(item.kind) ? 'shifts' : item.kind === 'assignment' ? 'workflow' : item.kind }
function actionable(item: Item) { return item.actions.some(a => a !== 'cancel') || item.stale }
function count(id: Tab) { return data.value?.items.filter(x => section(x) === id && actionable(x)).length }
const items = computed(() => (data.value?.items || []).filter(x => section(x) === tab.value)
  .sort((a, b) => Number(!!actionable(b)) - Number(!!actionable(a))))
function display(plan: Plan) {
  if (plan.leave) return '休假'
  return plan.intervals.map(x => x.start + '–' + x.end).join(' / ') || '未排班'
}
function name(id: string) { return data.value?.people.find(x => x.id === id)?.name || id }
function stamp(iso: string) { return iso.slice(5, 16).replace('T', ' ') }
function minutes(t: string) { return Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5)) }
function position(x: Interval) {
  const open = minutes(data.value!.store.opens)
  const span = minutes(data.value!.store.closes) - open
  const pct = (t: string) => Math.min(100, Math.max(0, 100 * (minutes(t) - open) / span))
  return { left: pct(x.start) + '%', width: (pct(x.end) - pct(x.start)) + '%' }
}
function choose(p: Employee) {
  employeeId.value = p.id
  start.value = p.intervals[0]?.start || data.value!.store.opens
  end.value = p.intervals[0]?.end || data.value!.store.closes
  rest.value = p.leave
  rate.value = ''
}

let sequence = 0
async function load(day = '', saved = false) {
  const seq = ++sequence
  error.value = ''
  notice.value = ''
  loading.value = true
  try {
    const next: Board = await api(props.token, '/team-ops' + (day ? '?day=' + day : ''))
    if (seq !== sequence) return
    data.value = next
    const member = next.people.find(x => x.id === employeeId.value) || next.people[0]
    if (member) choose(member)
    if (!next.people.some(x => x.id === assignee.value)) assignee.value = next.people[0]?.id || ''
    peer.value = next.peers[0]?.id || ''
    visitId.value = next.visits[0]?.id || ''
    handover.value = next.handover[0]
    selected.value = 0
    branch.value = Object.keys(next.branches || {})[0] || ''
    if (saved) notice.value = '已保存，当前记录已更新。'
  } catch (e) {
    if (seq !== sequence) return
    data.value = undefined
    error.value = (saved ? '已经保存，刷新时遇到问题。' : '') + (e instanceof Error ? e.message : '读取失败，请重试')
  } finally {
    if (seq === sequence) loading.value = false
  }
}
function clearForms() {
  reason.value = dispatchNote.value = taskNote.value = managerId.value = scopeReason.value = itemName.value = ''
  rate.value = ''
  quantity.value = 1
  requestKind.value = 'leave'
  attachHours.value = false
  direction.value = 'in'
}
watch(() => props.token, () => {
  dialog.value?.close()
  review.value = data.value = undefined
  employeeId.value = assignee.value = ''
  tab.value = 'shifts'
  clearForms()
  void load()
}, { immediate: true })
onBeforeUnmount(() => { sequence++ })
async function check(path: string, body: Record<string, unknown>, title: string, text: string, needsReceipt = false) {
  review.value = { path, body, title, text, receipt: needsReceipt }
  error.value = notice.value = receipt.value = ''
  await nextTick()
  dialog.value?.showModal()
}
async function save() {
  if (!review.value || loading.value) return
  const seq = ++sequence
  loading.value = true
  error.value = ''
  const pending = review.value
  try {
    await api(props.token, '/team-ops/' + pending.path, {
      ...pending.body, confirmed: true, ...(pending.receipt ? { receipt: receipt.value } : {}),
    })
    if (seq !== sequence) return
    dialog.value?.close()
    review.value = undefined
    clearForms()
    await load(data.value?.day, true)
  } catch (e) {
    if (seq === sequence) error.value = e instanceof Error ? e.message : '处理失败，请刷新重试'
  } finally {
    if (seq === sequence) loading.value = false
  }
}
function shift() {
  const p = person.value!
  const day = data.value!.day
  const schedule = rest.value ? '休息' : start.value + '–' + end.value
  void check('shift', { day, staff: p.id, before: p.before, rest: rest.value,
    ...(rest.value ? {} : { start: start.value, end: end.value }) },
    '替换当日完整排班', `${day} · ${p.name}\n${display(p)} → ${schedule}\n已有预约如受影响，本次修改将被拦截。`)
}
function request() {
  const swap = requestKind.value === 'swap'
  const day = data.value!.day
  const who = data.value!.peers.find(x => x.id === peer.value)?.name
  void check('requests', { day, kind: requestKind.value, reason: reason.value, ...(swap ? { colleague: peer.value } : {}) },
    swap ? '申请互换全天班次' : '申请全天休假',
    `${day} · ${display(person.value!)}\n${swap ? '先请' + who + '确认，再由店长审批。' : '店长批准后生效。'}\n${reason.value}`)
}
function transfer() {
  const v = visit.value!
  void check('handover', { appointment: v.id, revision: v.revision, item: handover.value },
    '提交服务交接', `${v.start} · ${v.name}\n交给${data.value!.manager ? name(v.staff) : '店长'}核对「${handover.value}」`)
}
function assign() {
  const s = suggestion.value!
  void check('workflow', { runId: s.runId, nodeId: s.nodeId, staff: assignee.value, note: taskNote.value },
    '生成站内任务', `${s.flow} · ${s.label}\n交给${name(assignee.value)}\n${taskNote.value}\n仅创建待办，不会自动执行原建议或联系顾客。`)
}
function scope() {
  const allow = !grant.value?.allow
  void check('scope', { managerId: managerId.value, version: grant.value?.version || 1, allow, reason: scopeReason.value },
    allow ? '授权查看本店汇总' : '收回本店授权',
    `${managerId.value} · ${data.value!.store.name}\n${scopeReason.value}\n${allow
      ? '对方可看本店经营汇总。对方如是授权管理员，也可以发来站内事项。'
      : '对方将失去本店汇总权限，发来的未办事项会一并撤销。'}`)
}
function dispatch() {
  const { opens, closes, step } = data.value!.store
  const template = attachHours.value ? { opens, closes, step } : undefined
  const content = dispatchNote.value + (template ? '\n附本店营业模板 · ' + opens + '–' + closes + ' · 每 ' + step + ' 分钟可预约' : '')
  void check('dispatch', { store: branch.value, note: dispatchNote.value, template, requestKey: newKey('dispatch') },
    '发给' + data.value!.branches[branch.value], content)
}
function differences(hours: Hours) {
  const current = data.value!.store
  const result = []
  if (hours.opens !== current.opens) result.push('本店开门 ' + current.opens)
  if (hours.closes !== current.closes) result.push('本店打烊 ' + current.closes)
  if (hours.step !== current.step) result.push('本店预约间隔 ' + current.step + ' 分钟')
  return result.length ? result.join('，') + '。本店设置保持不变。' : '本店设置与模板一致。'
}
function commission() {
  const p = person.value!
  const day = data.value!.day
  const unitFen = Math.round(Number(rate.value) * 100)
  void check('commission', { day, staff: p.id, before: p.basis, count: p.eligible, unitFen },
    '发给员工核对', `${day} · ${p.name}\n${p.eligible} 次 × ¥${fen(unitFen)} = ¥${fen(p.eligible * unitFen)}\n员工确认后还需店长审批，不发薪。`)
}
function resolve(x: Item, action: Action) {
  const needs = action === 'complete' && x.kind !== 'handover'
  const info = [x.day, x.title, x.note, x.before && display(x.before), x.other && display(x.other),
    x.amountFen && '核算金额 ¥' + fen(x.amountFen)].filter(Boolean).join('\n')
  void check(x.id + '/resolve', { version: x.version, action }, labels[action], info, needs)
}
</script>

<template>
  <section class="team">
    <header class="between">
      <div><h1>{{ props.role === 'staff' ? '我的班次与协作' : '团队协作' }}</h1>
        <p>{{ data?.store.name }} · {{ props.role === 'staff' ? '核对班次、交接和待办' : '查看班次，处理门店和员工事项' }}</p></div>
      <div class="line">
        <input v-if="data && dated" type="date" aria-label="工作日期" :value="data.day" :disabled="loading"
          @change="load(($event.target as HTMLInputElement).value)" />
        <button v-if="data && dated && data.day !== data.today" class="secondary" :disabled="loading" @click="load()">今天</button>
        <button class="secondary" :disabled="loading" @click="load(data?.day)">{{ loading ? '读取中' : '刷新' }}</button>
      </div>
    </header>
    <p v-if="error && !review" role="alert" class="error">{{ error }}</p>
    <p v-if="notice" class="ok" role="status">{{ notice }}</p>
    <template v-if="data">
      <nav class="line" aria-label="协作分类">
        <button v-for="t in sections" :key="t.id" :aria-pressed="tab===t.id" :disabled="loading"
          @click="tab=t.id; notice=''"><UiIcon :name="t.icon" :size="16"/>{{ t.label }}<b v-if="count(t.id)">{{ count(t.id) }}</b></button>
      </nav>
      <fieldset :disabled="loading">
        <template v-if="tab==='shifts'">
          <article class="panel">
            <div class="between"><h2>{{ data.day }} 班表</h2>
              <small><i class="swatch"></i>在班　<i class="swatch visit"></i>已约</small></div>
            <div class="axis"><small>{{ data.store.opens }}</small><small>营业时段</small><small>{{ data.store.closes }}</small></div>
            <button v-for="p in data.people" :key="p.id" class="employee" :aria-pressed="p.id===employeeId" @click="choose(p)">
              <strong>{{ p.name }}</strong>
              <span class="track">
                <template v-if="!p.leave"><i v-for="x in p.intervals" :key="x.start" :style="position(x)"></i></template>
                <i v-for="x in data.visits.filter(v=>v.staff===p.id)" :key="x.id" class="visit" :style="position(x)" :title="x.name"></i>
              </span>
              <span>{{ display(p) }}</span>
            </button>
            <p v-if="!data.people.length">本店暂无在岗员工。</p>
            <p v-else-if="data.day < data.today">过去的班次仅可查看。</p>
            <form v-else-if="data.manager && person" class="line" @submit.prevent="shift">
              <label>{{ person.name }} 的班次<select v-model="rest"><option :value="false">在班</option><option :value="true">休息</option></select></label>
              <template v-if="!rest">
                <label>上班<input v-model="start" type="time" :min="data.store.opens" :max="data.store.closes" required /></label>
                <label>下班<input v-model="end" type="time" :min="start" :max="data.store.closes" required /></label>
              </template>
              <button>核对排班</button>
            </form>
            <form v-else-if="person && !person.leave && person.intervals.length" class="line" @submit.prevent="request">
              <label>申请类型<select v-model="requestKind"><option value="leave">全天请假</option><option value="swap">互换班次</option></select></label>
              <label v-if="requestKind==='swap'">换班同事<select v-model="peer" required>
                <option v-for="p in data.peers" :key="p.id" :value="p.id">{{ p.name }}</option>
              </select></label>
              <label class="grow">事由<input v-model.trim="reason" required maxlength="160" placeholder="简述原因，避免填写隐私信息" /></label>
              <button>核对申请</button>
            </form>
          </article>
        </template>

        <article v-if="tab==='handover'" class="panel">
          <h2>本次服务交接</h2><p>仅店长和当次指派的美容师可见。改派、完成或取消后隐藏。</p>
          <form v-if="data.visits.length" class="line" @submit.prevent="transfer">
            <label class="grow">当日预约<select v-model="visitId" required>
              <option v-for="v in data.visits" :key="v.id" :value="v.id">{{ v.start }} · {{ v.name }} · {{ name(v.staff) }}</option>
            </select></label>
            <label>需要核对<select v-model="handover"><option v-for="h in data.handover" :key="h">{{ h }}</option></select></label>
            <button>核对交接</button>
          </form>
          <p v-else>当天没有可交接的预约。</p>
        </article>

        <article v-if="tab==='workflow' && data.manager" class="panel">
          <h2>从工作流建议创建任务</h2><p>只派发你填写的事项，不会自动预约、发布或发送消息。</p>
          <form v-if="suggestion" class="line" @submit.prevent="assign">
            <label class="grow">选择建议<select v-model="selected" required>
              <option v-for="(s,i) in data.suggestions" :key="i" :value="i">{{ stamp(s.time) }} · {{ s.flow }} · {{ s.label }} · {{ s.nodeId }}</option>
            </select></label>
            <label>负责人<select v-model="assignee" required><option v-for="p in data.people" :key="p.id" :value="p.id">{{ p.name }}</option></select></label>
            <label class="grow">办理要求<input v-model.trim="taskNote" maxlength="160" placeholder="仅写本次核对所需信息" required /></label>
            <button>核对派发</button>
          </form>
          <p v-else>暂无有效建议。请先在工作流中运行已发布的流程，再刷新这里。</p>
        </article>

        <template v-if="tab==='dispatch' && data.manager">
          <article v-if="data.admin" class="panel">
            <h2>派发经营事项</h2>
            <form v-if="branch" class="line" @submit.prevent="dispatch">
              <label>接收门店<select v-model="branch" required><option v-for="(label,id) in data.branches" :key="id" :value="id">{{ label }}</option></select></label>
              <label class="grow">经营事项<input v-model.trim="dispatchNote" required maxlength="160" placeholder="例如，复核明日早班候补情况，不要包含顾客信息" /></label>
              <button>核对派单</button>
            </form>
            <p v-else>暂无授权门店。请由对方门店授权管理员开放汇总范围。</p>
            <label v-if="branch" class="line attach"><input v-model="attachHours" type="checkbox"/>
              附本店营业模板 · {{ data.store.opens }}–{{ data.store.closes }} · 每 {{ data.store.step }} 分钟可预约
            </label>
          </article>
          <details v-if="data.admin" class="panel">
            <summary>管理本店汇总授权</summary>
            <p>只可授权同一企业其他门店的店长。撤权后对方将无法查阅本店简报。</p>
            <div v-if="data.grants.length" class="line">
              <button v-for="g in data.grants" :key="g.managerId" class="secondary" @click="managerId=g.managerId">{{ g.managerId }} · {{ g.allow ? '已授权' : '已撤回' }}</button>
            </div>
            <form class="line" @submit.prevent="scope">
              <label>对方店长编号<input v-model.trim="managerId" required maxlength="96" /></label>
              <label class="grow">原因<input v-model.trim="scopeReason" required maxlength="160" /></label>
              <button>{{ grant?.allow ? '收回授权' : '核对授权' }}</button>
            </form>
          </details>
        </template>

        <article v-if="tab==='commission'" class="panel">
          <h2>{{ data.day }} 完成量</h2>
          <p>按上海时间完成日计件。足额收款或扣次后计入，免单、退次、部分或全额退款均排除。仅核算，不发薪。</p>
          <div class="line">
            <button v-for="p in data.people" :key="p.id" class="stat" :aria-pressed="p.id===employeeId" @click="choose(p)">
              <strong>{{ p.name }}</strong><span>完成 {{ p.completed }} 次 · 可计 {{ p.eligible }} 次</span>
            </button>
          </div>
          <form v-if="data.canCommission && canClaim" class="line" @submit.prevent="commission">
            <label>{{ person?.name }} 每次提成（元）
              <input v-model="rate" type="number" min="0.01" max="100000" step="0.01" required inputmode="decimal"/>
            </label>
            <button>核算提成</button>
          </form>
          <p v-else-if="data.manager && !person?.eligible">所选员工当天没有可计件的已结算服务。</p>
        </article>

        <template v-if="tab==='stock' && data.manager">
          <article class="panel">
            <h2>本店耗材</h2>
            <div v-if="Object.keys(data.balances).length" class="line">
              <button v-for="(qty,key) in data.balances" :key="key" class="stat" :aria-pressed="itemName===key" @click="itemName=key">
                <strong>{{ key }}</strong>库存 {{ qty }} 件
              </button>
            </div>
            <p v-else>录入首批耗材后，这里会显示各品项余量。</p>
            <form class="line" @submit.prevent="check('stock',{item:itemName, quantity, direction, requestKey:newKey('stock')},
              direction==='in'?'确认入库':'确认领用', itemName+' · '+quantity+' 件')">
              <label class="grow">耗材名称<input v-model.trim="itemName" maxlength="40" required placeholder="如一次性毛巾" /></label>
              <label>操作<select v-model="direction"><option value="in">入库</option><option value="out">领用</option></select></label>
              <label>数量（件）<input v-model.number="quantity" type="number" min="1" max="1000000" step="1" required /></label>
              <button>核对变动</button>
            </form>
          </article>
          <article class="panel">
            <h2>最近出入库</h2>
            <div v-for="(m,i) in data.movements" :key="i" class="between entry-row">
              <b>{{ m.item }}</b><span>{{ m.delta>0 ? '入库' : '领用' }} {{ Math.abs(m.delta) }} 件 · 余 {{ m.balance }} 件</span><small>{{ stamp(m.time) }}</small>
            </div>
            <p v-if="!data.movements.length">暂无出入库记录。</p>
          </article>
        </template>

        <article v-if="tab!=='stock'" class="panel">
          <h2>{{ ({shifts:'全部请假与换班申请',handover:'当日交接记录',workflow:'站内任务与回执',dispatch:'门店事项与回执',commission:'当日提成审核'})[tab] }}</h2>
          <p v-if="!items.length">暂无记录。</p>
          <section v-for="x in items" :key="x.id" class="entry-row">
            <div class="between">
              <div class="line"><strong>{{ x.title }}</strong><span class="pill" :class="{pending:actionable(x)}">{{ x.stale ? '结算变动，需复核' : statuses[x.status] }}</span></div>
              <small>更新于 {{ stamp(x.updated) }}</small>
            </div>
            <p v-if="x.before">{{ x.day }} · {{ display(x.before) }}{{ x.other ? ' ⇄ ' + display(x.other) : '' }}</p>
            <p v-if="x.note">{{ x.note }}</p>
            <div v-if="x.template" class="compare">
              <b>营业模板 · {{ x.template.opens }}–{{ x.template.closes }} · 每 {{ x.template.step }} 分钟可预约</b>
              <p v-if="x.incoming">{{ differences(x.template) }}</p>
            </div>
            <p v-if="x.runId">{{ x.flow }} · 节点 {{ x.nodeId }} · 运行号 {{ x.runId }}</p>
            <p v-if="x.amountFen">{{ x.count }} 次 × ¥{{ fen(x.unitFen) }} = <b>¥{{ fen(x.amountFen) }}</b></p>
            <p v-if="x.receipt" class="ok">回执 · {{ x.receipt }}</p>
            <div v-if="x.actions.length" class="line">
              <button v-for="action in x.actions" :key="action" :class="['cancel','reject'].includes(action) ? 'secondary' : 'primary'" @click="resolve(x,action)">
                {{ action==='complete' && x.kind!=='handover' ? '填写回执' : labels[action] }}
              </button>
            </div>
          </section>
        </article>
      </fieldset>
    </template>
    <dialog ref="dialog" aria-labelledby="team-review" @cancel="loading && $event.preventDefault()" @close="review=undefined; error=''">
      <form v-if="review" @submit.prevent="save">
        <h2 id="team-review">{{ review.title }}</h2><p class="summary">{{ review.text }}</p>
        <label v-if="review.receipt">办理结果
          <textarea v-model.trim="receipt" maxlength="160" rows="3" required placeholder="简述处理结果，不要包含顾客信息"></textarea>
        </label>
        <p v-if="error" role="alert" class="error">{{ error }}</p>
        <div class="line"><button type="button" class="secondary" :disabled="loading" @click="dialog?.close()">返回</button>
          <button :disabled="loading || (review.receipt && !receipt)">{{ loading ? '保存中' : '确认提交' }}</button></div>
      </form>
    </dialog>
  </section>
</template>

<style scoped>
.team,fieldset{display:grid;gap:18px;min-width:0;border:0;margin:0;padding:0;overflow-wrap:anywhere}
.team{max-width:1100px;margin-inline:auto}
.team h1{font-size:24px;letter-spacing:-.03em}
.team h2,.team summary{font-size:17px;font-weight:620}
.team p,.team small{color:var(--color-muted);line-height:1.7}
.team p{margin-top:5px}
.team .panel{padding:22px;min-width:0;background:white;border:1px solid var(--color-border);border-radius:16px}
.team .between,.team .line{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.team .between{justify-content:space-between}
.team nav{gap:4px}
.team nav button,.team .stat,.team .employee{background:transparent;color:var(--color-muted);box-shadow:none;border:1px solid transparent}
.team button{min-height:41px;max-width:100%;font-size:14px;white-space:normal;box-shadow:none}
.team nav button{padding:9px 13px}
.team nav [aria-pressed=true],.team button.primary{background:var(--color-cta);color:white}
.team nav button:hover:not([aria-pressed=true]){background:white}
.team nav b{background:white;color:var(--color-cta);padding:1px 6px;border-radius:8px}
.team .panel>.line,.team .entry-row>.line{margin-top:14px}
.team form.line{align-items:flex-end}
.team label{display:grid;gap:6px;font-size:13px;min-width:0;max-width:100%;margin:0;color:#504950}
.team .grow{flex:1 1 220px}
.team input,.team select,.team textarea{min-height:42px;max-width:100%;min-width:0;width:100%;font-size:14px;padding:9px 11px;border:1px solid var(--color-border);border-radius:9px;background:white;color:var(--color-text)}
.team input[type=date]{width:auto}
.team input[type=number]{max-width:165px}
.team .attach input{width:18px;height:18px;min-height:0;accent-color:var(--color-cta)}
.team .compare{background:#f7f5f7;font-size:13px;padding:12px;margin-top:10px;border-radius:9px}
.team summary{cursor:pointer}
.team .employee,.team .axis{display:grid;grid-template-columns:90px 1fr 135px;gap:12px;align-items:center;width:100%;text-align:left;margin-top:8px;padding:10px 12px}
.team .axis{display:flex;justify-content:space-between;padding:10px 160px 0 115px;gap:4px}
.team .employee{min-height:54px;background:#faf9fb;color:var(--color-text);border-radius:12px}
.team .employee>span:last-child{text-align:right;font-weight:500;font-size:13px}
.track{position:relative;display:block;height:16px;background:#e9e8ed;border-radius:5px}
.track i{position:absolute;top:0;height:100%;border-radius:5px}
.track i,.swatch{background:#dbb6bf}
.team .visit{background:#89334d}
.track .visit{top:3px;height:10px;border-inline:1px solid white}
.swatch{display:inline-block;height:9px;width:14px;border-radius:3px;margin-right:4px}
.team .stat{display:grid;text-align:left;border-color:var(--color-border);padding:14px 18px;gap:5px;font-weight:400}
.team .stat strong{color:var(--color-text)}
.team .employee[aria-pressed=true],.team .stat[aria-pressed=true]{border-color:#c87d94;background:#fcf6f8}
.team .entry-row{padding:17px 0;border-top:1px solid var(--color-border);margin-top:14px}
.team .entry-row:last-child{padding-bottom:0}
.team .pill{font-size:12px;border-radius:15px;padding:4px 10px;background:#f3f3f5;color:#625a61}
.team .pending{color:#88384f;background:#f8eaef}
.team .ok{color:#2f705a}
.team .error{color:#a12743}
.team dialog{border:none;padding:24px;border-radius:18px;width:min(440px,calc(100vw - 28px));margin:auto;color:var(--color-text)}
.team dialog::backdrop{background:#1c131862}
.team dialog .line{justify-content:flex-end;margin-top:20px}
.team .summary{white-space:pre-wrap;margin:16px 0;padding:14px;border-radius:10px;background:#f7f5f7;color:var(--color-text)}
@media(max-width:680px){
  .team,.team fieldset{gap:12px}
  .team .panel{padding:15px}
  .team .axis{padding:6px 10px 0}
  .team .employee{grid-template-columns:1fr auto;gap:8px}
  .team .track{grid-row:2;grid-column:1/-1}
  .team nav{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}
  .team nav button{background:white;padding:8px 4px;font-size:13px}
  .team .stat{flex:1 1 140px;padding:12px}
  .team .line label{flex:1 1 125px}
  .team .line label.grow{flex-basis:100%}
  .team form.line button{width:100%}
}
</style>
