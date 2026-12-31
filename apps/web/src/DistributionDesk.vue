<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { errorMessage, fen, newKey } from './api'
import ManualPublishing from './ManualPublishing.vue'

type Channel = 'dy' | 'wx'
type Draft = { id: string; title: string; version: number; channels: Channel[] }
type Work = Draft & {
  caption: string
  offer?: { storeName: string; name: string; minutes: number; priceFen: number }
  assets: { id: string; kind: 'video' | 'image'; name: string; hash: string }[]
}
type Review = { reviewId: string; work: Work; account?: string; expires: string; problems?: string[] }
type RecordState = 'sending' | 'accepted' | 'unknown' | 'rejected' | 'stopped' | 'matched'
type ObservationState = 'visible' | 'reviewing' | 'rejected' | 'unknown'
type Delivery = {
  id: string; version: number; actor: string; account: string; status: RecordState
  work: Work; updatedAt: string; message: string; videoId?: string; canQuery: boolean
  acceptedAt?: string; matchedAt?: string
  observations: { actor: string; at: string; state: ObservationState; note: string }[]
}
type Dashboard = {
  ready: boolean; reason: string; canQuery: boolean; account?: string; expires?: string
  works: Draft[]; records: Delivery[]
  manual: { id: string; title: string; channels: Channel[]; createdAt: string }[]
}

const props = defineProps<{ token: string }>()
const emit = defineEmits<{ busy: [value: boolean]; compose: [] }>()
const channelNames = { dy: '抖音', wx: '视频号' }
const statusNames = {
  sending: '提交中或连接中断', accepted: '平台已受理', matched: '曾查到同号作品',
  unknown: '提交结果待核实', rejected: '平台拒绝创建', stopped: '已停止创建',
}
const observed = { visible: '可见', reviewing: '审核中', rejected: '未通过', unknown: '无法核实' }
const board = ref<Dashboard>()
const selected = ref('')
const work = computed(() => board.value?.works.find(w => w.id === selected.value))
const review = ref<Review>()
const media = ref<string[]>([])
const confirmed = ref(false)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const editing = ref('')
const state = ref<ObservationState>('unknown')
const note = ref('')
const checked = ref(false)
const expanded = ref('')
const prefix = '/distribution'
let key = ''
let controller = new AbortController()

function date(iso: string) {
  return new Date(iso).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })
}
function targets(channels: Channel[]) {
  return channels.map(channel => channelNames[channel]).join('、')
}
function clearReview() {
  review.value = undefined
  confirmed.value = false
  media.value.forEach(url => URL.revokeObjectURL(url))
  media.value = []
}
async function request<T>(path: string, body?: unknown): Promise<T> {
  const signal = controller.signal
  const response = await fetch('/api/publishing' + path, {
    signal, method: body === undefined ? 'GET' : 'POST',
    headers: { Authorization: 'Bearer ' + props.token, 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = await response.json()
  signal.throwIfAborted()
  if (!response.ok) throw new Error(errorMessage(data, '请求未完成，请刷新记录核对。'))
  return data
}
async function run(task: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  emit('busy', true)
  error.value = notice.value = ''
  const current = controller
  try {
    await task()
  } catch (e) {
    if (!current.signal.aborted) {
      error.value = e instanceof TypeError ? '连接中断，请先刷新记录并核查原任务，勿重复提交。'
        : e instanceof Error ? e.message : '操作未完成，请刷新记录核对。'
    }
  } finally {
    if (!current.signal.aborted) {
      busy.value = false
      emit('busy', false)
    }
  }
}
async function load() {
  clearReview()
  editing.value = ''
  board.value = await request<Dashboard>(prefix)
  if (!work.value) selected.value = board.value.works[0]?.id || ''
}
function preview(direct: boolean) {
  const draft = work.value
  if (!draft) return
  run(async () => {
    clearReview()
    const result = direct
      ? await request<Review>(prefix + '/reviews', { workId: draft.id, version: draft.version })
      : await request<Review>('/works/' + draft.id + '/reviews', { version: draft.version })
    if (!result.reviewId || result.problems?.length) {
      throw new Error(result.problems?.join('。') || '请先检查作品。')
    }
    if (direct && !result.account) throw new Error('目标账号信息不完整，请重新核对。')
    const signal = controller.signal
    for (const asset of result.work.assets) {
      const response = await fetch('/api/publishing/assets/' + asset.id + '/content', {
        headers: { Authorization: 'Bearer ' + props.token }, signal,
      })
      if (!response.ok) throw new Error('素材无法核对，请重新保存作品。')
      const blob = await response.blob()
      signal.throwIfAborted()
      media.value.push(URL.createObjectURL(blob))
    }
    key = newKey('handoff')
    review.value = result
  })
}
function submit() {
  const r = review.value
  if (!r || !confirmed.value) return
  run(async () => {
    confirmed.value = false
    if (r.account) {
      const result = await request<Delivery>(prefix + '/' + r.reviewId + '/confirm', { confirm: true })
      notice.value = result.message
    } else {
      const job = await request<{ id: string }>('/tasks', {
        workId: r.work.id, version: r.work.version, reviewId: r.reviewId, key, mode: 'manual', confirm: true,
      })
      expanded.value = job.id
      notice.value = '交接资料已保存。请在下方下载资料包并前往官方后台人工提交。'
    }
    await load()
  })
}
function edit(id: string) {
  editing.value = editing.value === id ? '' : id
  state.value = 'unknown'
  checked.value = false
  note.value = ''
}
function update(row: Delivery, manual: boolean) {
  run(async () => {
    const body = manual ? { state: state.value, note: note.value, confirm: checked.value } : {}
    const result = await request<Delivery>(prefix + '/' + row.id + (manual ? '/observations' : '/query'),
      { ...body, version: row.version })
    notice.value = manual ? '已追加人工核对记录，平台回执保持原样。' : result.message
    await load()
  })
}
watch(() => props.token, () => {
  controller.abort()
  controller = new AbortController()
  board.value = undefined
  selected.value = expanded.value = ''
  busy.value = false
  run(load)
}, { immediate: true })
onUnmounted(() => {
  controller.abort()
  clearReview()
  emit('busy', false)
})
</script>

<template>
  <section class="distribution" aria-label="平台分发" :aria-busy="busy">
    <div class="titlebar">
      <h2>平台分发</h2>
      <button class="secondary" :disabled="busy" @click="run(load)">刷新记录</button>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="notice" role="status">{{ notice }}</p>
    <template v-if="board">
      <article class="card">
        <h3>{{ board.ready ? '抖音 · 已配置签约账号' : '先准备人工交接资料' }}</h3>
        <p v-if="board.ready && board.expires">
          {{ board.account }} · 授权截至 {{ date(board.expires) }}。
          直发仅支持推广制作中关联本店在售项目的单条 MP4，请只选抖音，文件不超过 50 MB。
          <span v-if="!board.canQuery">未获回查权限，请在官方后台核对。</span>
        </p>
        <p v-else>{{ board.reason }}抖音、视频号可以先核对作品，下载资料包后由本人前往官方后台提交。</p>
        <p class="hint">小红书仅提供备稿。绑定演练执行端的作品需先清除绑定并保存。</p>
        <template v-if="board.works.length">
          <label>本人已保存的作品
            <select v-model="selected" :disabled="busy" @change="clearReview">
              <option v-for="draft in board.works" :key="draft.id" :value="draft.id">
                {{ draft.title || '未命名作品' }} · {{ targets(draft.channels) }} · V{{ draft.version }}
              </option>
            </select>
          </label>
          <div class="actions">
            <button :disabled="busy || !work" @click="preview(false)">核对人工交接资料</button>
            <button v-if="board.ready && work?.channels.join() === 'dy'" class="secondary"
                    :disabled="busy" @click="preview(true)">核对抖音直发</button>
          </div>
        </template>
        <div v-else class="actions">
          <span>还没有可交接的作品。选抖音或视频号，保存草稿后再来核对。</span>
          <button :disabled="busy" @click="emit('compose')">去准备作品</button>
        </div>
      </article>

      <article v-if="review" class="card review">
        <h3>{{ review.account ? '抖音 · 申请公开发布' : '人工交接 · ' + targets(review.work.channels) }}</h3>
        <p v-if="review.account">将提交至 {{ review.account }}，可见范围为所有人。平台受理后仍需审核。</p>
        <p v-if="review.work.offer">
          {{ review.work.offer.storeName }} · {{ review.work.offer.name }} · {{ review.work.offer.minutes }} 分钟
          · ¥{{ fen(review.work.offer.priceFen) }}
        </p>
        <div class="preview">
          <div class="media">
            <template v-for="(asset, i) in review.work.assets" :key="asset.id">
              <video v-if="asset.kind === 'video'" controls playsinline :src="media[i]" :aria-label="asset.name"></video>
              <img v-else :src="media[i]" :alt="asset.name">
            </template>
          </div>
          <div>
            <strong>{{ review.work.title.trim() }}</strong>
            <p class="copy">{{ review.work.caption.trim() }}</p>
            <small>V{{ review.work.version }} · 请在 {{ date(review.expires) }} 前核对</small>
          </div>
        </div>
        <label class="check"><input v-model="confirmed" type="checkbox" :disabled="busy">
          <span v-if="review.account">我已核对视频、文案、项目和授权范围，确认将此作品同步到抖音账号 {{ review.account }} 并申请公开发布。</span>
          <span v-else>我已核对作品与目标平台，仅生成交接资料，不向平台提交。</span>
        </label>
        <div class="actions">
          <button :disabled="busy || !confirmed" @click="submit">{{ review.account ? '确认提交至抖音' : '确认生成交接资料' }}</button>
          <button class="secondary" :disabled="busy" @click="clearReview">取消</button>
        </div>
      </article>

      <section v-if="board.records.length" class="records">
        <h3>抖音直发记录</h3>
        <article v-for="row in board.records" :key="row.id" class="card">
          <div class="titlebar">
            <strong>{{ row.work.title }} · V{{ row.work.version }}</strong>
            <span class="badge">{{ statusNames[row.status] }}</span>
          </div>
          <p>{{ row.account }} · {{ row.actor }} · {{ date(row.updatedAt) }}</p>
          <p>{{ row.message }}</p>
          <small v-if="row.acceptedAt">受理于 {{ date(row.acceptedAt) }}
            <span v-if="row.videoId"> · 作品号 {{ row.videoId }}</span>
            <span v-if="row.matchedAt"> · 最近匹配 {{ date(row.matchedAt) }}</span>
          </small>
          <details>
            <summary>查看提交文案与任务编号</summary>
            <p class="copy">{{ row.work.caption }}</p>
            <small>{{ row.id }}</small>
          </details>
          <div class="actions">
            <button v-if="row.canQuery" :disabled="busy" @click="update(row, false)">向平台回查</button>
            <a href="https://creator.douyin.com/" target="_blank" rel="noopener noreferrer">打开官方后台 ↗</a>
            <button class="secondary" :disabled="busy" @click="edit(row.id)">
              {{ editing === row.id ? '收起' : '登记人工核对' }}
            </button>
          </div>
          <div v-if="editing === row.id" class="observation">
            <label>在官方后台看到的结果
              <select v-model="state" :disabled="busy" @change="checked = false">
                <option v-for="(name, value) in observed" :key="value" :value="value">{{ name }}</option>
              </select>
            </label>
            <label>核对说明
              <textarea v-model.trim="note" maxlength="300" rows="2" :disabled="busy"
                        placeholder="填写核对依据，请勿粘贴凭据或顾客资料" @input="checked = false"></textarea>
            </label>
            <label class="check"><input v-model="checked" type="checkbox" :disabled="busy">本人已核对，所填内容仅作人工记录。</label>
            <button :disabled="busy || !note || !checked" @click="update(row, true)">追加人工记录</button>
          </div>
          <p v-for="(item, i) in row.observations" :key="i">
            人工核对 · {{ observed[item.state] }} · {{ item.actor }} · {{ date(item.at) }}<br>{{ item.note }}
          </p>
        </article>
      </section>
      <section class="records">
        <h3>人工交接记录</h3>
        <p v-if="!board.manual.length">尚未生成交接资料。人工报告只记录经手人的处理结果。</p>
        <details v-for="job in board.manual" :key="job.id" :open="expanded === job.id" class="card"
                 @toggle="expanded = ($event.target as HTMLDetailsElement).open ? job.id : expanded === job.id ? '' : expanded">
          <summary>{{ job.title }} · {{ targets(job.channels) }} · {{ date(job.createdAt) }}</summary>
          <template v-if="expanded === job.id">
            <ManualPublishing v-for="channel in job.channels" :key="channel" :token="token"
                              :job-id="job.id" :channel="channel" :can-publish="true" />
          </template>
        </details>
      </section>
    </template>
    <p v-else-if="busy" role="status">正在读取本店作品与分发记录…</p>
  </section>
</template>

<style scoped>
.distribution, .records, .observation { display:grid; gap:14px; min-width:0; overflow-wrap:anywhere }
.distribution :is(h2,h3,p) { margin:0 }
.distribution h2 { font-size:20px }
.distribution h3 { font-size:16px }
.card { min-width:0; border:1px solid var(--color-border,#e7dee3); border-radius:16px; background:white; padding:18px }
.distribution .card > * + * { margin-top:12px }
.distribution :is(p,small,.actions span,label) { line-height:1.65; color:var(--color-muted,#625464); font-size:14px }
.distribution .hint, .distribution small { font-size:13px }
.distribution .error { color:#932643 }
.distribution .notice, .review { background:#f8f3f5; padding:16px; border-radius:14px }
.titlebar, .actions, .media { display:flex; align-items:center; flex-wrap:wrap; gap:10px }
.titlebar { justify-content:space-between }
.distribution button { border-radius:10px; padding:10px 15px; background:var(--studio-berry,#853753); color:#fff }
.distribution .secondary, .badge { background:#f5edf1; color:#71334c }
.distribution :is(summary,a) { cursor:pointer; font-size:14px; color:#76384f }
.badge { font-size:13px; padding:6px 10px; border-radius:8px }
.distribution label { display:grid; gap:6px; min-width:0 }
.distribution :is(select,textarea) { width:100%; min-width:0; max-width:100%; box-sizing:border-box }
.distribution .check { display:flex; align-items:flex-start; gap:8px; color:#442c35 }
.check input { flex:none; width:auto; margin-top:5px }
.preview { display:grid; grid-template-columns:minmax(100px,210px) 1fr; gap:18px; align-items:center }
.media :is(video,img) { display:block; width:100%; max-height:300px; object-fit:contain; border-radius:10px }
.media img { max-width:95px }
.distribution .copy { white-space:pre-wrap; margin:8px 0 }
@media(max-width:600px) {
  .card { padding:14px }
  .preview { grid-template-columns:1fr }
  .distribution .actions button { flex-grow:1 }
}
</style>
