<script setup lang="ts">
import UiIcon from './UiIcon.vue'
defineProps<{quote:any;busy:boolean}>()
defineEmits<{review:[]}>()
</script>
<template><section class="quote"><div class="eyebrow">待核对方案 · 尚未预约</div><h2>{{quote.serviceName}}</h2><p>{{quote.customerName}} · {{quote.staffName}}</p><p>{{quote.start.slice(0,16).replace('T',' ')}} — {{quote.end.slice(11,16)}}</p><p>标价 ¥{{quote.priceFen/100}} · {{quote.minutes}} 分钟</p><p>{{quote.plannedCard?'拟用已有次卡 1 次':'按次付费'}} · 预计另付 <b>¥{{quote.extraFen/100}}</b></p><button :disabled="busy" @click="$emit('review')">打开核对单 <UiIcon name="arrow" :size="16"/></button></section></template>
