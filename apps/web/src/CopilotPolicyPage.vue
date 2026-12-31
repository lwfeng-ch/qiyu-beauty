<script setup lang="ts">
import { onMounted, ref } from 'vue'

const props = defineProps<{ token: string }>()
const summary = ref<any>()
const error = ref('')

async function load() {
  error.value = ''
  try {
    const response = await fetch('/api/channel-policy/summary', {
      headers: { Authorization: 'Bearer ' + props.token },
    })
    const data = await response.json()
    if (!response.ok) throw new Error(data?.detail?.message || data?.detail || '门店策略暂时无法读取')
    summary.value = data
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '门店策略暂时无法读取'
  }
}

onMounted(() => void load())
</script>

<template>
  <section class="policy-page panel" aria-label="门店策略">
    <header class="panel-title">
      <div><h2>多店 AI 策略</h2><p>跨店只读洞察，本店写入。渠道只使用本机模拟适配器。</p></div>
      <button class="secondary" type="button" @click="load">刷新</button>
    </header>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <template v-if="summary">
      <div class="policy-scope"><strong>当前写入门店</strong><span>{{ summary.store }}</span><small>{{ summary.notice }}</small></div>
      <div class="policy-grid">
        <article v-for="store in summary.readableStores" :key="store.id" class="policy-card">
          <strong>{{ store.name }}</strong><span>{{ store.id === summary.store ? '本店可写入' : '跨店只读' }}</span>
        </article>
      </div>
      <div class="policy-channels"><span v-for="channel in summary.channels" :key="channel.id" class="qiyu-status">{{ channel.name }} · {{ channel.mode }}</span></div>
    </template>
  </section>
</template>

<style scoped>
.policy-page{display:grid;gap:16px}.panel-title{display:flex;justify-content:space-between;gap:14px}.panel-title h2{margin:0}.panel-title p{margin:5px 0 0;color:var(--color-muted);font-size:13px}.policy-scope{display:grid;gap:4px;padding:16px;border-radius:14px;background:#f8edf1}.policy-scope span{font-weight:650;color:#923b51}.policy-scope small{color:var(--color-muted)}.policy-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px}.policy-card{display:grid;gap:7px;padding:15px;border:1px solid var(--border);border-radius:12px;background:#fff}.policy-card span{font-size:12px;color:var(--color-muted)}.policy-channels{display:flex;flex-wrap:wrap;gap:8px}@media(max-width:600px){.panel-title{display:block}.panel-title button{margin-top:10px}}
</style>
