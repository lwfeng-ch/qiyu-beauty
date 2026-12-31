<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import UiIcon from './UiIcon.vue'
import CustomerBenefits from './CustomerBenefits.vue'
import VisitTimeline from './VisitTimeline.vue'

const props = defineProps<{ token: string; customerId: string; services?: {id: string; name: string}[]; today?: string }>()
const emit = defineEmits<{open: [value: {id: string; date: string}]}>()
type Profile = {
  id: string; name: string; balanceFen: number; lastVisitDate?: string
  cards: InstanceType<typeof CustomerBenefits>['$props']['cards']
  money: {ordersCount: number; paidFen: number; refundedFen: number; netFen: number}
  contactPrefs: {denied: boolean; allowMarketing: boolean}
}
type CustomerHistory = {
  customer: string; appointments: InstanceType<typeof VisitTimeline>['$props']['appointments']
  careRecords: {appointment: string; revision: number; summary: string; aftercare?: string}[]
}
const profile = ref<Profile>(), history = ref<CustomerHistory>(), busy = ref(false), error = ref('')
const controller = new AbortController()
const currency = new Intl.NumberFormat('zh-CN', {style:'currency',currency:'CNY'})
function money(value: number) { return currency.format((value || 0) / 100) }
async function read(path: string) {
  const response = await fetch('/api/customers/' + encodeURIComponent(props.customerId) + path, {
    signal: controller.signal, headers: {Authorization: 'Bearer ' + props.token},
  })
  const body = await response.json()
  if (!response.ok) throw new Error(body.detail?.message || '档案暂时无法读取')
  return body
}
async function load() {
  busy.value = true
  error.value = ''
  try {
    const [p, h] = await Promise.all([read('/profile'), read('/history')])
    if (p.id !== props.customerId || h.customer !== props.customerId) throw new Error('请重新打开本人档案')
    profile.value = p
    history.value = h
  } catch (e) {
    if (!controller.signal.aborted) {
      profile.value = history.value = undefined
      error.value = e instanceof Error ? e.message : '档案暂时无法读取'
    }
  } finally { busy.value = false }
}
onMounted(load)
onUnmounted(() => controller.abort())
</script>

<template>
  <section class="self-profile">
    <div class="page-heading">
      <span class="eyebrow">个人护理</span>
      <div class="profile-title"><h1>我的档案</h1><button class="secondary" :disabled="busy" @click="load">刷新</button></div>
    </div>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="busy" role="status" class="subtle">正在读取档案…</p>
    <div v-if="profile && history" class="profile-grid">
      <section class="panel wallet">
        <div class="profile-title">
          <h2><UiIcon name="bag"/>权益与余额</h2>
          <span>{{ profile.name }}</span>
        </div>
        <div class="balance">
          <span>账户余额</span><strong>{{ money(profile.balanceFen) }}</strong>
          <span>最近到店　{{ profile.lastVisitDate || '暂无记录' }}</span>
          <svg viewBox="0 0 160 155" fill="none" aria-hidden="true">
            <ellipse v-for="i in 9" :key="i" cx="80" cy="78" rx="76" ry="28" :transform="'rotate(' + (i * 20) + ' 80 78)'"/>
          </svg>
        </div>
        <CustomerBenefits :cards="profile.cards || []" :services="services" :today="today"/>
      </section>
      <section class="panel spending">
        <div class="profile-title">
          <h2><UiIcon name="chart"/>消费汇总</h2>
          <span>订单 {{ profile.money.ordersCount }} 笔</span>
        </div>
        <dl>
          <div><dt>实收</dt><dd>{{ money(profile.money.paidFen) }}</dd></div>
          <div><dt>实退</dt><dd>{{ money(profile.money.refundedFen) }}</dd></div>
          <div><dt>消费净额</dt><dd>{{ money(profile.money.netFen) }}</dd></div>
        </dl>
        <div class="contact"><UiIcon name="chat" :size="17"/>联系许可
          <b>{{ profile.contactPrefs.denied ? '已拒联' : profile.contactPrefs.allowMarketing ? '允许营销联络' : '仅必要联络' }}</b>
        </div>
      </section>
      <section class="panel">
        <div class="profile-title">
          <h2><UiIcon name="calendar"/>预约记录</h2><span>最近 {{ history.appointments.length }} 条</span>
        </div>
        <VisitTimeline :appointments="history.appointments" show-calendar @open="emit('open',$event)"/>
      </section>
      <section class="panel">
        <div class="profile-title">
          <h2><UiIcon name="heart"/>已发布护理摘要</h2><span>{{ history.careRecords.length }} 条</span>
        </div>
        <div v-if="!history.careRecords.length" class="no-notes">
          <UiIcon name="heart" :size="28"/><p>暂无已发布护理摘要。</p>
          <span>美容师发布后，可在这里查看护理建议。</span>
        </div>
        <article v-for="c in history.careRecords" :key="c.appointment+'-'+c.revision" class="care-note">
          <b>{{ history.appointments.find(a=>a.id === c.appointment)?.serviceName || '护理记录' }}</b>
          <p>{{ c.summary }}</p>
          <div v-if="c.aftercare"><b>护理建议</b><p>{{ c.aftercare }}</p></div>
        </article>
      </section>
    </div>
  </section>
</template>

<style scoped>
.self-profile{color:#352330;overflow-wrap:anywhere}
.profile-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:start}
.profile-grid .panel{min-width:0}
.profile-grid .wallet,.profile-grid .spending{align-self:stretch}
.profile-title,.contact,h2{display:flex;align-items:center;gap:9px}
.profile-title{justify-content:space-between}
.panel .profile-title{margin-bottom:15px}
.profile-title>span{font-size:13px;color:var(--color-muted)}
h2 svg,.contact svg{color:#923b51}
.balance{background:linear-gradient(112deg,#352330,#633648);padding:18px 21px;border-radius:12px;overflow:hidden;position:relative;color:white;margin-bottom:12px}
.balance strong,.balance span{position:relative;z-index:1;display:block}
.balance strong{font-size:30px;font-weight:600;letter-spacing:.01em;margin:3px 0 12px}
.balance span{color:#f1e4eb;font-size:13px}
.balance svg{position:absolute;right:-19px;top:-15px;width:172px;stroke:#e8bbcc;opacity:.27}
.spending{display:flex;flex-direction:column}
.spending dl{margin:0 0 14px;font-size:14px}
.spending dl div{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:10px 0}
.spending dt{color:var(--color-muted)}
.spending dd{margin:0;font-weight:600;font-size:16px;font-variant-numeric:tabular-nums}
.spending dl div:last-child{border-top:1px solid var(--color-border);margin-top:3px}
.spending dl div:last-child dd{font-size:23px;color:#286854}
.contact{margin-top:auto;background:#f6f6f8;border-radius:10px;padding:13px;font-size:13px}
.contact b{margin-left:auto}
.no-notes{text-align:center;padding:26px 10px 22px;background:#f6f6f8;border-radius:12px}
.no-notes svg{color:#923b51;margin-bottom:7px}
.no-notes span{color:var(--color-muted);font-size:13px}
.care-note{padding:10px 0}
.care-note+.care-note{border-top:1px solid var(--color-border);margin-top:8px}
.care-note p{margin-top:5px;white-space:pre-wrap}
.care-note div{padding:12px 15px;border-radius:10px;background:#edf6f2;color:#286854;margin-top:12px}
@media(max-width:930px){.profile-grid{grid-template-columns:1fr;gap:13px}}
</style>
