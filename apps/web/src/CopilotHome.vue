<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, newKey } from './api'
import CopilotAction from './CopilotAction.vue'
import CopilotBrief from './CopilotBrief.vue'
import { messageFor, type Action, type Home, type Turn } from './CopilotTypes'
import UiIcon from './UiIcon.vue'
import './Copilot.css'

type AssistantTask = {
  id: string; title: string; detail: string; priority: string; status: string
  target?: string; prompt?: string; source?: string
}
type HomeWithTasks = Home & { tasks?: AssistantTask[] }

const props = defineProps<{ token: string; role: string; name: string; storeName?: string; initialText?: string }>()
const emit = defineEmits<{ navigate: [tab: string]; refresh: []; handoff: [id: string] }>()
const home = ref<HomeWithTasks>()
const homeError = ref('')
const loadingHome = ref(false)
const input = ref<HTMLTextAreaElement>()
const page = ref<HTMLElement>()
const text = ref(props.initialText || '')
const threadId = ref('')
const historyVersion = ref(0)
const turns = ref<Turn[]>([])
const pending = ref<{ text: string; requestKey: string }>()
const turnError = ref('')
const writing = ref(false)
const history = ref<HTMLDialogElement>()
const threads = ref<{ id: string; title: string }[]>([])
const loadingHistory = ref(false)
const historyError = ref('')
const active = computed(() => turns.value.length > 0 || Boolean(pending.value))
const locked = computed(() => writing.value || loadingHistory.value || Boolean(pending.value && !turnError.value))
const last = computed(() => turns.value.at(-1))
const priority = computed(() => home.value?.opportunities?.[0])
const more = computed(() => home.value?.opportunities?.slice(1))
const tasks = computed(() => home.value?.tasks || [])
const hasProposals = computed(() => last.value?.actions?.some(unconfirmed))
function unconfirmed(action: Action): boolean {
  if (action.receipt) return Boolean(action.receipt.actions?.some(unconfirmed))
  return !action.expired && !action.dismissed && action.kind !== 'navigate'
}

function resolveAction(turn: Turn, result: Action) {
  // The server closes other candidate times when a time is chosen.
  if (result.kind === 'visit.select' && result.receipt && !result.dismissed) {
    turn.actions = turn.actions.filter(action => action.kind !== 'visit.select' || action.id === result.id)
  }
  turn.actions = turn.actions.map(action => action.id === result.id ? result : action)
  if (result.receipt?.taskId) return emit('handoff', result.receipt.taskId)
  emit('refresh')
}

const placeholder = computed(() => {
  if (active.value) return '接着说，或告诉我哪里要改…'
  if (props.role === 'customer') return '想做什么护理？告诉我时间和预算…'
  if (props.role === 'staff') return '问问下位顾客，或口述护理过程…'
  return '查经营、做推广，或帮你安排回访…'
})
let disposed = false
onBeforeUnmount(() => { disposed = true })

async function loadHome() {
  if (loadingHome.value) return
  loadingHome.value = true
  homeError.value = ''
  try {
    const result: HomeWithTasks = await api(props.token, '/copilot/home')
    if (!result.greeting) throw new Error('没有收到首页建议，请重试。')
    home.value = result
  } catch (cause) {
    homeError.value = messageFor(cause)
  } finally {
    loadingHome.value = false
  }
}
onMounted(()=>{void loadHome();nextTick(resizeInput)})

async function dismissTask(task: AssistantTask) {
  if (locked.value) return
  try {
    await api(props.token, '/copilot/tasks/' + encodeURIComponent(task.id) + '/dismiss', {})
    if (home.value?.tasks) home.value.tasks = home.value.tasks.filter(item => item.id !== task.id)
  } catch (cause) {
    homeError.value = messageFor(cause)
  }
}

function openTask(task: AssistantTask) {
  if (task.prompt) return send(task.prompt)
  if (task.target) emit('navigate', task.target)
}

function resizeInput() {
  if (!input.value) return
  input.value.style.height = 'auto'
  input.value.style.height = input.value.scrollHeight + 'px'
}

function onEnter(event: KeyboardEvent) {
  if (event.shiftKey || event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  send(text.value)
}

async function revealLatest() {
  await nextTick()
  if (disposed) return
  resizeInput()
  page.value?.querySelector('.cp-turn:last-child')?.scrollIntoView({ block: 'start' })
}

async function send(raw: string) {
  const question = raw.trim()
  if (!question || locked.value) return
  const requestKey = pending.value?.text === question ? pending.value.requestKey : newKey('turn')
  pending.value = { text: question, requestKey }
  if (text.value.trim() === question) text.value = ''
  turnError.value = ''
  revealLatest()
  try {
    const result: Turn = await api(props.token, '/copilot/turn', {
      text: question,
      requestKey,
      threadId: threadId.value || undefined,
    })
    if (!result.threadId || !result.answer) throw new Error('还没有收到答复，请重试。')
    if (disposed) return
    threadId.value = result.threadId
    turns.value.push({ ...result, text: question })
    pending.value = undefined
    revealLatest()
  } catch (cause) {
    turnError.value = messageFor(cause)
  }
}

async function newThread() {
  if (locked.value) return
  threadId.value = ''
  turns.value = []
  pending.value = undefined
  turnError.value = ''
  text.value = ''
  loadHome()
  await nextTick()
  resizeInput()
  page.value?.scrollIntoView({ block: 'start' })
}

async function openHistory() {
  if (locked.value) return
  history.value?.showModal()
  historyError.value = ''
  loadingHistory.value = true
  try {
    threads.value = await api(props.token, '/copilot/threads')
  } catch (cause) {
    historyError.value = messageFor(cause)
  } finally {
    loadingHistory.value = false
  }
}

async function resume(id: string) {
  if (locked.value) return
  loadingHistory.value = true
  historyError.value = ''
  try {
    const result: { turns: Turn[] } = await api(props.token, '/copilot/threads/' + encodeURIComponent(id))
    if (!history.value?.open) return
    if (!result.turns?.length) throw new Error('这条对话暂无可查看的内容。')
    turns.value = result.turns
    historyVersion.value++
    threadId.value = id
    text.value = ''
    pending.value = undefined
    turnError.value = ''
    history.value.close()
    revealLatest()
  } catch (cause) {
    historyError.value = messageFor(cause)
  } finally {
    loadingHistory.value = false
  }
}
</script>

<template>
  <section ref="page" class="copilot" :class="{ 'cp-active': active }" aria-label="栖屿助手">
    <div class="cp-bar">
      <div class="cp-brand">
        <svg width="27" height="27" viewBox="0 0 32 32" fill="none" aria-hidden="true">
          <path d="M5 17a11 11 0 0 1 22 0Z" fill="currentColor" />
          <path d="M2 22q3.5-3 7 0t7 0 7 0 7 0M6 27q3.5-3 7 0t7 0 7 0"
                stroke="currentColor" stroke-linecap="round" stroke-width="2" />
        </svg>
        栖屿助手
      </div>
      <button class="cp-link" type="button" :disabled="locked" @click="openHistory">
        <UiIcon name="clock" :size="16" />历史对话
      </button>
      <button v-if="active" class="cp-link" type="button" :disabled="locked" @click="newThread">
        <UiIcon name="plus" :size="17" />新对话
      </button>
      <button v-else class="cp-link" type="button" @click="emit('navigate', '门店工作台')">
        <UiIcon name="grid" :size="15" />门店工作台
      </button>
    </div>

    <div v-if="!active" class="cp-intro">
      <svg class="cp-island" viewBox="0 0 480 174" fill="none" aria-hidden="true">
        <defs>
          <linearGradient id="cp-sun" x2="0" y2="1">
            <stop stop-color="#f3b984" /><stop offset="1" stop-color="#e99685" />
          </linearGradient>
          <linearGradient id="cp-tide">
            <stop stop-color="#bd7178" stop-opacity="0" />
            <stop offset=".48" stop-color="#b27275" />
            <stop offset="1" stop-color="#c67f6c" stop-opacity="0" />
          </linearGradient>
        </defs>
        <path d="M219 99a62 62 0 0 1 124 0Z" fill="url(#cp-sun)" />
        <path d="M204 99a77 77 0 0 1 154 0" stroke="#e9ae84" opacity=".6" stroke-dasharray="1 5" stroke-width="2" />
        <path v-for="i in 14" :key="i"
              :d="`M0 ${110+i*3}Q105 ${43+i*6} 207 ${100+i*3}T370 ${92+i*4}Q430 ${50+i*6} 480 ${87+i*3}`"
              stroke="url(#cp-tide)" :opacity=".7 - i * .04" />
      </svg>
      <p v-if="priority" class="cp-hello">{{ name }}，{{ home?.greeting }}</p>
      <h1>{{ priority?.title || home?.greeting || (loadingHome ? '正在整理今天的安排…' : name + '，今天想先做什么？') }}</h1>
      <button v-if="priority" class="cp-lead" type="button" :disabled="locked" @click="send(priority.prompt)">
        {{ priority.detail }}<UiIcon name="arrow" :size="17" />
      </button>
      <p v-if="homeError" role="alert" class="cp-error">
        {{ homeError }} <button class="cp-link" type="button" @click="loadHome">重新加载</button>
      </p>
    </div>

    <section v-if="!active && tasks.length" class="cp-priorities cp-task-list" aria-label="今日待处理">
      <div class="cp-task-heading"><h2>今天先处理</h2><span>{{ tasks.length }} 项</span></div>
      <article v-for="task in tasks" :key="task.id" class="cp-task-card" :data-priority="task.priority">
        <button class="cp-opportunity" type="button" :disabled="locked" @click="openTask(task)">
          <span class="cp-signal"><strong>{{ task.title }}</strong>{{ task.detail }}</span>
          <UiIcon name="arrow" :size="17" />
        </button>
        <button class="cp-task-dismiss" type="button" :disabled="locked" @click="dismissTask(task)">稍后处理</button>
      </article>
    </section>

    <div v-if="active" :key="historyVersion" class="cp-timeline">
      <article v-for="(turn, index) in turns" :key="index" class="cp-turn">
        <p class="cp-question">{{ turn.text }}</p>
        <div class="cp-byline">
          <UiIcon name="spark" :size="18" />栖屿助手
          <span>{{ turn.mode === 'live' ? '本轮使用在线模型' : '本轮使用本地规则' }}</span>
        </div>
        <p class="cp-answer">{{ turn.answer }}</p>
        <details v-if="turn.evidence?.length || turn.tools?.length" class="cp-sources">
          <summary>
            <UiIcon name="chevron" :size="14" />查看依据
            <span>{{ turn.evidence?.[0] || turn.tools?.join('、') }}</span>
          </summary>
          <ul v-if="turn.evidence?.length">
            <li v-for="(item, i) in turn.evidence" :key="i">{{ item }}</li>
          </ul>
          <p v-if="turn.tools?.length">已查阅 {{ turn.tools.join('、') }}</p>
        </details>
        <CopilotBrief v-if="role === 'manager' && turn.tools?.length && turn.evidence?.length"
                       :token="token" :turn="turn" :store-name="storeName" :locked="locked" />
        <div v-if="turn.actions?.length" class="cp-actions">
          <CopilotAction v-for="(action, i) in turn.actions" :key="action.id" :token="token" :action="action"
                         :locked="locked" :folded="i > 0" :superseded="index < turns.length - 1"
                         @pending="writing = $event"
                         @navigate="emit('navigate', $event)" @handoff="emit('handoff', $event)"
                         @resolved="resolveAction(turn, $event)" />
        </div>
      </article>
      <article v-if="pending" class="cp-turn">
        <p class="cp-question">{{ pending.text }}</p>
        <div v-if="turnError" role="alert" class="cp-error">
          {{ turnError }}
          <button type="button" class="cp-link" :disabled="locked" @click="send(pending.text)">重试</button>
        </div>
        <p v-else role="status" class="cp-loading">
          <UiIcon name="spark" :size="19" />正在核对相关信息<span><i></i><i></i><i></i></span>
        </p>
      </article>
    </div>

    <div v-if="active && !pending && last?.suggestions?.length" class="cp-choices cp-follow">
      <button v-for="suggestion in last.suggestions" :key="suggestion" class="cp-chip" type="button"
              :disabled="locked" @click="send(suggestion)">
        {{ suggestion }}<UiIcon name="arrow" :size="14" />
      </button>
    </div>

    <div class="cp-dock">
      <form class="cp-compose" @submit.prevent="send(text)">
        <textarea ref="input" v-model="text" rows="1" :placeholder="placeholder" aria-label="告诉栖屿助手你的需求"
                  maxlength="1500" enterkeyhint="send" @keydown.enter="onEnter" @input="resizeInput"></textarea>
        <div class="cp-tools">
          <span v-if="home" class="cp-mode" :class="{ live: home.mode === 'live' }"
                :title="home.mode === 'live' ? home.model : '当前按本地规则处理，无在线模型调用'">
            {{ home.mode === 'live' ? '在线模型' : '本地规则' }}
          </span>
          <span class="cp-hint">{{ hasProposals ? '追问会撤回未提交项' : home?.mode==='live'?'请仅输入虚构资料 · 操作前确认':'提交前由你确认' }}</span>
          <span v-if="text.length > 1400" class="cp-count">{{ text.length }}/1500</span>
          <span class="cp-key">Enter 发送</span>
          <button class="cp-send" type="submit" aria-label="发送" :disabled="locked || !text.trim()">
            <UiIcon name="arrow" :size="21" />
          </button>
        </div>
      </form>
    </div>

    <template v-if="!active">
      <div v-if="home?.examples?.length" class="cp-choices cp-examples">
        <button v-for="example in home.examples" :key="example" class="cp-chip" type="button"
                :disabled="locked" @click="send(example)">
          {{ example }}<UiIcon name="arrow" :size="14" />
        </button>
      </div>
      <section v-if="more?.length" class="cp-priorities">
        <h2>{{ role === 'customer' ? '为你推荐' : '建议先处理' }}</h2>
        <button v-for="(item, index) in more" :key="item.prompt" class="cp-opportunity"
                type="button" :disabled="locked" @click="send(item.prompt)">
          <span class="cp-number">{{ String(index + 1).padStart(2, '0') }}</span>
          <span class="cp-signal"><strong>{{ item.title }}</strong>{{ item.detail }}</span>
          <span class="cp-start">开始<UiIcon name="arrow" :size="17" /></span>
        </button>
      </section>
      <slot name="extra" />
    </template>

    <dialog ref="history" class="cp-history" aria-label="历史对话">
      <div class="cp-bar">
        <h2>历史对话</h2>
        <button class="cp-link" type="button" @click="history?.close()">关闭</button>
      </div>
      <p v-if="loadingHistory" role="status">正在读取对话…</p>
      <p v-else-if="historyError" role="alert" class="cp-error">
        {{ historyError }} <button class="cp-link" type="button" @click="openHistory">重试</button>
      </p>
      <p v-else-if="!threads.length" class="cp-muted">还没有对话。发起一次提问后，就能在这里继续。</p>
      <button v-for="thread in threads" :key="thread.id" class="cp-previous" :disabled="locked"
              type="button" @click="resume(thread.id)">
        {{ thread.title }}<UiIcon name="chevron" :size="16" />
      </button>
    </dialog>
  </section>
</template>

<style scoped>
.cp-task-list{margin-top:18px}
.cp-task-heading{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px}
.cp-task-heading h2{margin:0;font-size:17px}.cp-task-heading span{font-size:12px;color:var(--color-muted)}
.cp-task-card{position:relative;border-top:1px solid var(--elite-line,#e7e1e4)}
.cp-task-card .cp-opportunity{width:100%;border-top:0;padding-right:72px}
.cp-task-dismiss{position:absolute;right:10px;top:50%;transform:translateY(-50%);border:0;background:transparent;color:var(--color-muted);font-size:12px;padding:8px}
.cp-task-card[data-priority="high"] .cp-signal strong{color:#923b51}
</style>
