<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { api, newKey } from './api'
import { messageFor, type Action, type Receipt } from './CopilotTypes'
import UiIcon from './UiIcon.vue'
import BookingReceipt from './BookingReceipt.vue'

const props = defineProps<{ token: string; action: Action; locked: boolean; folded?: boolean; superseded?: boolean }>()
const emit = defineEmits<{
  pending: [value: boolean]
  resolved: [action: Action]
  navigate: [tab: string]
  handoff: [id: string]
}>()

const draft = ref<Record<string, string>>(
  Object.fromEntries((props.action.fields ?? []).map(field => [field.key, field.value])),
)
const receipt = computed(() => props.action.receipt)
const expanded = ref(!props.folded || Boolean(receipt.value))
const pending = ref<'confirm' | 'dismiss'>()
const error = ref('')
const lastAttempt = ref<{ key: string; fields: string }>()
const media = computed(() => receipt.value?.media)
const copied = ref('')
const previewError = ref(false)
let disposed = false
onBeforeUnmount(() => { disposed = true })

function resolveChild(result: Action) {
  if (!receipt.value) return
  const actions = receipt.value.actions?.map(a => a.id === result.id ? result : a)
  emit('resolved', { ...props.action, receipt: { ...receipt.value, actions } })
}

async function submit(operation: 'confirm' | 'dismiss') {
  const { action, token } = props
  if (props.locked || pending.value || receipt.value || action.dismissed || action.expired || props.superseded) return
  pending.value = operation
  emit('pending', true)
  error.value = ''
  try {
    // Reuse the request key if a response was lost. An edited draft is a different request.
    const fields = JSON.stringify(draft.value)
    if (!lastAttempt.value || lastAttempt.value.fields !== fields) {
      lastAttempt.value = { key: newKey('action'), fields }
    }
    const body = operation === 'dismiss'
      ? { confirmed: true }
      : { confirmed: true, fields: draft.value, requestKey: lastAttempt.value.key }
    const result: Receipt = await api(token, '/copilot/actions/' + encodeURIComponent(action.id) + '/' + operation, body)
    if (disposed) return
    if (!result.message) throw new Error('未收到操作回执，请重试以核对结果。')
    emit('resolved', { ...action, dismissed: operation === 'dismiss', receipt: result })
  } catch (cause) {
    error.value = messageFor(cause)
  } finally {
    pending.value = undefined
    if (!disposed) emit('pending', false)
  }
}

async function copyCaption() {
  if (!media.value?.caption) return
  try {
    await navigator.clipboard.writeText(media.value.caption)
    copied.value = '已复制文案'
  } catch {
    copied.value = '无法访问剪贴板，请选中文案手动复制。'
  }
}
</script>

<template>
  <div v-if="!receipt && (action.dismissed || superseded) && action.kind !== 'visit.select'" class="cp-muted cp-retired">
    {{ action.title }} · {{ superseded ? '已有新回复' : '草稿已撤回' }}
  </div>
  <div v-else-if="action.kind === 'navigate' && action.target" class="cp-link-row">
    <button type="button" class="cp-link" :disabled="locked" :title="action.detail"
            @click="emit('navigate', action.target)">
      {{ action.button || action.title }}<UiIcon name="arrow" :size="16" />
    </button>
  </div>
  <div v-else-if="receipt || (!superseded && !action.dismissed)" class="cp-action">
    <template v-if="receipt">
      <BookingReceipt v-if="action.kind === 'visit.book'" :action="action" :receipt="receipt" />
      <div class="cp-outcome" role="status" :class="{ withdrawn: action.dismissed }">
        <UiIcon :name="action.dismissed ? 'clock' : 'task'" :size="18" />
        <div>
          <strong>{{ action.title }}</strong>
          <p>{{ receipt.message }}</p>
        </div>
      </div>
      <div v-if="media" class="cp-media">
        <div v-if="media.poster || media.video" class="cp-previews">
          <img v-if="media.poster" :src="'data:image/png;base64,' + media.poster"
               alt="栖屿推广海报" @error="previewError = true" />
          <video v-if="media.video" :src="'data:video/mp4;base64,' + media.video"
                 aria-label="栖屿推广短片" controls playsinline preload="metadata" @error="previewError = true" />
        </div>
        <p v-if="previewError" role="alert">部分预览无法加载，请下载后查看。</p>
        <p v-if="media.caption">{{ media.caption }}</p>
        <div class="cp-choices">
          <button v-if="media.caption" class="cp-chip" type="button" @click="copyCaption">复制文案</button>
          <a v-if="media.poster" class="cp-chip" :href="'data:image/png;base64,' + media.poster"
             download="栖屿-推广海报.png">下载海报</a>
          <a v-if="media.video" class="cp-chip" :href="'data:video/mp4;base64,' + media.video"
             download="栖屿-推广短片.mp4">下载短片</a>
          <span v-if="copied" role="status">{{ copied }}</span>
        </div>
      </div>
      <div v-if="receipt?.taskId || receipt?.target" class="cp-choices">
        <button v-if="receipt.taskId" class="cp-link" type="button" :disabled="locked"
                @click="emit('handoff', receipt.taskId)">打开人工会话 <UiIcon name="arrow" :size="16" /></button>
        <button v-else-if="receipt.target" class="cp-link" type="button" :disabled="locked"
                @click="emit('navigate', receipt.target)">查看{{ receipt.target }} <UiIcon name="arrow" :size="16" /></button>
      </div>
      <CopilotAction v-for="(next, index) in receipt?.actions" :key="next.id"
                     :action="next" :token="token" :locked="locked" :folded="index > 0" :superseded="superseded"
                     @navigate="emit('navigate', $event)" @handoff="emit('handoff', $event)"
                     @pending="emit('pending', $event)" @resolved="resolveChild" />
    </template>
    <p v-else-if="action.expired" class="cp-muted">{{ action.title }}已过期，请重新提问以获取最新方案。</p>
    <template v-else-if="action.kind === 'visit.select'">
      <button class="cp-slot" type="button" :disabled="locked" @click="submit('confirm')">
        <span><strong>{{ action.title }}</strong>{{ action.detail }}</span>
        <span>{{ pending ? '核对中…' : action.button }}<UiIcon name="chevron" :size="15" /></span>
      </button>
      <p v-if="error" role="alert" class="cp-error">{{ error }} 可以重新选择时段。</p>
    </template>
    <template v-else>
      <button class="cp-summary" type="button" :aria-expanded="expanded" @click="expanded = !expanded">
        <strong>{{ action.title }}</strong>
        <span>{{ expanded ? '待核对' : '展开核对' }}</span>
        <UiIcon name="chevron" :size="16" />
      </button>
      <div v-show="expanded" class="cp-review">
        <p v-if="action.detail">{{ action.detail }}</p>
        <label v-for="field in action.fields" :key="field.key">
          <span>{{ field.label }} <small v-if="draft[field.key] !== field.value">已修改</small></span>
          <textarea v-if="field.multiline" v-model="draft[field.key]" maxlength="2000" :disabled="locked" rows="3"></textarea>
          <input v-else v-model="draft[field.key]" maxlength="2000" :disabled="locked" />
        </label>
        <p v-if="error" role="alert" class="cp-error">{{ error }} 再次点击对应按钮可重试。</p>
        <div class="cp-confirm">
          <button class="cp-link" type="button" :disabled="locked" @click="submit('dismiss')">
            {{ pending === 'dismiss' ? '正在撤回…' : '撤回草稿' }}
          </button>
          <button class="cp-primary" type="button" :disabled="locked" @click="submit('confirm')">
            {{ pending === 'confirm' ? '正在处理…' : action.button || '确认提交' }}
          </button>
        </div>
      </div>
    </template>
  </div>
</template>
