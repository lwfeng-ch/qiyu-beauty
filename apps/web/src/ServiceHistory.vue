<script setup lang="ts">
import {computed,ref,onMounted,onUnmounted} from 'vue'
import UiIcon from './UiIcon.vue'
const props=defineProps<{token:string}>()
const emit=defineEmits<{open:[value:{id:string;date:string}]}>()
type Entry = {
  id:string; start:string; end:string; status:string; serviceName:string; staffName:string
  customerName:string; careSummary?:string; minutes:number
}
type History = { items:Entry[]; total:number; pageSize:number }
const data=ref<History|null>(null),from=ref(''),until=ref(''),query=ref(''),page=ref(1),busy=ref(false),error=ref('')
const groups = computed(() => {
  const days = new Map<string,Entry[]>()
  for (const item of data.value?.items || []) {
    const date = item.start.slice(0,10)
    if (!days.has(date)) days.set(date,[])
    days.get(date)?.push(item)
  }
  return [...days]
})
const weekday = new Intl.DateTimeFormat('zh-CN',{weekday:'short',timeZone:'Asia/Shanghai'})
function reset() {
  from.value = until.value = query.value = ''
  load(true)
}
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
  <section class="history-page">
    <div class="page-heading">
      <span class="eyebrow">护理记录</span>
      <h1>服务历史</h1>
      <p>按日期查找护理摘要，选择一条记录可在日历中查看详情。</p>
    </div>
    <form class="history-filters panel" @submit.prevent="load(true)">
      <label>开始日期<input v-model="from" type="date" :disabled="busy"></label>
      <label>结束日期<input v-model="until" type="date" :disabled="busy"></label>
      <label>顾客或护理项目<input v-model="query" type="search" :disabled="busy" maxlength="80" placeholder="输入名称检索"></label>
      <button :disabled="busy"><UiIcon name="search" :size="16"/>查询</button>
      <button type="button" class="secondary" :disabled="busy" @click="reset">重置</button>
    </form>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="busy" class="subtle" role="status">正在读取服务历史…</p>
    <div v-if="data" class="history-results">
      <div class="history-top"><h2><UiIcon name="clock"/>服务时间线</h2><span>当前范围共 <b>{{ data.total }}</b> 条</span></div>
      <div v-if="!data.items.length" class="panel empty-panel">
        <UiIcon name="calendar" :size="31"/><p>当前范围没有服务记录。</p>
        <button class="text-button" :disabled="busy" @click="reset">查看最近 90 天</button>
      </div>
      <section v-for="[date,items] in groups" :key="date" class="day-group">
        <h3><time :datetime="date">{{ date }} <span>{{ weekday.format(new Date(items[0].start)) }}</span></time></h3>
        <div class="panel day-list">
          <button v-for="item in items" :key="item.id" class="history-row" :data-state="item.status"
            :disabled="busy" @click="emit('open',{id:item.id,date})">
            <span class="history-time">{{ item.start.slice(11,16) }}<small>{{ item.minutes }} 分钟</small></span>
            <span class="history-content">
              <b>{{ item.customerName }} · {{ item.serviceName }}</b>
              <small>美容师　{{ item.staffName || '待分配' }}</small>
              <span v-if="item.careSummary" class="abstract">{{ item.careSummary }}</span>
              <small v-else-if="item.status==='已完成'">尚无已发布护理摘要</small>
            </span>
            <span class="state">{{ item.status }}</span>
            <UiIcon name="chevron" :size="16"/>
          </button>
        </div>
      </section>
      <div v-if="data.total" class="history-pages">
        <button class="secondary" :disabled="busy || page<=1" @click="page--;load()">上一页</button>
        <span>第 {{ page }} / {{ Math.ceil(data.total/data.pageSize) }} 页</span>
        <button class="secondary" :disabled="busy || page*data.pageSize>=data.total" @click="page++;load()">下一页</button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.history-page{color:#352330}
.history-filters{display:grid;grid-template-columns:minmax(145px,1fr) minmax(145px,1fr) minmax(150px,1.5fr) auto auto;gap:14px;align-items:end;margin-bottom:22px}
.history-filters label{margin:0;min-width:0}
.history-filters button{min-height:44px}
.history-top,h2,.history-pages{display:flex;align-items:center;gap:10px}
.history-top{justify-content:space-between;margin:20px 0}
.history-top span,.history-pages span,.day-group h3 span{font-size:13px;color:var(--color-muted);font-weight:400}
.history-top b,h2 svg,.empty-panel svg,.text-button{color:#923b51}
.empty-panel{text-align:center;padding:35px 10px}
.empty-panel p{margin:10px 0}
.day-group{position:relative;padding-left:28px;margin-bottom:20px}
.day-group:before,.day-group:after{content:'';position:absolute;left:6px;top:10px;bottom:-32px;width:1px;background:#ded7df}
.day-group:after{width:9px;height:9px;border-radius:50%;left:2px;top:6px;background:#923b51;box-shadow:0 0 0 4px #f1e4eb}
.day-group:last-of-type:before{bottom:0}
.day-group h3{font-size:15px;font-weight:600;margin-bottom:10px;font-variant-numeric:tabular-nums}
.day-group h3 span{margin-left:6px}
.history-page .day-list{padding:0 17px}
.history-row{display:grid;grid-template-columns:88px minmax(0,1fr) auto 16px;gap:16px;width:100%;background:white;color:inherit;text-align:left;padding:17px 4px;box-shadow:none}
.history-row+.history-row{border-top:1px solid var(--color-border)}
.history-row:hover{background:#faf7f9}
.history-time{font-size:18px;font-weight:600;font-variant-numeric:tabular-nums}
.history-row small{display:block;margin-top:4px;font-size:13px;font-weight:400;color:var(--color-muted)}
.history-content{overflow-wrap:anywhere}
.abstract{display:block;font-size:13px;margin-top:8px;padding-left:10px;border-left:2px solid #91b5a8;line-height:1.7;font-weight:400}
.state{font-size:13px;padding:4px 9px;background:#fbf3e5;color:#825620;border-radius:7px;white-space:nowrap}
.history-row:is([data-state=已完成],[data-state=服务中]) .state{background:#eaf5ef;color:#286854}
.history-row:is([data-state=已取消],[data-state=未到店]) .state{background:#f1f1f4;color:#605b64}
.history-row svg{color:var(--color-muted)}
.history-pages{justify-content:center;gap:15px;margin-top:22px}
@media(max-width:990px){
 .history-filters{grid-template-columns:repeat(2,minmax(0,1fr))}
 .history-filters label:nth-child(3){grid-column:1/-1}
}
@media(max-width:620px){
 .history-filters{gap:12px;padding:15px}
 .history-filters input{font-size:13px;padding-inline:8px}
 .history-page .day-list{padding:0 10px}
 .day-group{padding-left:18px}
 .day-group:after{left:0;width:7px;height:7px;top:8px}
 .day-group:before{left:3px}
 .history-row{grid-template-columns:56px minmax(0,1fr) auto;gap:10px;padding:15px 0;align-items:start}
 .history-row svg{display:none}
 .history-time{font-size:16px}
 .history-row small,.state{font-size:12px}
 .state{padding:4px 6px}
}
</style>
