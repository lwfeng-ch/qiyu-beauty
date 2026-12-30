<script setup lang="ts">
import {ref,onMounted,onUnmounted} from 'vue'
import UiIcon from './UiIcon.vue'
const props=defineProps<{token:string}>()
const emit=defineEmits<{open:[value:{id:string;date:string}]}>()
const data=ref<any>(null),from=ref(''),until=ref(''),query=ref(''),page=ref(1),busy=ref(false),error=ref('')
let sequence=0,controller:AbortController|undefined
async function load(reset=false){
 if(reset)page.value=1
 const current=++sequence;controller?.abort();controller=new AbortController();busy.value=true;error.value=''
 const params=new URLSearchParams({page:String(page.value),pageSize:'12',query:query.value})
 if(from.value)params.set('fromDate',from.value);if(until.value)params.set('toDate',until.value)
 try{const r=await fetch('/api/service-history?'+params,{signal:controller.signal,headers:{Authorization:'Bearer '+props.token}});const value=await r.json();if(!r.ok)throw new Error(value.detail?.message||'历史暂时无法读取');if(current===sequence){data.value=value;from.value=value.fromDate;until.value=value.toDate}}
 catch(e:any){if(current===sequence&&e.name!=='AbortError'){error.value=e.message;data.value=null}}finally{if(current===sequence)busy.value=false}
}
onMounted(()=>load());onUnmounted(()=>{sequence++;controller?.abort()})
</script>
<template>
 <section class="history-page"><div class="page-heading"><span class="eyebrow">每一次服务，都有记录</span><h1>服务历史</h1><p>查看当前身份有权访问的服务与已发布护理摘要。</p></div>
  <div class="history-filters panel"><label>开始日期<input v-model="from" type="date" :disabled="busy"></label><label>结束日期<input v-model="until" type="date" :disabled="busy"></label><label>顾客或护理项目<input v-model="query" :disabled="busy" maxlength="80" @keyup.enter="load(true)" placeholder="输入名称检索"></label><button :disabled="busy" @click="load(true)"><UiIcon name="search" :size="16"/>查询</button></div>
  <p v-if="error" class="error" role="alert">{{error}}</p><p v-if="busy" class="subtle">正在读取服务历史…</p>
  <div v-if="data" class="history-results"><p class="subtle">当前范围共 {{data.total}} 条</p><p v-if="!data.items.length" class="panel empty-panel">当前范围没有服务记录。</p>
   <button v-for="item in data.items" :key="item.id" class="history-row panel" @click="emit('open',{id:item.id,date:item.start.slice(0,10)})"><div class="history-time">{{item.start.slice(0,10)}}<small>{{item.start.slice(11,16)}}</small></div><div class="history-content"><b>{{item.customerName}} · {{item.serviceName}}</b><p>{{item.careSummary||'尚无已发布护理摘要'}}</p><small>{{item.staffName}} · {{item.id}}</small></div><span class="status-tag">{{item.status}}</span><UiIcon name="chevron" :size="16"/></button>
   <div class="history-pages"><button class="secondary" :disabled="busy||page<=1" @click="page--;load()">上一页</button><span>第 {{page}} 页</span><button class="secondary" :disabled="busy||page*data.pageSize>=data.total" @click="page++;load()">下一页</button></div>
  </div>
 </section>
</template>
<style scoped>
.history-filters{display:flex;gap:14px;align-items:end;flex-wrap:wrap;margin-bottom:20px}.history-filters label{margin:0;flex:1;min-width:150px}.history-row{width:100%;margin-top:12px;background:#fff;justify-content:flex-start;text-align:left;color:var(--color-text);gap:18px}.history-time{width:95px;flex:none;font-size:12px}.history-time small{display:block;margin-top:5px}.history-content{flex:1;min-width:0}.history-content b{font-size:14px}.history-content p{font-size:12px;font-weight:400;color:var(--color-muted);margin:5px 0;overflow-wrap:anywhere}.history-content small{font-size:10px;font-weight:400}.history-pages{display:flex;justify-content:center;align-items:center;gap:14px;margin-top:22px}.history-pages span{font-size:12px;color:var(--color-muted)}@media(max-width:650px){.history-row{display:grid;grid-template-columns:1fr auto;gap:12px}.history-time{width:auto}.history-content{grid-column:1/-1;grid-row:2}.history-row>svg{display:none}.history-filters label{min-width:125px}}
</style>
