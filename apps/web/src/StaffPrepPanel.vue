<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api, newKey } from './api'
import UiIcon from './UiIcon.vue'

type Match = { appointment: string; revision: number; customer: string; customerName: string; service: string; serviceName: string; staffName: string; bed?: string; start: string; end: string; status: string }
type Preview = { message: string; customers: { id: string; name: string }[]; services: { id: string; name: string; minutes: number }[]; matches: Match[]; needsConfirmation: boolean }
type Preparation = { appointment: { id: string; revision: number; customerName: string; serviceName: string; staffName: string; bed?: string; start: string; end: string; status: string } | null; checklist: string[]; message: string }

const props = defineProps<{ token: string; role: string }>()
const busy = ref(false)
const error = ref('')
const notice = ref('')
const query = ref('')
const preview = ref<Preview>()
const preparation = ref<Preparation>()
const isFrontdesk = computed(() => props.role !== 'staff')

function displayTime(value: string) { return value.slice(5, 16).replace('T', ' ') }

async function loadPreparation() {
  if (isFrontdesk.value) return
  try { preparation.value = await api(props.token, '/frontdesk/prepare') }
  catch (cause) { error.value = cause instanceof Error ? cause.message : '准备清单暂时无法读取' }
}

async function runPreview() {
  if (!query.value.trim() || busy.value) return
  busy.value = true; error.value = ''; notice.value = ''
  try { preview.value = await api(props.token, '/frontdesk/preview', { text: query.value.trim() }) }
  catch (cause) { error.value = cause instanceof Error ? cause.message : '到店核对暂时无法完成' }
  finally { busy.value = false }
}

async function markArrived(row: Match) {
  if (busy.value || !window.confirm('确认顾客已到店？\n' + row.customerName + ' · ' + row.serviceName + '\n' + displayTime(row.start) + ' · ' + (row.staffName || '待安排'))) return
  busy.value = true; error.value = ''; notice.value = ''
  try {
    const result = await api(props.token, '/frontdesk/arrive', { appointmentId: row.appointment, revision: row.revision, requestKey: newKey('arrival'), confirmed: true })
    notice.value = result.deduped ? '这次到店登记已完成，未重复写入。' : '已登记到店，预约版本已更新。'
    await runPreview()
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '到店登记失败，请重新核对' }
  finally { busy.value = false }
}

watch(() => [props.token, props.role], () => { preview.value = undefined; preparation.value = undefined; query.value = ''; error.value = ''; notice.value = ''; void loadPreparation() }, { immediate: true })
onMounted(() => { void loadPreparation() })
</script>

<template>
  <section class="panel staff-prep" :aria-busy="busy">
    <header class="staff-prep-head">
      <div><span class="eyebrow">{{ isFrontdesk ? '前台到店台' : '服务准备' }}</span><h2>{{ isFrontdesk ? '先核对，再登记到店' : '下一单准备清单' }}</h2><p>{{ isFrontdesk ? '用一句话查顾客和项目，确认预约号、资源和时间后再登记。' : '只显示本人下一单，清单用于服务前核对，不会替你写护理记录。' }}</p></div>
      <UiIcon :name="isFrontdesk ? 'users' : 'task'" :size="22" />
    </header>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>
    <template v-if="isFrontdesk">
      <form class="staff-prep-query" @submit.prevent="runPreview">
        <input v-model.trim="query" maxlength="300" placeholder="例如：林知夏到了，做水光沁润补水护理" aria-label="到店核对顾客和项目" :disabled="busy">
        <button :disabled="busy || !query.trim()">{{ busy ? '核对中…' : '开始核对' }} <UiIcon name="arrow" :size="15" /></button>
      </form>
      <p v-if="preview" class="staff-prep-message">{{ preview.message }}</p>
      <div v-if="preview?.matches.length" class="staff-prep-matches">
        <article v-for="row in preview.matches" :key="row.appointment" class="staff-prep-match">
          <div><b>{{ row.customerName }} · {{ row.serviceName }}</b><p>{{ displayTime(row.start) }}–{{ row.end.slice(11, 16) }} · {{ row.staffName }} · {{ row.bed || '未指定床位' }}</p></div>
          <button :disabled="busy || row.status !== 'scheduled'" @click="markArrived(row)">{{ row.status === 'scheduled' ? '确认到店' : row.status }}</button>
        </article>
      </div>
      <p v-else-if="preview" class="empty-note">当前时间范围没有匹配的预约，请核对顾客、项目和预约时间。</p>
    </template>
    <template v-else>
      <div v-if="preparation?.appointment" class="prep-appointment">
        <div class="prep-summary"><b>{{ preparation.appointment.customerName }}</b><span>{{ preparation.appointment.serviceName }} · {{ displayTime(preparation.appointment.start) }}</span><small>{{ preparation.appointment.staffName }} · {{ preparation.appointment.bed || '未指定床位' }} · {{ preparation.appointment.status }}</small></div>
        <ol class="prep-checklist"><li v-for="item in preparation.checklist" :key="item">{{ item }}</li></ol>
        <p class="subtle">{{ preparation.message }}</p>
      </div>
      <p v-else class="empty-note">{{ preparation?.message || '正在读取下一单准备清单…' }}</p>
    </template>
  </section>
</template>

<style scoped>
.staff-prep{display:grid;gap:14px;margin-bottom:18px;padding:22px;border-radius:16px}.staff-prep-head{display:flex;justify-content:space-between;gap:16px}.staff-prep-head h2{margin:5px 0 4px;font-size:20px}.staff-prep-head p,.subtle,.empty-note,.staff-prep-message{margin:0;color:var(--color-muted);font-size:13px}.staff-prep-head>svg{color:var(--color-cta);flex:none;margin-top:5px}.staff-prep-query{display:flex;gap:10px}.staff-prep-query input{flex:1;min-width:0}.staff-prep-query button{white-space:nowrap}.staff-prep-matches{display:grid;gap:9px}.staff-prep-match{display:flex;align-items:center;justify-content:space-between;gap:15px;padding:13px;border:1px solid var(--color-border);border-radius:12px;background:#fbf9fa}.staff-prep-match b{font-size:14px}.staff-prep-match p{margin:5px 0 0;color:var(--color-muted);font-size:12px}.staff-prep-match button{white-space:nowrap}.prep-summary{display:grid;gap:5px;padding:15px;border-radius:12px;background:#35232d;color:#fff}.prep-summary span,.prep-summary small{color:#eadfe4;font-size:12px}.prep-checklist{display:grid;gap:8px;margin:0;padding:0;list-style:none;counter-reset:prep}.prep-checklist li{counter-increment:prep;display:flex;gap:10px;align-items:flex-start;color:var(--color-text);font-size:13px}.prep-checklist li::before{content:counter(prep);display:grid;place-items:center;flex:none;width:22px;height:22px;border-radius:50%;background:#f8e9ee;color:#923b51;font-weight:700}@media(max-width:620px){.staff-prep{padding:16px}.staff-prep-head{align-items:flex-start}.staff-prep-query{display:grid}.staff-prep-query button{width:100%}.staff-prep-match{align-items:flex-start;flex-direction:column}.staff-prep-match button{width:100%}}
</style>
