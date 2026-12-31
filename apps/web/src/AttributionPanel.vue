<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { errorMessage, fen } from './api'

const props = defineProps<{ token: string }>()
const rows = ref<any[]>([])
const error = ref('')
const loading = ref(false)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const response = await fetch('/api/growth/attribution', { headers: { Authorization: 'Bearer ' + props.token } })
    const data = await response.json()
    if (!response.ok) throw new Error(errorMessage(data, '归因统计暂时无法读取'))
    rows.value = data.items || []
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '归因统计暂时无法读取'
  } finally {
    loading.value = false
  }
}

watch(() => props.token, load, { immediate: true })
</script>

<template>
  <section class="attribution-panel panel" aria-label="活动归因">
    <header class="panel-title"><div><h2>活动归因漏斗</h2><p>从入口、咨询、查档到到店和实收，统一按本机服务端事实统计。</p></div><button class="secondary" :disabled="loading" @click="load">{{ loading ? '读取中…' : '刷新' }}</button></header>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <div v-if="rows.length" class="attribution-grid">
      <article v-for="row in rows" :key="row.campaignId || 'unknown'" class="attribution-row">
        <div><b>{{ row.name }}</b><small>{{ row.channel }}{{ row.sampleEnough ? '' : ' · 样本不足' }}</small></div>
        <div class="attribution-facts"><span>入口 <b>{{ row.entryViewed }}</b></span><span>咨询 <b>{{ row.consultStarted }}</b></span><span>查档 <b>{{ row.slotChecked }}</b></span><span>预约 <b>{{ row.scheduled }}</b></span><span>到店 <b>{{ row.arrived }}</b></span><span>净收 <b>¥{{ fen(row.netFen) }}</b></span></div>
      </article>
    </div>
    <p v-else-if="!loading" class="subtle">还没有可展示的活动事件。新的入口和预约会在这里形成漏斗。</p>
    <small class="attribution-note">本机活动统计，不代表平台官方回执。</small>
  </section>
</template>

<style scoped>
.attribution-panel{display:grid;gap:14px}.panel-title{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}.panel-title h2{margin:0;font-size:18px}.panel-title p{margin:5px 0 0;color:var(--color-muted);font-size:13px}.attribution-grid{display:grid;gap:10px}.attribution-row{display:grid;gap:10px;padding:14px;border:1px solid var(--border);border-radius:12px;background:#fbf9fa}.attribution-row>div:first-child{display:flex;justify-content:space-between;gap:10px}.attribution-row small,.attribution-note{color:var(--color-muted);font-size:12px}.attribution-facts{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px}.attribution-facts span{padding:8px;background:#fff;border-radius:8px;color:var(--color-muted);font-size:12px}.attribution-facts b{display:block;color:var(--color-text);font-size:16px;margin-top:3px}@media(max-width:760px){.attribution-facts{grid-template-columns:repeat(3,minmax(0,1fr))}.panel-title{display:block}.panel-title button{margin-top:10px}}
</style>
