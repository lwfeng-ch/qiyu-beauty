<script setup lang="ts">
import {ref,onMounted,onUnmounted} from 'vue'
import UiIcon from './UiIcon.vue'
const props=defineProps<{token:string;customerId:string}>()
const profile=ref<any>(null),history=ref<any>(null),busy=ref(false),error=ref('')
let active=true
const controller=new AbortController()
function money(value:number){return new Intl.NumberFormat('zh-CN',{style:'currency',currency:'CNY'}).format((value||0)/100)}
async function api(path:string){const r=await fetch('/api'+path,{signal:controller.signal,headers:{Authorization:'Bearer '+props.token}});const body=await r.json();if(!r.ok)throw new Error(body.detail?.message||'档案暂时无法读取');return body}
async function load(){busy.value=true;error.value='';try{const [p,h]=await Promise.all([api('/customers/'+encodeURIComponent(props.customerId)+'/profile'),api('/customers/'+encodeURIComponent(props.customerId)+'/history')]);if(active){profile.value=p;history.value=h}}catch(e:any){if(active&&e.name!=='AbortError')error.value=e.message}finally{if(active)busy.value=false}}
onMounted(load);onUnmounted(()=>{active=false;controller.abort()})
</script>
<template>
 <section class="self-profile"><div class="page-heading"><span class="eyebrow">你的专属护理档案</span><h1>我的档案</h1><p>仅展示本人资料、已确认的预约与已发布护理摘要。</p></div>
  <p v-if="error" role="alert" class="error">{{error}}</p><p v-if="busy" class="subtle">正在读取档案…</p>
  <template v-if="profile&&history">
   <div class="profile-grid"><div class="panel"><span class="eyebrow">权益与余额</span><h2>{{profile.name}}</h2><p class="balance">{{money(profile.balanceFen||0)}}</p><p v-for="c in profile.cards||[]" :key="c.name||c.id" class="subtle">次卡余 {{c.remaining}} 次 · 有效至 {{c.validThrough}}</p><p v-if="!(profile.cards||[]).length" class="subtle">暂无次卡</p></div>
    <div class="panel"><span class="eyebrow">消费汇总</span><p>订单 {{profile.money?.ordersCount||0}} 笔 · 实收 {{money(profile.money?.paidFen||0)}} · 实退 {{money(profile.money?.refundedFen||0)}}</p><p class="subtle">净额 {{money(profile.money?.netFen||0)}}</p><p class="subtle">最近到店 {{profile.lastVisitDate||'暂无记录'}}</p><p class="subtle">联系许可：{{profile.contactPrefs?.denied?'已拒联':profile.contactPrefs?.allowMarketing?'允许营销联络':'仅必要联络'}}</p></div></div>
   <div class="panel"><div class="profile-title"><h2>预约记录</h2><button class="text-button" :disabled="busy" @click="load"><UiIcon name="search" :size="15"/>刷新</button></div><p v-if="!history.appointments?.length" class="subtle">暂无预约记录。</p><div v-for="a in history.appointments||[]" :key="a.id" class="profile-row" role="listitem"><div><b>{{a.serviceName}}</b><small>{{a.start.slice(0,16).replace('T',' ')}} · {{a.staffName||'待分配'}}</small></div><span class="status-tag">{{a.status}}</span></div></div>
   <div class="panel"><h2>已发布护理摘要</h2><p v-if="!history.careRecords?.length" class="subtle">暂无已发布护理摘要。</p><article v-for="(c,i) in history.careRecords||[]" :key="(c.appointment||'')+'-'+(c.revision||i)" class="care-note"><p>{{c.summary||'—'}}</p><p v-if="c.aftercare" class="subtle">护理建议：{{c.aftercare}}</p></article></div>
  </template>
 </section>
</template>
<style scoped>
.profile-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-bottom:18px}.balance{font-size:26px;font-weight:600;color:var(--color-cta);margin:8px 0}.profile-title{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px}.profile-row{width:100%;display:flex;justify-content:space-between;align-items:center;gap:14px;padding:12px 0;border-top:1px solid var(--color-border);background:transparent;text-align:left;color:var(--color-text)}.profile-row:hover{background:#F7F2EF}.profile-row b{font-size:14px;display:block}.profile-row small{font-size:11px;color:var(--color-muted);display:block;margin-top:4px}.care-note{padding:12px 0;border-top:1px solid #edf0f6;font-size:13px}.care-note p{margin:0;overflow-wrap:anywhere}.care-note .subtle{margin-top:5px;font-size:12px}@media(max-width:650px){.profile-grid{grid-template-columns:1fr}}
</style>
