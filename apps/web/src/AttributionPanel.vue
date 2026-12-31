<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { errorMessage, fen } from './api'

const props = defineProps<{ token: string }>()
const rows = ref<any[]>([])
const error = ref('')
const loading = ref(false)
const channel = ref('all')
const campaign = ref('all')
const channelNames: Record<string,string> = { store:'店内展示', dy:'抖音', wx:'视频号', xhs:'小红书', moment:'朋友圈', unknown:'未知来源' }
const availableChannels = computed(() => Array.from(new Set(rows.value.map(row => row.channel || 'unknown'))))
const visibleRows = computed(() => rows.value.filter(row =>
  (channel.value === 'all' || (row.channel || 'unknown') === channel.value) &&
  (campaign.value === 'all' || (row.campaignId || 'unknown') === campaign.value)))
const selectedLabel = (value: string) => channelNames[value] || value || '未知来源'

async function load() {
  loading.value = true
  error.value = ''
  try {
    const query = new URLSearchParams()
    if (channel.value !== 'all') query.set('channel', channel.value)
    if (campaign.value !== 'all' && campaign.value !== 'unknown') query.set('campaignId', campaign.value)
    const response = await fetch('/api/growth/attribution' + (query.size ? '?' + query : ''), { headers: { Authorization: 'Bearer ' + props.token } })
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
watch([channel, campaign], load)
</script>

<template>
  <section class="attribution-panel panel" aria-label="活动归因">
    <header class="panel-title"><div><h2>活动归因漏斗</h2><p>从入口、咨询、查档到到店和实收，统一按本机服务端事实统计。</p></div><button class="secondary" :disabled="loading" @click="load">{{ loading ? '读取中…' : '刷新' }}</button></header>
    <div class="attribution-filters" aria-label="归因筛选">
      <label>渠道<select v-model="channel"><option value="all">全部渠道</option><option v-for="item in availableChannels" :key="item" :value="item">{{ selectedLabel(item) }}</option></select></label>
      <label>活动<select v-model="campaign"><option value="all">全部活动</option><option v-for="row in rows" :key="row.campaignId || 'unknown'" :value="row.campaignId || 'unknown'">{{ row.name }}</option></select></label>
      <span class="attribution-scope">本机统计 · 仅服务端事实</span>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <div v-if="visibleRows.length" class="attribution-grid">
      <article v-for="row in visibleRows" :key="row.campaignId || 'unknown'" class="attribution-row">
        <div><b>{{ row.name }}</b><small>{{ selectedLabel(row.channel) }}{{ row.sampleEnough ? '' : ' · 样本不足，暂不下结论' }}</small></div>
        <div class="attribution-facts"><span>入口 <b>{{ row.entryViewed }}</b></span><span>咨询 <b>{{ row.consultStarted }}</b></span><span>查档 <b>{{ row.slotChecked }}</b></span><span>预约 <b>{{ row.scheduled }}</b></span><span>到店 <b>{{ row.arrived }}</b></span><span>净收 <b>¥{{ fen(row.netFen) }}</b></span></div>
        <small v-if="!row.campaignId" class="unknown-note">该记录没有可验证的活动来源，已单列为未知来源。</small>
      </article>
    </div>
    <p v-else-if="!loading" class="subtle">{{ rows.length ? '当前筛选没有活动事件。' : '还没有可展示的活动事件。新的入口和预约会在这里形成漏斗。' }}</p>
    <small class="attribution-note">本机活动统计，不代表平台官方回执。平台未接入时，发布状态以人工回填和未知回执为准。</small>
  </section>
</template>

<style scoped>
.attribution-panel{display:grid;gap:14px}.panel-title{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}.panel-title h2{margin:0;font-size:18px}.panel-title p{margin:5px 0 0;color:var(--color-muted);font-size:13px}.attribution-filters{display:flex;align-items:end;flex-wrap:wrap;gap:10px;padding:12px;background:#faf7f8;border-radius:12px}.attribution-filters label{display:grid;gap:5px;margin:0;color:var(--color-muted);font-size:12px}.attribution-filters select{min-width:150px;padding:8px 10px}.attribution-scope{margin-left:auto;color:var(--color-muted);font-size:12px}.attribution-grid{display:grid;gap:10px}.attribution-row{display:grid;gap:10px;padding:14px;border:1px solid var(--border);border-radius:12px;background:#fbf9fa}.attribution-row>div:first-child{display:flex;justify-content:space-between;gap:10px}.attribution-row small,.attribution-note,.unknown-note{color:var(--color-muted);font-size:12px}.attribution-facts{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px}.attribution-facts span{padding:8px;background:#fff;border-radius:8px;color:var(--color-muted);font-size:12px}.attribution-facts b{display:block;color:var(--color-text);font-size:16px;margin-top:3px}@media(max-width:760px){.attribution-facts{grid-template-columns:repeat(3,minmax(0,1fr))}.panel-title{display:block}.panel-title button{margin-top:10px}.attribution-scope{margin-left:0;width:100%}.attribution-filters select{min-width:0;width:100%}}
</style>
