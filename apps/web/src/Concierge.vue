<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { api, fen, newKey } from './api'
import UiIcon from './UiIcon.vue'

type Estimate = { extraFen: number; cardEligible: boolean; overBudget: boolean }
type Project = Estimate & {
  id: string
  name: string
  priceFen: number
  minutes: number
  sampleSteps: string | null
  profile: { steps: string; includes: string; extras: string; notes: string } | null
  reason: string
}
type Advice = {
  store: string
  customer?: string
  today: string
  day: string
  earliest: string
  latest: string
  answer: string
  services: Project[]
  budgetFen: number | null
  minutes: number | null
  allowExistingCard: boolean
  noNewCard: boolean
  sample: boolean
  human: boolean
}
type Slot = { start: string; end: string; staff: string; staffName: string }
type Quote = Slot & { id: string; version: number; serviceName: string; priceFen: number; extraFen: number }
type Search = Estimate & { slots: Slot[]; canWait: boolean }
type Waiting = {
  id: string; day: string; service: string; name: string; earliest?: string; latest?: string
  availableStart?: string; status: 'waiting' | 'matched' | 'cancelled'; version: number; allowExistingCard: boolean; budgetFen: number | null
}

const props = defineProps<{
  token?: string; initialService?: string; initialQuestion?: string; busy?: boolean
  shop?: string; source?: string; originAppointment?: string
}>()
const emit = defineEmits<{ quote: [value: Quote]; human: [text: string]; login: [id: string, question: string] }>()
const question = ref('')
const submitted = ref('')
const guide = ref<Advice>()
const project = ref<Project>()
const result = ref<Search>()
const waiting = ref<Waiting[]>([])
const waitError = ref('')
const waitNotice = ref('')
const waitingCount = computed(() => waiting.value.filter(item => item.status === 'waiting' && (!guide.value || item.day >= guide.value.today)).length)
const openWait = computed(() => waiting.value.find(item => item.availableStart))
const waitingRefresh=window.setInterval(()=>{
  if (props.token && waitingCount.value && !document.hidden && !disabled.value) void refreshWaiting()
},60000)
onBeforeUnmount(()=>window.clearInterval(waitingRefresh))
const waitStatus = { waiting: '等待中', matched: '已转预约', cancelled: '已取消' }
const hasWaiting = computed(() => waiting.value.some(item => item.status === 'waiting'
  && item.service === project.value?.id && item.day === day.value
  && item.earliest === earliest.value && item.latest === latest.value))
let waitRequest = 0
let joinKey = ''
const error = ref('')
const day = ref(''), earliest = ref(''), latest = ref('')
const useCard = ref(true)
const loading = ref(false)
const disabled = computed(() => loading.value || props.busy)
const examples = ['40 分钟，预算 300 元', '眼周护理有哪些步骤？', '周五 18:30 到 19:30 有空吗？']
let request = 0

// A role switch or unmount invalidates outstanding searches and quotes.
async function run<T>(fetcher: () => Promise<T>, accept: (result: T) => void) {
  const id = ++request
  const session = props.token
  error.value = ''
  loading.value = true
  try {
    const result = await fetcher()
    if (request === id && props.token === session) accept(result)
  } catch (cause) {
    if (request === id) error.value = cause instanceof Error ? cause.message : '暂时无法查询，请稍后重试。'
  } finally {
    if (request === id) loading.value = false
  }
}
onBeforeUnmount(() => { request++; waitRequest++ })

async function ask(text: string, resume = false) {
  if (props.token && /转(?:接)?人工|联系店员|找店员|人工客服|^人工$|找真人/.test(text.replace(/\s+/g, ''))) {
    contact()
    return
  }
  question.value = text
  submitted.value = ''
  guide.value = undefined
  project.value = undefined
  result.value = undefined
  waitNotice.value = ''
  const path = props.token ? '/concierge/guide' : '/concierge/preview'
  await run<Advice>(() => api(props.token || '', path, { text, shop: props.token ? undefined : props.shop || undefined }), result => {
    guide.value = result
    if (!result.human) submitted.value = text
    day.value = result.day
    earliest.value = result.earliest
    latest.value = result.latest
    useCard.value = result.allowExistingCard
    if (resume && props.initialService) {
      const previous = result.services.find(s => s.id === props.initialService)
      if (previous) choose(previous)
      else if (!result.human) error.value = '所选项目在本店暂不可用，请重新选择。'
    }
  })
}
defineExpose({ ask, refreshWaiting })
watch(() => [props.token, props.shop], () => {
  guide.value = undefined
  project.value = undefined
  waiting.value = []
  void refreshWaiting()
  void ask(props.token ? props.initialQuestion || '' : '', true)
}, { immediate: true })

const details = ref<HTMLElement>()
function artwork(name: string) {
  if (/眼/.test(name)) return 'eye'
  if (/水|润肤/.test(name)) return 'water'
  return 'leaf'
}

function showDetails() {
  void nextTick(() => {
    const section = details.value
    if (!section) return
    const rect = section.getBoundingClientRect()
    const visibleEnd = window.innerHeight - 78
    if (rect.top < 74 || rect.bottom > visibleEnd || rect.top > visibleEnd - 300) {
      section.scrollIntoView({
        behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
        block: 'start',
      })
    }
  })
}

function choose(item: Project) {
  project.value = item
  result.value = undefined
  error.value = ''
  waitNotice.value = ''
  if (props.token && (!item.reason || item.overBudget)) void findTimes()
  showDetails()
}

function criteria() {
  return {
    service: project.value?.id, day: day.value, earliest: earliest.value, latest: latest.value,
    allowExistingCard: useCard.value, budgetFen: guide.value?.budgetFen,
  }
}

function findTimes() {
  if (!props.token || !project.value) return
  result.value = undefined
  waitNotice.value = ''
  return run<Search>(() => api(props.token!, '/concierge/slots', criteria()), data => {
    result.value = data
    joinKey = newKey('guest')
  })
}

async function refreshWaiting() {
  const id = ++waitRequest
  const session = props.token
  waitError.value = ''
  if (!session) return
  try {
    const rows = await api(session, '/concierge/waitlist')
    if (id === waitRequest && session === props.token) waiting.value = rows
  } catch (cause) {
    if (id === waitRequest) waitError.value = cause instanceof Error ? cause.message : '无法查看候补。'
  }
}

async function changeWaiting(item?: Waiting) {
  const session = props.token
  if (!session || disabled.value || (!item && !result.value?.canWait)) return
  const summary = item
    ? '确认取消 ' + item.day + ' 的「' + item.name + '」候补？'
    : '确认登记「' + project.value?.name + '」' + day.value + ' ' + earliest.value + '–' + latest.value + ' 的候补？登记不占位。'
  if (!window.confirm(summary)) return
  waitNotice.value = waitError.value = ''
  waitRequest++
  const id = ++request
  loading.value = true
  try {
    const path = item ? '/concierge/waitlist/' + encodeURIComponent(item.id) + '/cancel' : '/concierge/waitlist'
    const body = item ? { version: item.version } : { ...criteria(), requestKey: joinKey }
    const row: Waiting = await api(session, path, body)
    if (request !== id || props.token !== session) return
    waitNotice.value = row.status === 'waiting' ? '已登记候补。可在下方重新查档，有空档后请自行确认预约。' : '候补' + waitStatus[row.status] + '。'
    joinKey = newKey('guest')
    await refreshWaiting()
  } catch (cause) {
    if (request === id) waitError.value = cause instanceof Error ? cause.message : '登记失败，请重试。'
  } finally {
    if (request === id) loading.value = false
  }
}

async function recheck(item: Waiting) {
  const session = props.token
  await ask('')
  const data = guide.value
  if (!data || session !== props.token) return
  const match = data.services.find(row => row.id === item.service)
  if (!match) {
    error.value = '该项目已下架，请联系店员。'
    return
  }
  project.value = match
  day.value = item.day
  earliest.value = item.earliest || data.earliest
  latest.value = item.latest || data.latest
  useCard.value = item.allowExistingCard
  data.budgetFen = item.budgetFen
  showDetails()
  await findTimes()
}

function nextDay() {
  const date = new Date(day.value + 'T00:00:00Z')
  date.setUTCDate(date.getUTCDate() + 1)
  day.value = date.toISOString().slice(0, 10)
  void findTimes()
}

function quote(slot: Slot) {
  if (!props.token || !project.value || !guide.value?.customer || !result.value?.slots.includes(slot)) return
  const linked = props.initialService === project.value.id
  const body = {
    customer: guide.value.customer, service: project.value.id, staff: slot.staff, start: slot.start,
    allowExistingCard: useCard.value, budgetFen: guide.value.budgetFen, latestEnd: day.value + 'T' + latest.value + ':00+08:00',
    source: linked ? props.source || undefined : undefined,
    originAppointment: linked ? props.originAppointment || undefined : undefined,
  }
  return run<Quote>(() => api(props.token!, '/quotes', body), quoteResult => {
    result.value = undefined
    emit('quote', quoteResult)
  })
}

function continueAsCustomer() {
  // Only the last applied criteria may follow a visitor into a signed-in session.
  const safe = submitted.value.replace(/\s+/g, '')
  const reusable = !guide.value?.human && !/\d{6,}|[a-z@]|病|药|痛|敏|炎|孕|受伤|身份|电话|私密|地址|姓名|号码/i.test(safe)
  emit('login', project.value?.id || '', reusable ? submitted.value : '')
}

function contact() {
  if (!props.token) return emit('login', '', '请转人工')
  const criteria = guide.value
  const facts: string[] = []
  // Handoff only the visible, structured selection. Never forward the raw question.
  if (criteria && !criteria.human) {
    if (project.value) facts.push('项目「' + project.value.name + '」')
    if (criteria.budgetFen !== null && criteria.budgetFen < 10000000) facts.push('预算 ' + fen(criteria.budgetFen) + ' 元')
    if (criteria.minutes !== null) facts.push('可用时间 ' + criteria.minutes + ' 分钟')
    if (!useCard.value) facts.push('不用已有卡')
    if (criteria.noNewCard) facts.push('不办新卡')
    if (project.value && !project.value.reason && day.value && earliest.value && latest.value) {
      facts.push('查档范围 ' + day.value + ' ' + earliest.value + '–' + latest.value)
    }
  }
  emit('human', '请转人工，我想联系店员。' + (facts.length ? '已选条件为' + facts.join('，') + '。' : ''))
}
</script>

<template>
  <section class="guide" aria-label="项目顾问">
    <header class="guide-header">
      <h2>{{ token ? '帮我选护理' : '先看看护理项目' }}</h2>
      <button v-if="token" type="button" class="light" :disabled="disabled" @click="contact">
        <UiIcon name="chat" :size="17"/>联系店员
      </button>
      <small v-else-if="guide">{{ guide.store }}　{{ guide.sample ? '虚构门店体验' : '门店公开资料' }}</small>
    </header>
    <div v-if="openWait" class="open-wait" role="status">
      <span>{{ openWait.name }}　{{openWait.day}} {{openWait.availableStart}} 有空档，未锁位</span>
      <button type="button" :disabled="disabled" @click="recheck(openWait)">重新查档并核对</button>
    </div>
    <form class="question" @submit.prevent="ask(question.trim())">
      <UiIcon name="search" :size="19"/>
      <input v-model="question" maxlength="300" aria-label="咨询项目、预算和时间" :disabled="disabled"
             placeholder="告诉我时间、预算或护理需求">
      <button type="submit" :disabled="disabled">帮我选 <UiIcon name="arrow" :size="16"/></button>
    </form>
    <div class="examples-list" aria-label="试试这样问">
      <button v-for="example in examples" :key="example" type="button" class="suggestion"
              :disabled="disabled" @click="ask(example)">{{ example }}<UiIcon name="arrow" :size="13"/></button>
    </div>
    <p v-if="loading && !project" role="status">正在核对本店信息…</p>
    <p v-if="error && !project" role="alert">{{ error }} <button type="button" class="clear" @click="ask(question)">重新查询</button></p>
    <template v-if="guide">
      <div class="catalog-heading">
        <h3>{{ submitted ? '为你挑选' : '本店护理' }} <small v-if="guide.services.length">{{ guide.services.length }} 项</small></h3>
        <button v-if="question || guide.human" type="button" class="clear" :disabled="disabled" @click="ask('')">看全部</button>
        <span v-else-if="guide.services.length">{{ token ? '选项目，查空档' : '选项目，了解详情' }}</span>
      </div>
      <p v-if="submitted || guide.human || !guide.services.length" class="answer" aria-live="polite">{{ guide.answer }}</p>
      <p v-if="guide.noNewCard && !guide.human">无需办新卡。{{ guide.allowExistingCard ? '如有适用的次卡，可选择使用。' : '已按不用已有卡计算。' }}</p>
      <div v-if="guide.human" class="human">
        <button type="button" :disabled="disabled" @click="contact">
          {{ token ? '请店员接待' : '登录后联系店员' }}
        </button>
        <small>不会自动转发您刚才输入的内容。</small>
      </div>
      <div v-if="guide.services.length" class="projects">
        <button v-for="item in guide.services" :key="item.id" type="button" class="project"
                :aria-pressed="project?.id === item.id" :disabled="disabled" @click="choose(item)">
          <span class="art" :class="artwork(item.name)" aria-hidden="true"/>
          <span class="identity-text">
            <strong>{{ item.name }}</strong>
            <span class="time"><UiIcon name="clock" :size="14"/>{{ item.minutes }} 分钟</span>
            <small v-if="token && item.cardEligible && guide.allowExistingCard" class="saving">已有次卡 · 预计另付 ¥{{ fen(item.extraFen) }}</small>
          </span>
          <span class="price"><small>¥</small>{{ fen(item.priceFen) }}</span>
          <span v-if="item.reason" class="mismatch">{{ item.reason }}</span>
          <UiIcon class="more" name="chevron" :size="16"/>
        </button>
      </div>
      <section v-if="project" ref="details" class="detail" aria-label="项目详情">
        <div class="detail-name">
          <h3>{{ project.name }}</h3>
          <span>{{ project.minutes }} 分钟　¥{{ fen(project.priceFen) }}</span>
        </div>
        <dl v-if="project.profile" class="profile">
          <dt>护理流程</dt><dd>{{ project.profile.steps }}</dd>
          <dt>费用包含</dt><dd>{{ project.profile.includes }}</dd>
          <dt>另行收费</dt><dd>{{ project.profile.extras }}</dd>
          <dt>注意事项</dt><dd>{{ project.profile.notes }}</dd>
        </dl>
        <template v-else-if="project.sampleSteps">
          <ol class="steps" aria-label="护理流程示例">
            <li v-for="(step,index) in project.sampleSteps.split('、')" :key="step"><span>{{ index + 1 }}</span>{{ step }}</li>
          </ol>
          <small>以上为护理流程示例。具体步骤与注意事项请向店员核实。</small>
        </template>
        <p v-else>本店尚未提供详细流程，具体步骤、费用包含项与注意事项请向店员确认。</p>
        <button v-if="!token" type="button" class="continue" @click="continueAsCustomer">登录后查空档 <UiIcon name="arrow" :size="16"/></button>
        <p v-else-if="project.reason && !project.overBudget">这项护理与当前条件不符，可调整条件后再查空档。</p>
        <template v-else>
          <form class="filters" @submit.prevent="findTimes">
            <label>到店日期<input v-model="day" type="date" required :min="guide.today" :disabled="disabled" @input="result = undefined"></label>
            <label>最早开始<input v-model="earliest" type="time" required :disabled="disabled" @input="result = undefined"></label>
            <label>最晚离店<input v-model="latest" type="time" required :disabled="disabled" @input="result = undefined"></label>
            <button type="submit" :disabled="disabled">查空档</button>
          </form>
          <div class="result-head">
            <label class="use-card"><input v-model="useCard" type="checkbox" :disabled="disabled" @change="findTimes">优先使用已有次卡</label>
            <small v-if="guide.budgetFen !== null">另付预算 ¥{{ fen(guide.budgetFen) }}</small>
          </div>
          <p v-if="loading" role="status">正在核对本店信息…</p>
          <p v-if="error" role="alert">{{ error }} <button type="button" class="clear" @click="findTimes">重新查档</button></p>
          <p v-if="result" class="price-note">
            {{ result.cardEligible && useCard ? '可使用已有次卡' : useCard ? '该日无适用次卡' : '不使用已有次卡' }}，
            预计另付 <b>¥{{ fen(result.extraFen) }}</b>。以最终核对为准，预约不扣款、不扣次。
          </p>
          <p v-if="result?.overBudget" role="alert">预计另付已超出预算，请更换条件或调整用卡选择。</p>
          <div v-else-if="result?.slots.length" class="results">
            <h3>选择可约时间</h3>
            <div class="choices">
              <button v-for="slot in result.slots" :key="slot.start" type="button" class="slot"
                      :disabled="disabled" @click="quote(slot)">
                <b>{{ slot.start.slice(11,16) }}–{{ slot.end.slice(11,16) }}</b>
                <span>{{ slot.staffName }}</span><UiIcon name="chevron" :size="14"/>
              </button>
            </div>
            <small>按门店当地时间显示。选择时段只会打开核对单，确认后才预约。</small>
          </div>
          <div v-else-if="result" class="empty">
            <p role="status">{{ result.canWait ? '这段时间暂无合适空档。候补不会占位或自动预约，请回来查档。' : '请在营业时间内选择能完成护理的时段。' }}</p>
            <button v-if="result.canWait && !hasWaiting" type="button" :disabled="disabled" @click="changeWaiting()">登记候补</button>
            <span v-if="hasWaiting">已在候补中</span>
            <button type="button" class="light" :disabled="disabled" @click="nextDay">查下一天</button>
          </div>
        </template>
      </section>
    </template>
    <template v-if="token">
      <p v-if="waitError" role="alert">{{ waitError }} <button class="clear" type="button" @click="refreshWaiting">刷新候补</button></p>
      <p v-if="waitNotice" role="status">{{ waitNotice }}</p>
      <details v-if="waiting.length" class="waiting" :open="waitingCount > 0">
        <summary>我的候补 · {{ waitingCount }} 项等待中</summary>
        <div v-for="item in waiting" :key="item.id" class="waiting-row">
          <div>
            <strong>{{ item.name }}</strong>　{{ item.status === 'waiting' && guide && item.day < guide.today ? '日期已过' : waitStatus[item.status] }}
            <small>{{ item.day }}　{{ item.earliest || '全天' }}{{ item.latest ? '–' + item.latest : '' }}</small>
          </div>
          <template v-if="item.status === 'waiting'">
            <button v-if="guide && item.day >= guide.today" type="button" :disabled="disabled" @click="recheck(item)">重新查档</button>
            <button type="button" class="light" :disabled="disabled" @click="changeWaiting(item)">取消候补</button>
          </template>
        </div>
      </details>
    </template>
  </section>
</template>

<style scoped>
.guide .open-wait{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;background:#eff6f1;color:#1c5845;padding:12px 16px;gap:10px;border-radius:12px;margin-bottom:12px}
.guide .open-wait button{background:#245d4d;color:white;min-height:40px;font-size:13px}
.guide {
  --ink: #231f22;
  --wine: #923b51;
  --muted: #686268;
  --line: #e8e5e4;
  container: catalog / inline-size;
  min-width: 0;
  background: white;
  color: var(--ink);
  padding: clamp(17px,2.3vw,32px);
  border-radius: 18px;
  border: 1px solid var(--line);
  line-height: 1.55;
  font-size: 14px;
  overflow-wrap: anywhere;
  scroll-margin-top: 84px;
}
.guide button { box-shadow: none; font-size: 14px; color: white; background: var(--wine); border-radius: 10px; padding: 11px 18px; font-weight: 500 }
.guide button:focus-visible { outline: 2px solid var(--wine); outline-offset: 3px }
.guide button:disabled {cursor: wait}
.guide button:hover:not(:disabled) { filter: none }
.guide h2 { font-size: 22px; font-weight: 650; letter-spacing: .01em }
.guide h3 { font-size: 17px; font-weight: 640 }
.guide small,.guide-header small,.catalog-heading>span,.detail-name>span {font-size: 13px; color: var(--muted); font-weight: 400}
.guide p { margin: 10px 0; font-size: 14px; color: var(--muted) }
.guide p[role=alert] { color: #923b35 }
.guide .saving { font-size: 12px; color: #365d4d }
.guide .price-note { color: #453c3e; background: #f8f6f4; padding: 12px; border-radius: 10px }
.profile { display: grid; grid-template-columns: auto minmax(0,1fr); gap: 8px 14px; margin: 15px 0 0 }
.profile dt { color: var(--muted) }
.profile dd { margin: 0; white-space: pre-line }
.waiting { margin-top: 20px; padding-top: 14px; border-top: 1px solid var(--line) }
.waiting summary { color: var(--wine); cursor: pointer; font-weight: 600 }
.waiting-row, .empty { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; padding: 12px 0 }
.empty p { flex-basis: 100% }
.waiting-row > div { flex: 1 1 170px }
.waiting-row small { display: block; margin-top: 4px }
.waiting-row + .waiting-row { border-top: 1px solid var(--line) }
.guide-header,.catalog-heading,.detail-name,.result-head,.human {
  display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;
}
.guide .light,.guide .clear,.guide .suggestion {
  gap: 6px; color: var(--wine); background: transparent; padding: 6px 0;
}
.guide .light:hover,.guide .clear:hover,.guide .suggestion:hover { text-decoration: underline; text-underline-offset: 4px }
.question {
  display: flex; align-items: center; gap: 10px;
  background: #faf9f8; border: 1px solid #dfdad8;
  padding: 6px 6px 6px 16px; margin-top: 17px;
  border-radius: 14px; color: var(--muted);
}
.guide .question input {
  min-width: 0; flex: 1; font-size: 16px; border: 0; background: transparent;
  padding: 6px 0; outline: none; box-shadow: none; color: var(--ink);
}
.guide input::placeholder { color: #736e6e; opacity: 1 }
.question:focus-within { border-color: var(--wine); box-shadow: 0 0 0 3px #923b5112 }
.question button { flex: none; font-size: 15px; font-weight: 600; gap: 12px }
.examples-list { display: flex; flex-wrap: wrap; align-items: center; gap: 0 24px; margin: 7px 0 0 }
.guide .suggestion { color: #605960; font-size: 13px; min-height: 32px }
.suggestion svg { color: #867c7b; transform: rotate(-40deg) }
.catalog-heading { margin: 23px 0 14px; min-height: 28px }
.catalog-heading h3 { display: flex; align-items: baseline; gap: 10px }
.guide p.answer { margin: -3px 0 15px; color: var(--ink); padding: 3px 0 3px 12px; border-left: 3px solid #b68565 }
.human { justify-content: start; gap: 14px }
.projects { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 18px }
.guide .project {
  display: grid; grid-template-columns: 1fr auto; padding: 0; gap: 0 8px; overflow: hidden;
  text-align: left; border: 1px solid var(--line); color: var(--ink); background: #fff;
  border-radius: 14px; align-items: center; align-content: start; white-space: normal;
  transition: border-color .2s, box-shadow .2s, transform .2s;
}
.guide .project:hover:not(:disabled),.guide .project[aria-pressed=true] {
  border-color: #ab697a; box-shadow: 0 5px 18px #73505212;
}
.guide .project[aria-pressed=true] { outline: 1px solid #ab697a; outline-offset: -2px }
.art { display: block; grid-column: 1/-1; background-size: cover; background-position: center; height: clamp(112px,12.5cqi,172px) }
.art.eye { background-image: url('./assets/qiyu-care-eye.svg') }
.art.water { background-image: url('./assets/qiyu-care-water.svg') }
.art.leaf { background-image: url('./assets/qiyu-care-leaf.svg') }
.identity-text { display: grid; min-width: 0; margin: 18px 0 18px 18px; gap: 5px }
.identity-text strong { font-size: 16px; font-weight: 620 }
.time { display: flex; align-items: center; gap: 5px; font-size: 13px; color: var(--muted) }
.guide .price {
  display: flex; align-items: baseline; gap: 2px; margin-right: 18px; font-weight: 650;
  color: var(--ink); font-size: 22px; font-family: var(--qiyu-font-num); font-variant-numeric: tabular-nums;
}
.guide .price small { color: inherit; font-weight: 600; font-size: 15px }
.mismatch { grid-column: 1/-1; margin: -4px 16px 16px 18px; font-size: 13px; color: #8a473a }
.more { display: none }
.detail { scroll-margin-top: 86px; border-top: 1px solid var(--line); margin-top: 24px; padding-top: 21px }
.detail-name h3 { font-size: 19px }
.steps,.choices { display: flex; flex-wrap: wrap; margin: 15px 0 10px; gap: 14px 24px; padding: 0; list-style: none }
.steps li { display: flex; align-items: center; gap: 8px }
.steps li span {
  display: grid; place-items: center; width: 22px; height: 22px; border-radius: 50%;
  color: #42604d; background: #e8eee7; font: 600 13px var(--qiyu-font-num);
}
.guide .continue { display: flex; margin-top: 18px }
.filters { display: grid; grid-template-columns: 1.35fr 1fr 1fr auto; gap: 14px; align-items: end; margin-top: 22px }
.filters label,.guide .use-card { min-width: 0; margin: 0; font-size: 14px; color: var(--muted); gap: 6px }
.filters input { min-width: 0; width: 100%; border: 1px solid #dedbd8; color: var(--ink); background: #fff; padding: 10px; height: 46px; font-size: 15px; box-sizing: border-box }
.filters button { height: 46px; padding-inline: 26px }
.result-head { margin-top: 23px }
.guide .use-card { display: flex; align-items: center }
.use-card input { width: 17px; height: 17px; accent-color: var(--wine); margin: 0 }
.choices { gap: 12px }
.guide .slot { background: #fcf8f8; border: 1px solid #e3cfd5; color: #7f3248; min-height: 48px; gap: 15px }
.guide .slot:hover { background: #f8e9eb; border-color: var(--wine) }
.slot b { font-size: 16px; font-variant-numeric: tabular-nums }
.slot span { margin-left: auto }
@container catalog (max-width: 865px) {
  .projects { display: block }
  .guide .project {
    width: 100%; grid-template-columns: 96px 1fr auto 18px;
    padding: 13px 0; gap: 0 15px; border-radius: 0; border: 0;
  }
  .guide .project + .project { border-top: 1px solid var(--line) }
  .guide .project:hover:not(:disabled),.guide .project[aria-pressed=true] { box-shadow: none; outline: 0; background: #faf8f7 }
  .art { grid-column: 1; width: 96px; height: 75px; border-radius: 11px }
  .identity-text { margin: 0 }
  .guide .price { font-size: 20px; margin: 0 }
  .more { display: inline; color: #857a7e; grid-column: 4; grid-row: 1 }
  .mismatch { grid-column: 2/-1; margin: 5px 0 0 }
  .catalog-heading { margin: 20px 0 0 }
  .guide p.answer { margin: 10px 0 8px }
  .guide .human { margin: 14px 0 }
}
@container catalog (max-width: 620px) {
  .filters { grid-template-columns: 1fr 1fr; gap: 12px }
  .filters label:first-child,.filters button { grid-column: 1/-1 }
  .filters button,.guide .slot { width: 100% }
  .steps { display: grid; grid-template-columns: 1fr 1fr; gap: 10px }
  .steps li { font-size: 13px }
  .guide h2 { font-size: 19px }
  .question { gap: 8px; padding-left: 12px; margin-top: 12px }
  .question button { padding: 9px 14px }
  .question button svg { display: none }
  .guide .question input { font-size: 14px }
  .examples-list { gap: 0 17px }
  .guide .suggestion { min-height: 34px; padding: 4px 0; gap: 4px }
  .catalog-heading { margin-top: 15px }
  .catalog-heading h3 { font-size: 16px }
  .guide .project { grid-template-columns: 66px 1fr auto 15px; gap: 0 10px; padding: 12px 0 }
  .art { width: 66px; height: 66px }
  .identity-text strong { font-size: 15px }
  .guide .price { font-size: 19px }
  .guide .price small { font-size: 13px }
  .guide .project:last-child { padding-bottom: 1px }
  .guide .project[aria-pressed=true] .identity-text strong { color: var(--wine) }
}
@container catalog (max-width: 310px) {
  .question > svg { display: none }
  .guide .project { grid-template-columns: 50px 1fr auto; gap: 0 8px }
  .art { width: 50px; height: 55px }
  .more { display: none }
  .guide .price { font-size: 17px }
  .steps { grid-template-columns: 1fr }
}
</style>
