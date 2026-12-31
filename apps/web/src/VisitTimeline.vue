<script setup lang="ts">
import { computed, ref } from 'vue'
import UiIcon from './UiIcon.vue'
import { fen } from './api'

type Visit = {
  id: string; serviceName: string; staffName?: string; start: string; end: string
  status: string; priceFen?: number | null
}
const props = defineProps<{ appointments: Visit[]; showCalendar?: boolean }>()
const emit = defineEmits<{ open: [value: { id: string; date: string }] }>()
const expanded = ref(false)
const limit = 4
const statusNames: Record<string, string> = {
  completed: '已完成', scheduled: '待到店', arrived: '已到店', in_service: '服务中', cancelled: '已取消', absent: '未到店',
}
const dateFormat = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
})
const timeFormat = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})
const rows = computed(() => (expanded.value ? props.appointments : props.appointments.slice(0, limit)).map(a => ({
  ...a, date: dateFormat.format(new Date(a.start)), time: timeFormat.format(new Date(a.start)),
  finish: timeFormat.format(new Date(a.end)),
})))
</script>

<template>
  <ol v-if="appointments.length" class="visits">
    <li v-for="row in rows" :key="row.id" :data-state="row.status">
      <time :datetime="row.start">{{ row.date.slice(5) }}<small>{{ row.date.slice(0,4) }}</small></time>
      <details>
        <summary>
          <span><b>{{ row.serviceName || '护理服务' }}</b><small>{{ row.time }} · {{ row.staffName || '待分配' }}</small></span>
          <span class="visit-state">{{ statusNames[row.status] || row.status }}</span>
          <UiIcon name="chevron" :size="15"/>
        </summary>
        <div class="more">
          <span>预约时段 {{ row.time }}–{{ row.finish }}</span>
          <span v-if="row.priceFen != null">项目标价 ¥{{ fen(row.priceFen) }}</span>
          <button v-if="showCalendar" class="text-button" @click="emit('open', {id:row.id, date:row.date})">在日历查看 <UiIcon name="arrow" :size="14"/></button>
        </div>
      </details>
    </li>
  </ol>
  <p v-else class="subtle">暂无预约记录。</p>
  <button v-if="appointments.length > limit" class="text-button more-visits" :aria-expanded="expanded" @click="expanded = !expanded">
    {{ expanded ? '收起记录' : '查看全部 ' + appointments.length + ' 条记录' }}
  </button>
</template>

<style scoped>
.visits{padding:0;margin:0;list-style:none}
.visits li{display:grid;grid-template-columns:66px minmax(0,1fr);--ink:#923b51;--wash:#f8eff2}
.visits [data-state=completed],.visits [data-state=in_service],.visits [data-state=arrived]{--ink:#286854;--wash:#edf6f2}
.visits [data-state=cancelled],.visits [data-state=absent]{--ink:#655f68;--wash:#f1f1f4}
.visits time{padding:14px 0 10px;font-size:14px;font-variant-numeric:tabular-nums;font-weight:600}
.visits small{display:block;font-weight:400;font-size:13px;color:var(--color-muted);margin-top:3px}
.visits details{position:relative;padding-left:18px;min-width:0}
.visits details::before,.visits details::after{content:'';position:absolute;left:0;top:24px;bottom:-24px;width:1px;background:#e4dbe1}
.visits details::after{left:-4px;top:20px;width:9px;height:9px;border-radius:50%;background:var(--ink);box-shadow:0 0 0 4px var(--wash)}
.visits li:last-child details::before{display:none}
.visits li+li summary{border-top:1px solid var(--color-border)}
.visits summary{cursor:pointer;display:grid;align-items:center;grid-template-columns:minmax(0,1fr) auto 15px;gap:8px;padding:14px 0;overflow-wrap:anywhere}
.visits summary::-webkit-details-marker{display:none}
.visits summary svg{color:var(--color-muted)}
.visits details[open] summary svg{transform:rotate(90deg)}
.visits .visit-state{font-size:12px;color:var(--ink);background:var(--wash);padding:4px 8px;border-radius:7px}
.more{display:flex;align-items:center;gap:5px 18px;flex-wrap:wrap;font-size:13px;border-radius:10px;background:#f6f6f8;padding:10px 12px;margin-bottom:12px}
.more .text-button,.more-visits{color:#923b51;font-size:13px}
.more-visits{width:100%;padding:11px;border-top:1px solid var(--color-border);border-radius:0}
</style>
