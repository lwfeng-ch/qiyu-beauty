<script setup lang="ts">
import {ref,onMounted,onUnmounted} from 'vue'
const props=defineProps<{token:string}>()
const data=ref<any>(null),start=ref(''),end=ref(''),category=ref(''),undated=ref(false),busy=ref(false),error=ref('')
let active=true
const controller=new AbortController()
onUnmounted(()=>{active=false;controller.abort()})
async function load(page=1){
 if(busy.value)return
 busy.value=true;error.value=''
 try{const q=new URLSearchParams({page:String(page),pageSize:'25',category:category.value,includeUndated:String(undated.value)});if(start.value)q.set('fromDate',start.value);if(end.value)q.set('toDate',end.value);const r=await fetch('/api/audit-events?'+q,{signal:controller.signal,headers:{Authorization:'Bearer '+props.token}});const d=await r.json();if(!r.ok)throw new Error(d.detail?.message||'审计查询未完成');if(active){data.value=d;start.value=d.fromDate;end.value=d.toDate}}
 catch(e:any){if(active&&e.name!=='AbortError')error.value=e.message}finally{if(active)busy.value=false}
}
onMounted(()=>load())
</script>
<template>
 <section><div class="page-heading"><span class="eyebrow">每一步，都有迹可循</span><h1>操作审计</h1><p>查看本店账号、人员及业务操作记录，默认显示最近 30 天。</p></div><p v-if="error" class="error" role="alert">{{error}}</p>
  <form class="panel audit-filters" @submit.prevent="load()"><label>开始日期<input v-model="start" type="date" :disabled="busy"></label><label>结束日期<input v-model="end" type="date" :disabled="busy"></label><label>操作类别<select v-model="category" :disabled="busy"><option value="">全部操作</option><option value="auth">账号登录与改密</option><option value="personnel">人员管理</option><option value="access">业务授权</option><option value="appointment">预约</option><option value="care">护理记录</option><option value="publishing">营销发布</option></select></label><button :disabled="busy">{{busy?'查询中…':'查询记录'}}</button><label class="audit-check"><input v-model="undated" type="checkbox" :disabled="busy">包含未记录时间的历史操作</label></form>
  <div v-if="data" class="panel audit-list"><div class="audit-heading"><h2>操作记录</h2><span class="subtle">共 {{data.total}} 条</span></div><p v-if="!data.items.length" class="subtle">当前条件下暂无记录。</p><article v-for="item in data.items" :key="item.id" class="audit-row"><time>{{item.time?item.time.slice(0,19).replace('T',' '):'历史时间未记录'}}</time><div><b>{{item.action}}</b><small>{{item.actorName}}</small></div><code>{{item.target||'—'}}</code></article><div class="audit-pager"><button class="secondary" :disabled="busy||data.page===1" @click="load(data.page-1)">上一页</button><span>第 {{data.page}} / {{Math.max(1,Math.ceil(data.total/data.pageSize))}} 页</span><button class="secondary" :disabled="busy||data.page*data.pageSize>=data.total" @click="load(data.page+1)">下一页</button></div></div>
 </section>
</template>
<style scoped>
.audit-filters{display:flex;align-items:end;flex-wrap:wrap;gap:18px;margin-bottom:22px}.audit-filters label{margin:0;flex:1;min-width:170px}.audit-filters .audit-check{flex-basis:100%;display:flex;align-items:center;gap:8px;font-size:13px}.audit-check input{width:16px;margin:0}.audit-heading{display:flex;align-items:center;justify-content:space-between}.audit-row{display:grid;grid-template-columns:185px minmax(140px,1fr) minmax(80px,1fr);gap:18px;align-items:center;border-top:1px solid #edf0f6;padding:18px 0}.audit-row time{color:var(--color-muted);font-size:12px}.audit-row small{display:block;color:var(--color-muted);margin-top:6px}.audit-row code{overflow-wrap:anywhere;color:var(--color-muted);font-size:12px}.audit-pager{display:flex;justify-content:center;align-items:center;gap:16px;margin-top:20px}.audit-pager span{font-size:12px;color:var(--color-muted)}@media(max-width:600px){.audit-row{grid-template-columns:1fr 1fr;gap:10px}.audit-row time{grid-column:1/-1}.audit-filters label{min-width:130px}}
</style>
