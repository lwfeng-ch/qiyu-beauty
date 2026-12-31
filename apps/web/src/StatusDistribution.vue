<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  label: string
  items: { label: string; count: number; color: string }[]
}>()
const total = computed(() => props.items.reduce((sum, item) => sum + item.count, 0))
const fill = computed(() => {
  if (!total.value) return '#eeedf1'
  let end = 0
  const segments = props.items.filter(item => item.count > 0).map(item => {
    const start = end
    end += item.count
    return item.color + ' ' + start * 100 / total.value + '% ' + end * 100 / total.value + '%'
  })
  return 'conic-gradient(' + segments.join(',') + ')'
})
</script>

<template>
  <div class="distribution">
    <div class="ring" :style="{ background: fill }">
      <div><strong>{{ total }}</strong><span>{{ label }}</span></div>
    </div>
    <ul>
      <li v-for="item in items" :key="item.label">
        <i :style="{ background: item.color }"></i>{{ item.label }}
        <b>{{ item.count }}</b>
        <small>{{ total ? Math.round(item.count / total * 100) + '%' : '—' }}</small>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.distribution { container-type:inline-size; display:flex; align-items:center; justify-content:space-evenly; gap:clamp(14px,2.2cqw,30px); flex:1; min-width:0 }
.ring { display:grid; place-items:center; flex:none; width:clamp(92px,34cqw,134px); aspect-ratio:1; border-radius:50% }
.ring div { display:grid; justify-items:center; align-content:center; border-radius:50%; width:77%; height:77%; background:#fff; color:var(--color-muted); font-size:12px }
.ring strong { color:#352330; font:600 clamp(22px,7cqw,30px)/1.3 var(--qiyu-font-num) }
ul { flex:1; min-width:0; list-style:none; padding:0; margin:0; display:grid; gap:10px }
li { display:flex; align-items:center; gap:8px; font-size:13px; color:#524d56 }
i { width:9px; height:9px; border-radius:3px; flex:none }
b { font-size:15px; font-weight:600; margin-left:auto; color:#352330 }
small { width:37px; text-align:right }
@container (max-width:280px) {
  .ring { width:80px }
  li { gap:5px }
  small { display:none }
}
</style>
