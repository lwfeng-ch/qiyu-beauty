<script setup lang="ts">
import UiIcon from './UiIcon.vue'

type Pass = { id?: string; serviceId: string; name?: string; remaining: number; validThrough?: string }
const props = defineProps<{ cards: Pass[]; services?: { id: string; name: string }[]; today?: string }>()
function cardStatus(card: Pass) {
  if (card.validThrough && props.today && card.validThrough < props.today) return '已过期'
  if (card.remaining === 0) return '已用完'
  return ''
}
</script>

<template>
  <ul v-if="cards.length" class="passes">
    <li v-for="(card, index) in cards" :key="card.id || index" :class="{inactive: cardStatus(card)}">
      <UiIcon name="bag" :size="20"/>
      <div>
        <b>{{ card.name || services?.find(s => s.id === card.serviceId)?.name || '护理' }}次卡</b>
        <small v-if="card.validThrough">有效至 {{ card.validThrough }}</small>
      </div>
      <span><b>{{ cardStatus(card) || '剩余' }}</b> {{ cardStatus(card) ? ' · 余' : '' }} {{ card.remaining }} 次</span>
    </li>
  </ul>
  <p v-else class="no-card">暂无次卡</p>
</template>

<style scoped>
.passes{display:grid;gap:8px;margin:0;padding:0;list-style:none}
.passes li{display:grid;align-items:center;grid-template-columns:auto minmax(0,1fr) auto;gap:10px;padding:12px 13px;color:#352330;background:#f9f3f5;border:1px solid #eedee4;border-radius:12px;overflow-wrap:anywhere}
.passes small{display:block;color:var(--color-muted);margin-top:3px}
.passes span,.passes svg{color:#923b51}
.passes span{font-size:14px;text-align:right;font-weight:600}
.passes span b{font-size:12px;font-weight:500}
.passes .inactive,.passes .inactive span,.passes .inactive svg,.no-card{color:var(--color-muted)}
.passes .inactive,.no-card{background:#f6f6f8;border-color:var(--color-border)}
.no-card{padding:10px 14px;border-radius:10px;font-size:13px}
</style>
