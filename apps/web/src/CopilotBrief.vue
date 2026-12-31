<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { api } from './api'
import { messageFor, type Action, type Turn } from './CopilotTypes'

const props = defineProps<{ token: string; turn: Turn; locked: boolean; storeName?: string }>()
const busy = ref(false)
const error = ref('')
let disposed = false
onBeforeUnmount(() => { disposed = true })

function sameReply(turn: Turn) {
  const original = props.turn
  return turn.text === original.text && turn.answer === original.answer &&
    JSON.stringify(turn.evidence) === JSON.stringify(original.evidence) &&
    turn.actions.length === original.actions.length &&
    turn.actions.every((item, index) => item.id === original.actions[index].id)
}

function status(action: Action) {
  if (action.dismissed) return '已撤回'
  if (action.expired) return '已过期'
  if (action.receipt) return '已有回执'
  return '待核对，尚未提交'
}

function documentText(turn: Turn, date: string) {
  // Keep amounts and metric definitions exactly as returned by the store tools.
  const stores = turn.evidence.flatMap(line => {
    const match = line.match(/^(.+) · (?:实收|待服务) /)
    return match ? [match[1]] : []
  })
  const actions = turn.actions.filter(action => action.kind !== 'navigate')
  const reviews = actions.map(action => '【' + status(action) + '】' + action.title + '\r\n' + action.detail)
  const receipts = actions.flatMap(action => action.receipt && !action.dismissed ? [action.receipt.message] : [])
  const scope = stores.length ? stores.join('、') : props.storeName || '本店'
  return [
    '栖屿 · 经营简报',
    '门店范围　' + scope,
    '导出日期　' + date + '（上海时间）',
    '答复方式　' + (turn.mode === 'live' ? '在线模型' : '本地规则'),
    '', '一、经营答复', turn.answer,
    '', '二、数据依据', ...turn.evidence,
    '已查阅　' + turn.tools.join('、'),
    '', '三、建议核对项', ...(reviews.length ? reviews : ['本次没有待核对的操作。']),
    ...turn.suggestions.map(text => '可继续了解　' + text),
    '', '四、操作回执', ...(receipts.length ? receipts : ['本次没有已提交的操作回执。']),
  ].join('\r\n')
}

async function download() {
  if (busy.value || props.locked) return
  busy.value = true
  error.value = ''
  try {
    // Refresh permissions and action outcomes before exporting a historical answer.
    const path = '/copilot/threads/' + encodeURIComponent(props.turn.threadId)
    const { turns }: { turns: Turn[] } = await api(props.token, path)
    if (disposed) return
    const reply = turns.find(sameReply)
    if (!reply) throw new Error('会话内容已变化，请重新打开后再导出。')
    const date = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date())
    const file = new Blob(['\uFEFF', documentText(reply, date)], { type: 'text/plain;charset=utf-8' })
    const link = document.createElement('a')
    link.href = URL.createObjectURL(file)
    link.download = '栖屿-经营简报-' + date + '.txt'
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(link.href), 3000)
  } catch (cause) {
    error.value = messageFor(cause)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <button type="button" class="cp-link cp-export" :disabled="busy || locked" @click="download">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
         stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>
    </svg>
    {{ busy ? '正在核对…' : '导出简报' }}
  </button>
  <p v-if="error" role="alert" class="cp-error">{{ error }}</p>
</template>
