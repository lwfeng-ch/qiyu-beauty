<script setup lang="ts">
import { ref, computed, defineAsyncComponent } from 'vue'
import UiIcon from './UiIcon.vue'
const CopilotHome=defineAsyncComponent(()=>import('./CopilotHome.vue'))
const props=defineProps<{tab:string;token:string;role:string;name:string;storeName?:string}>()
const emit=defineEmits<{navigate:[tab:string];handoff:[id:string];refresh:[]}>()
const pane=ref<HTMLDialogElement>(), shown=ref(false)
const starter=computed(()=>{
  if(props.role==='customer')return ['我的护理','我的档案','服务历史'].includes(props.tab)?
    '按我上次的护理项目，帮我查明天下午有空的时间。':'我想先了解项目、价格和次卡，帮我选合适的护理。'
  if(props.role==='staff')return props.tab==='服务历史'?'帮我整理一份护理记录，我会补充实际过程。':'下一位顾客几点来？我需要准备什么？'
  const suggestions:Record<string,string>={
    '完工结算':'本店还有哪些完工服务没有结算？请安排原服务员工复核。','交易账本':'比较本店最近七天的收入、退款和到店趋势。',
    '客户经营':'找出符合回访条件的顾客，准备一份温和的回访草稿。','人工接待':'查询今天本店到店和取消情况，只看数据。',
    '获客追踪':'哪个推广渠道带来的实际到店最多？请列出没有来源的预约数量。',
    '营销中心':'查一下明天下午的空档，给空闲时段做一个推广。','获客内容':'按明天的真实空档，帮我写一条清新的推广文案。',
    '候补排班':'看本店明天的预约和候补情况。','预约日历':'明天哪个项目有空档，适合做什么推广？',
    '经营分析':'对比最近七天各门店的收入和到店变化。','团队协作':'看看昨天两店表现，把需要复核的任务派给合适的员工。'
  }
  return suggestions[props.tab]||'分析昨天的营业情况，帮我列出值得先处理的事项。'
})
function open(){shown.value=true;pane.value?.showModal()}
function close(){pane.value?.close();shown.value=false}
</script>
<template>
 <button class="ask-button" type="button" aria-label="在当前页问栖屿" @click="open"><UiIcon name="spark" :size="17"/>问栖屿</button>
 <Teleport to="body">
  <dialog class="assist-aside" ref="pane" aria-label="当前页面助手" @close="shown=false" @click.self="close">
    <section class="aside-inner" v-if="shown">
     <div class="aside-bar"><small>当前页面　{{tab}}</small><button class="secondary" @click="close">返回原页面</button></div>
     <CopilotHome :token="token" :role="role" :name="name" :store-name="storeName" :initial-text="starter"
       @refresh="emit('refresh')" @navigate="id=>{close();emit('navigate',id)}" @handoff="id=>{close();emit('handoff',id)}"/>
    </section>
  </dialog>
 </Teleport>
</template>
<style scoped>
.ask-button{border-radius:10px;background:#412937;color:#fff;gap:6px;font-weight:530;padding:8px 14px;font-size:13px;white-space:nowrap}
.assist-aside{padding:0;margin:0 0 0 auto;height:100dvh;width:min(720px,100%);max-width:100vw;max-height:100dvh;border:0;color:var(--color-text);background:#fcf9f7}
.assist-aside::backdrop{background:#22152555;backdrop-filter:blur(3px)}
.aside-inner{padding:0 clamp(15px,3vw,34px) 26px;min-height:100%}
.aside-bar{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:18px 0;border-bottom:1px solid #e8e1e5;margin-bottom:20px}
.aside-bar small{font-size:13px}
@media(max-width:750px){.ask-button{padding:7px 9px;font-size:12px}.ask-button svg{display:none}}
</style>
