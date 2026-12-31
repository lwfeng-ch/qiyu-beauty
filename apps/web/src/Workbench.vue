<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api } from './api'
import UiIcon from './UiIcon.vue'

interface Dashboard {
  greeting: string
  today: string
  canBook: boolean
  store: { sampleData: boolean; opens: string; closes: string }
  humanCount: number
  todayTotal: number
  nextAppointmentDate?: string
  appointments: Array<{
    id: string; start: string; end: string; customerName: string
    serviceName: string; staffName: string; status: string
  }>
  metrics: Array<{ label: string; value: number; unit: string; target?: string }>
  tasks: Array<{ id: string; status: string; version: number }>
  activity: Array<{ date: string; appointments: number }>
}
type Totals = { netFen: number; previousFen: number; deltaFen: number }
interface Brief {
  rows: Array<Totals & { id: string; name: string }>
  complete: boolean
  totals: Totals | null
  scope: 'all' | 'home'
}
const props = defineProps<{
  token?: string
  data: Dashboard | null
  name: string
  role: string
  mode: string
  canPublish?: boolean
  canReception?: boolean
  canBrief?: boolean
  canContent?: boolean
  hasConversation?: boolean
}>()
const emit = defineEmits<{ navigate: [tab: string]; service: [id: string] }>()
const manager = computed(() => props.role === 'manager')
const dateText = computed(() => props.data
  ? new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric', weekday: 'short', timeZone: 'UTC' })
      .format(new Date(props.data.today + 'T00:00:00Z'))
  : '')
const clock = (value: string) => value.slice(11, 16)
const showPromotion = computed(() => props.canPublish || props.canContent)
const conversationOpen = ref(!!props.hasConversation)
watch(() => props.hasConversation, active => {
  if (active) conversationOpen.value = true
})

const brief = ref<Brief>()
const unreadable = ref(false)
watch(() => [props.token, props.canBrief, props.role, props.data?.today] as const, async (_, __, onCleanup) => {
  let current = true
  onCleanup(() => { current = false })
  brief.value = undefined
  unreadable.value = false
  if (!props.token || !props.canBrief || !manager.value || !props.data) return
  try {
    const result: Brief = await api(props.token, '/business-brief', {})
    if (current) brief.value = result
  } catch {
    if (current) unreadable.value = true
  }
}, { immediate: true })
const currency = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 })
const amount = (fen: number) => currency.format(fen / 100)
function change(totals: Totals) {
  const { deltaFen, previousFen } = totals
  if (!deltaFen) return '持平'
  const difference = previousFen > 0
    ? (Math.abs(deltaFen) * 100 / previousFen).toFixed(1) + '%'
    : '¥' + amount(Math.abs(deltaFen))
  return (deltaFen > 0 ? '+' : '−') + difference
}
const stores = computed(() => {
  if (!brief.value?.complete) return []
  const rows = brief.value.rows
  return rows.length > 1 ? rows.slice(0, 3) : []
})
const biggest = computed(() => Math.max(1, ...stores.value.map(v => Math.abs(v.netFen))))
const activity = computed(() => props.data?.activity || [])
const total = computed(() => activity.value.reduce((sum, day) => sum + day.appointments, 0))
const points = computed(() => {
  const peak = Math.max(1, ...activity.value.map(day => day.appointments))
  return activity.value.map((day, i) => ({
    ...day, x: i * 100 / Math.max(1, activity.value.length - 1),
    y: 95 - day.appointments * 80 / peak,
  }))
})
const line = computed(() => points.value.map((v, i) => (i === 0 ? 'M' : 'L') + v.x + ' ' + v.y).join(' '))
const facts = computed(() => props.data?.metrics.filter(metric => !metric.target || metric.label === '已排服务时长') || [])
</script>

<template>
  <div class="workbench wb">
    <header class="wb-greeting">
      <div>
        <h1>{{ data?.greeting || '你好' }}，{{ name }}</h1>
        <p v-if="data">{{ dateText }}<span>营业时间 {{ data.store.opens }} – {{ data.store.closes }}</span></p>
      </div>
      <button v-if="data?.canBook" class="wb-new" @click="emit('navigate', '手动预约')">
        <UiIcon :name="manager ? 'plus' : 'calendar'" :size="17"/>
        {{ manager ? '新建预约' : '指定美容师' }}
      </button>
    </header>

    <section v-if="manager" class="wb-priorities" aria-label="常用业务">
      <button class="wb-primary" @click="emit('navigate', canBrief ? '经营简报' : '预约日历')">
        <svg class="wb-tide" viewBox="0 0 750 230" preserveAspectRatio="none" fill="none" aria-hidden="true">
          <path v-for="n in 23" :key="n"
                :d="'M-30 ' + (190+n*5) + ' C240 120 325 ' + (360+n*3) + ' 550 ' + (210+n*3) + ' S725 '+(70-n*5)+' 800 '+(60-n*4)"
                stroke="currentColor" stroke-width="0.8"/>
        </svg>
        <span class="wb-fin-head">
          <span>{{ canBrief ? '昨日净收' : '今日预约' }}</span>
          <span v-if="canBrief && brief?.complete" class="wb-scope">
            {{ brief.scope === 'home' ? '本店' : '已授权 ' + brief.rows.length + ' 家门店' }}
          </span>
          <span class="wb-go">{{ canBrief ? '经营简报' : '预约日历' }}<UiIcon name="arrow" :size="16"/></span>
        </span>
        <span v-if="canBrief && brief?.totals" class="wb-fin-value">
          <span class="wb-total">
            <strong><span>¥</span>{{ amount(brief.totals.netFen) }}</strong>
            <span class="wb-delta">较前日 <b :class="{ up: brief.totals.deltaFen > 0 }">{{ change(brief.totals) }}</b></span>
          </span>
          <span v-if="stores.length" class="wb-shares">
            <span v-for="store in stores" :key="store.id" class="wb-store">
              <span class="wb-store-name">{{ store.name.replace(/^栖屿·/, '') }}</span>
              <b>¥{{ amount(store.netFen) }}</b>
              <span class="wb-scale"><i :class="{ negative: store.netFen < 0 }"
                    :style="{width: Math.abs(store.netFen) * 100 / biggest + '%'}"/></span>
            </span>
          </span>
          <span v-else class="wb-baseline">前日净收<b>¥{{ amount(brief.totals.previousFen) }}</b></span>
        </span>
        <span v-else-if="canBrief" class="wb-fallback">
          {{ unreadable ? '暂时无法读取，进入简报重试' : brief ? '部分门店数据缺失，请检查授权' : '正在核对收退款…' }}
        </span>
        <span v-else class="wb-total"><strong>{{ data?.todayTotal ?? '—' }} <span>项</span></strong></span>
      </button>

      <div class="wb-panel wb-actions">
        <button v-if="canReception" class="wb-action" @click="emit('navigate', '人工接待')">
          <UiIcon name="chat" :size="19"/><b>接待顾客</b>
          <span v-if="data?.humanCount" class="attention">{{ data.humanCount }}<span> 个转人工会话</span></span>
          <span v-else>查看会话</span>
          <UiIcon name="chevron" :size="15"/>
        </button>
        <button v-if="showPromotion" class="wb-action" @click="emit('navigate', canPublish ? '营销中心' : '获客内容')">
          <UiIcon name="spark" :size="19"/><b>做推广</b>
          <span>{{ canPublish ? '文案、海报与短片' : '查看推广文案' }}</span>
          <UiIcon name="chevron" :size="15"/>
        </button>
        <button class="wb-action wb-toggle" :aria-expanded="conversationOpen"
                aria-controls="wb-conversation" @click="conversationOpen = !conversationOpen">
          <UiIcon name="search" :size="19"/><b>查权益与预约</b>
          <span>{{ conversationOpen ? '收起' : '对话查询' }}</span>
          <UiIcon name="chevron" :size="15"/>
        </button>
      </div>
    </section>
    <slot v-else name="guide"/>

    <section v-show="!manager || conversationOpen" id="conversation-panel" class="wb-panel wb-assistant">
      <div class="wb-tools">
        <button class="wb-toggle" :aria-expanded="conversationOpen"
                aria-controls="wb-conversation" @click="conversationOpen = !conversationOpen">
          <UiIcon name="chat" :size="18"/>
          {{ manager ? '对话查询' : '查权益与预约' }}
          <UiIcon name="chevron" :size="16"/>
        </button>
        <button class="wb-link" @click="emit('navigate', '任务记录')">
          <UiIcon name="clock" :size="15"/>任务记录
        </button>
      </div>
      <div v-show="conversationOpen" id="wb-conversation">
        <slot name="composer"/>
        <slot name="conversation"/>
      </div>
    </section>

    <div v-if="data" class="wb-lower" :class="{ 'wb-personal': !manager }">
      <section class="wb-panel wb-today">
        <header class="wb-section-title">
          <h2>{{ manager ? '今日预约' : '今天的护理' }} <span>{{ data.todayTotal }}</span></h2>
          <button class="wb-link" @click="emit('navigate', '预约日历')">
            {{ manager ? '预约日历' : '我的预约' }}<UiIcon name="chevron" :size="15"/>
          </button>
        </header>
        <div v-if="data.appointments.length" class="wb-timeline">
          <div class="wb-labels">
            <span>时段</span><span>{{ manager ? '顾客与项目' : '项目与美容师' }}</span>
            <span v-if="manager">美容师</span><span>状态</span>
          </div>
          <button v-for="a in data.appointments" :key="a.id" class="wb-visit"
                  @click="emit('navigate', '预约日历')">
            <span class="wb-hours">
              <time :datetime="a.start">{{ clock(a.start) }}</time>
              <time :datetime="a.end">{{ clock(a.end) }}</time>
            </span>
            <span class="wb-visit-title">
              <strong>{{ manager ? a.customerName : a.serviceName }}</strong>
              <small>{{ manager ? a.serviceName : a.staffName }}</small>
            </span>
            <span v-if="manager" class="wb-provider">{{ a.staffName }}</span>
            <span class="wb-status" :data-state="a.status">{{ a.status }}</span>
          </button>
          <button v-if="data.todayTotal > data.appointments.length" class="wb-link wb-all"
                  @click="emit('navigate', '预约日历')">查看全部 {{ data.todayTotal }} 项预约 <UiIcon name="arrow" :size="16"/></button>
        </div>
        <div v-else class="wb-empty">
          <UiIcon name="calendar" :size="26"/>
          <p>今天暂无预约</p>
          <button v-if="data.nextAppointmentDate" class="wb-link" @click="emit('navigate', '预约日历')">
            查看后续安排 <UiIcon name="arrow" :size="16"/>
          </button>
        </div>
      </section>

      <div v-if="manager" class="wb-aside">
        <section class="wb-panel wb-trend">
          <header class="wb-section-title">
            <h2>近七日预约</h2>
            <span>本店</span>
          </header>
          <p class="wb-summary">{{ total }} <span>单</span></p>
          <div v-if="points.length" class="wb-plot" role="img"
               :aria-label="points.map(p => p.date + ' ' + p.appointments + ' 单').join('，')">
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              <defs>
                <linearGradient id="wb-fill" x1="0" x2="0" y1="0" y2="1">
                  <stop offset="0" stop-color="#719988" stop-opacity=".34"/>
                  <stop offset="1" stop-color="#719988" stop-opacity="0"/>
                </linearGradient>
              </defs>
              <path :d="line + ' L100 100 L0 100Z'" fill="url(#wb-fill)"/>
              <path :d="line" fill="none" stroke="#51816c" stroke-width="2.5" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>
            </svg>
            <div v-for="p in points" :key="p.date" class="wb-point" :class="{ current: p.date === data.today }"
                 :style="{ left: p.x + '%', top: p.y + '%' }">
              <b>{{ p.appointments }}</b>
            </div>
            <time v-for="p in points" :key="p.date" :datetime="p.date" :style="{ left: p.x + '%' }">
              {{ p.date.slice(5).replace('-', '/') }}
            </time>
          </div>
          <dl class="wb-facts">
            <div v-for="metric in facts" :key="metric.label">
              <dt>{{ metric.label }}</dt>
              <dd>{{ metric.value }} <span>{{ metric.unit }}</span></dd>
            </div>
          </dl>
        </section>
        <button class="wb-panel wb-records" @click="emit('navigate', '任务记录')">
          <UiIcon name="task" :size="19"/>
          <span>咨询记录</span><UiIcon name="chevron" :size="16"/>
        </button>
      </div>
    </div>
  </div>
</template>
