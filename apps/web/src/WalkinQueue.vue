<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, newKey } from './api'
import UiIcon from './UiIcon.vue'

interface Option { id: string; name: string }
interface Visit { id: string; customerName: string; serviceName: string; version: number }
interface Waiting extends Visit { customer: string; service: string; note: string; at: string }
interface Reminder extends Visit { start: string; staffName: string; denied: boolean; remindedAt: string | null }
interface Desk { day: string; customers: Option[]; services: Option[]; queue: Waiting[]; reminders: Reminder[] }

const props = defineProps<{ token: string }>()
const emit = defineEmits<{ book: [value: { customer: string; service: string; queueId: string }] }>()
const desk = ref<Desk>()
const customer = ref(''), service = ref(''), note = ref('')
const busy = ref(false), error = ref(''), notice = ref('')
const pending = computed(() => desk.value?.reminders.filter(r => !r.remindedAt && !r.denied).length ?? 0)
const localTime = (iso: string) => iso.slice(5, 16).replace('T', ' ')
let sequence = 0
let registrationKey = ''

watch([customer, service, note], () => { registrationKey = '' })
watch(() => props.token, () => {
  desk.value = undefined
  customer.value = service.value = note.value = registrationKey = ''
  void update()
}, { immediate: true })

async function update(action?: { path: string; body: Record<string, unknown>; message: string }) {
  const run = ++sequence
  const token = props.token
  busy.value = true
  error.value = notice.value = ''
  try {
    if (action) {
      const result = await api(token, '/walkins' + action.path, { ...action.body, confirmed: true })
      if (run !== sequence) return
      notice.value = action.message
      if (action.path === '') {
        customer.value = service.value = note.value = ''
        if (result.status !== 'waiting') notice.value = '此登记已处理，未重复排队。'
      }
    }
    const result: Desk = await api(token, '/walkins')
    if (run === sequence) desk.value = result
  } catch (e) {
    if (run !== sequence) return
    error.value = e instanceof Error ? e.message : '读取失败，请刷新后重试'
    if (!action || notice.value) desk.value = undefined
  } finally {
    if (run === sequence) busy.value = false
  }
}

function register() {
  const person = desk.value?.customers.find(p => p.id === customer.value)
  const item = desk.value?.services.find(s => s.id === service.value)
  if (!desk.value || !person || !item || busy.value) return
  const memo = note.value ? '\n备注　' + note.value : ''
  if (!window.confirm('为 ' + person.name + ' 登记今日排队？\n' + item.name + memo + '\n只登记排队，暂不占用档期。')) return
  registrationKey ||= newKey('walkin')
  void update({ path: '', message: '已加入今日队列，可查档安排服务。',
    body: { day: desk.value.day, customer: person.id, service: item.id, note: note.value, key: registrationKey } })
}

function cancel(row: Waiting) {
  if (busy.value || !window.confirm('确认取消 ' + row.customerName + ' 的「' + row.serviceName + '」排队登记？')) return
  void update({ path: '/' + row.id + '/cancel', body: { version: row.version }, message: '已取消排队。' })
}

function mark(row: Reminder) {
  if (busy.value || !window.confirm('确认已人工提醒 ' + row.customerName + '？\n' + localTime(row.start)
    + '　' + row.serviceName + '\n仅记录已完成的提醒，系统不会发送消息。')) return
  void update({ path: '/reminders/' + encodeURIComponent(row.id), body: { version: row.version },
    message: '已记录人工提醒，系统未发送消息。' })
}

function canSchedule(row: Waiting) {
  return desk.value?.customers.some(p => p.id === row.customer)
    && desk.value.services.some(s => s.id === row.service)
}
</script>

<template>
  <section class="panel walkins" :aria-busy="busy">
    <div class="spread">
      <h2><UiIcon name="users" /> 临时到店 <span v-if="desk">{{ desk.queue.length }} 位等候</span></h2>
      <button type="button" class="secondary" :disabled="busy" @click="update()">刷新队列</button>
    </div>
    <p role="alert" class="error" v-if="error">{{ error }}</p>
    <p role="status" class="result-note" v-if="notice">{{ notice }}</p>
    <p v-if="busy && !desk" role="status">正在读取队列和提醒…</p>
    <template v-if="desk">
      <p>登记仅当天有效。新客请先建档，查档并确认预约后才会保留时段。</p>
      <form v-if="desk.customers.length && desk.services.length" @submit.prevent="register">
        <label>本店顾客
          <select v-model="customer" required :disabled="busy">
            <option disabled value="">选择已建档顾客</option>
            <option v-for="p in desk.customers" :key="p.id" :value="p.id">{{ p.name }} · {{ p.id.slice(-6) }}</option>
          </select>
        </label>
        <label>护理项目
          <select v-model="service" required :disabled="busy">
            <option disabled value="">选择在售项目</option>
            <option v-for="s in desk.services" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select>
        </label>
        <label>备注（选填）<input v-model.trim="note" maxlength="160" :disabled="busy" placeholder="如需在下午三点前离店"></label>
        <button :disabled="busy || !customer || !service">核对并排队</button>
      </form>
      <p v-else>{{ desk.customers.length ? '本店暂无在售项目。' : '本店暂无已建档顾客。' }}</p>
      <div v-for="(row, index) in desk.queue" :key="row.id" class="spread walkin-row">
        <div>
          <b>{{ index + 1 }}　{{ row.customerName }}</b> · {{ row.serviceName }}
          <p>{{ row.at.slice(11, 16) }} 登记　{{ row.note }}</p>
          <p v-if="!canSchedule(row)">顾客已停用或项目已下架，请核实后取消排队。</p>
        </div>
        <div class="actions">
          <button :disabled="busy || !canSchedule(row)"
            @click="emit('book', { customer: row.customer, service: row.service, queueId: row.id })">查档预约</button>
          <button class="secondary" :disabled="busy" @click="cancel(row)">取消排队</button>
        </div>
      </div>
      <details>
        <summary><UiIcon name="clock" :size="18" /> 到店前提醒 <span>未来 24 小时 · {{ pending }} 位待提醒</span></summary>
        <p>按预约时间排列。请先核对顾客联系偏好，人工提醒后再登记。系统不会发送消息。</p>
        <p v-if="!desk.reminders.length">未来 24 小时暂无到店预约。</p>
        <div v-for="row in desk.reminders" :key="row.id" class="spread walkin-row">
          <div>
            <b>{{ localTime(row.start) }}　{{ row.customerName }}</b>
            <p>{{ row.serviceName }} · {{ row.staffName }}</p>
          </div>
          <span v-if="row.remindedAt">{{ localTime(row.remindedAt) }} 已人工提醒</span>
          <span v-else-if="row.denied">顾客已拒绝联系</span>
          <button v-else class="secondary" :disabled="busy" @click="mark(row)">登记已人工提醒</button>
        </div>
      </details>
    </template>
  </section>
</template>

<style scoped>
.walkins { min-width: 0; overflow-wrap: anywhere }
.spread, .actions, h2 { display: flex; align-items: center; gap: 10px; flex-wrap: wrap }
.spread { justify-content: space-between }
h2 { font-size: 18px }
h2 svg, summary svg { color: var(--color-cta); vertical-align: middle }
span { font-size: 13px; font-weight: 500; color: var(--color-muted) }
p { color: var(--color-muted); margin: 5px 0 0 }
p.error { color: var(--color-cta) }
form { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)) auto; align-items: end; gap: 12px; margin: 16px 0 }
label, select, input { margin: 0; min-width: 0; width: 100% }
label { display: grid; gap: 5px }
.walkin-row, details { border-top: 1px solid var(--color-border); padding-top: 14px; margin-top: 14px }
summary { cursor: pointer; font-weight: 600; line-height: 2; padding: 4px 0 }
summary span { margin-left: 8px; white-space: nowrap }
@media (max-width: 960px) { form { grid-template-columns: repeat(2, minmax(0, 1fr)) } }
@media (max-width: 560px) {
  .walkins { padding: 16px }
  form { grid-template-columns: minmax(0, 1fr) }
  .actions { width: 100% }
  .actions button { flex: 1 }
  button { min-height: 42px }
}
</style>
