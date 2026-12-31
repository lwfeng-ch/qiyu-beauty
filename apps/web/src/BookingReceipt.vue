<script setup lang="ts">
import type { Action, Receipt } from './CopilotTypes'
import UiIcon from './UiIcon.vue'

defineProps<{ action: Action; receipt: Receipt }>()
</script>

<template>
  <section class="booking-receipt" aria-label="预约回执">
    <div class="booking-receipt-mark"><UiIcon name="task" :size="18" /></div>
    <div>
      <span class="booking-receipt-label">预约已确认</span>
      <h3>{{ action.title.replace(/^核对预约\s*·?\s*/, '') }}</h3>
      <p>{{ receipt.message }}</p>
      <small>预约不会自动扣款或扣次，后续如需调整可在「我的预约」查看。</small>
    </div>
  </section>
</template>

<style scoped>
.booking-receipt{display:flex;gap:12px;padding:15px 16px;margin:10px 0 4px;border:1px solid #d9eadf;border-radius:13px;background:#f5fbf7;color:#294b38}
.booking-receipt-mark{display:grid;place-items:center;width:30px;height:30px;flex:0 0 30px;border-radius:50%;background:#2d8153;color:#fff}
.booking-receipt-label{font-size:12px;color:#2d8153}.booking-receipt h3{margin:3px 0;font-size:16px;color:#294b38}.booking-receipt p{margin:0;font-size:13px}.booking-receipt small{display:block;margin-top:7px;color:#5e7768;font-size:11px}
</style>
