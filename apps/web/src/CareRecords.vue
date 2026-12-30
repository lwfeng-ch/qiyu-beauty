<script setup lang="ts">
import {ref,computed,watch,onMounted,onUnmounted} from 'vue'
import CareCorrection from './CareCorrection.vue'
const props=defineProps<{appointment:any;token:string;locked:boolean}>()
const emit=defineEmits<{version:[value:number];dirty:[value:boolean];busy:[value:boolean];refresh:[]}>()
type Entry={id:string;revision:number;state:string;summary:string;aftercare:string;createdAt:string;internalNotes?:string;author?:string;correctionReason?:string;supersedes?:string}
const canCorrect=ref(false),correctionDirty=ref(false),correctionBusy=ref(false)
const records=ref<Entry[]>([]),canEdit=ref(false),loading=ref(false),error=ref(''),notice=ref('')
const summary=ref(''),aftercare=ref(''),internalNotes=ref(''),version=ref(0),baseline=ref('')
const fields=()=>JSON.stringify([summary.value,aftercare.value,internalNotes.value])
const dirty=computed(()=>(canEdit.value&&fields()!==baseline.value)||correctionDirty.value)
watch(dirty,value=>emit('dirty',value))
watch(()=>loading.value||correctionBusy.value,value=>emit('busy',value))
let active=true,lastPayload='',requestKey=''
const controller=new AbortController()
async function api(body?:unknown){
 const response=await fetch('/api/appointments/'+props.appointment.id+'/care-records',{method:body?'POST':'GET',signal:controller.signal,headers:{'Content-Type':'application/json',Authorization:'Bearer '+props.token},body:body?JSON.stringify(body):undefined})
 const result=await response.json();if(!response.ok)throw new Error(result.detail?.message||'护理记录暂时不可用');return result
}
function restore(){const values=JSON.parse(baseline.value||'["","",""]');[summary.value,aftercare.value,internalNotes.value]=values;error.value=''}
async function read(){
 const data=await api();if(!active)return
 records.value=data.records;version.value=data.latestVersion;canEdit.value=data.canEdit;canCorrect.value=data.canCorrect
 const latest=data.records[0];summary.value=latest?.summary||'';aftercare.value=latest?.aftercare||'';internalNotes.value=latest?.internalNotes||''
 baseline.value=fields();emit('version',version.value)
}
async function act(fn:()=>Promise<void>){loading.value=true;error.value='';try{await fn()}catch(e:any){if(active&&e.name!=='AbortError')error.value=e.message}finally{if(active){loading.value=false}}}
function save(){return act(async()=>{
 const payload={appointmentVersion:props.appointment.appointmentVersion,baseVersion:version.value,summary:summary.value,aftercare:aftercare.value,internalNotes:internalNotes.value}
 const serialized=JSON.stringify(payload);if(serialized!==lastPayload){lastPayload=serialized;requestKey=crypto.randomUUID()}
 await api({...payload,requestKey});if(!active)return
 await read();notice.value='护理草稿已保存，完成服务前仍可核对修改。'
})}
onMounted(()=>act(read))
onUnmounted(()=>{active=false;controller.abort()})
</script>
<template>
 <section class="care-records" aria-label="护理记录">
  <div class="care-heading"><h3>护理记录</h3><span v-if="canEdit" class="care-badge">{{dirty?'有未保存修改':'门店草稿'}}</span></div>
  <p v-if="loading" class="subtle">正在处理护理记录…</p><p v-if="error" class="error" role="alert">{{error}}</p>
  <template v-if="canEdit">
   <p class="subtle">完成服务后发布摘要和护理提醒；内部备注仅门店可见。</p>
   <label>服务摘要（顾客可见）<textarea v-model="summary" :disabled="loading||locked" maxlength="2000" rows="3" placeholder="如实记录本次完成的护理项目与沟通情况"></textarea></label>
   <label>护理提醒（顾客可见）<textarea v-model="aftercare" :disabled="loading||locked" maxlength="2000" rows="2" placeholder="填写已与顾客沟通的护理提醒"></textarea></label>
   <label>内部备注（仅门店）<textarea v-model="internalNotes" :disabled="loading||locked" maxlength="2000" rows="2" placeholder="补充门店内部交接信息"></textarea></label>
   <div class="care-buttons"><button :disabled="loading||locked||!summary.trim()||!dirty" @click="save">保存护理草稿</button><button class="secondary" :disabled="loading||locked||!dirty" @click="restore">撤销编辑</button><button class="text-button" :disabled="loading||locked||dirty" @click="emit('refresh')">重新读取预约</button></div>
   <p v-if="notice" class="care-notice" role="status">{{notice}}</p>
  </template>
  <p v-if="!loading&&!records.length" class="subtle">暂无可查看的护理记录。</p>
  <details v-if="canEdit&&records.length" class="care-history"><summary>已保存版本（{{records.length}}）</summary><article v-for="entry in records" :key="entry.id"><b>V{{entry.revision}} · {{entry.state==='published'?'已发布':'草稿'}}</b><p>{{entry.summary}}</p><small>{{entry.createdAt.slice(0,16).replace('T',' ')}}</small></article></details>
  <CareCorrection v-if="canCorrect&&records[0]" :key="records[0].id" :appointment="appointment" :record="records[0]" :token="token" :locked="locked||loading" @dirty="correctionDirty=$event" @busy="correctionBusy=$event" @changed="act(read)"/>
  <template v-if="!canEdit"><article v-for="entry in records" :key="entry.id" class="care-entry"><div><b>{{entry.state==='published'?'已发布护理记录':'门店草稿'}}</b><small>V{{entry.revision}}</small></div><h4>服务摘要</h4><p>{{entry.summary}}</p><template v-if="entry.aftercare"><h4>护理提醒</h4><p>{{entry.aftercare}}</p></template><template v-if="entry.internalNotes"><h4>内部备注（仅门店）</h4><p>{{entry.internalNotes}}</p></template><p v-if="entry.correctionReason" class="subtle">更正原因（仅门店）：{{entry.correctionReason}}</p><small>{{entry.createdAt.slice(0,16).replace('T',' ')}}</small></article></template>
 </section>
</template>
<style scoped>
.care-records{margin-top:20px;border-top:1px solid #e0e8f3;padding-top:20px}.care-heading{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:12px}.care-heading h3{margin:0;font-size:17px}.care-badge{font-size:10px;background:#edf4ff;border-radius:5px;padding:4px 7px;color:#3a68a4}.care-records label{margin-top:15px}.care-records textarea{min-height:68px;line-height:1.7}.care-buttons{display:flex;flex-wrap:wrap;gap:8px}.care-buttons button{font-size:11px;margin:0}.care-notice{font-size:12px;color:#2c735f;margin-top:12px}.care-history{margin-top:15px;color:var(--color-muted);font-size:12px}.care-history article{padding:12px 0;border-bottom:1px solid #e8edf4}.care-history summary{cursor:pointer}.care-entry{margin-top:14px;padding:15px;background:#f6f9fd;border-radius:10px}.care-entry>div{display:flex;justify-content:space-between;gap:8px;color:#466b9d}.care-entry h4{margin:15px 0 3px;font-size:12px;color:var(--color-muted)}.care-entry p{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}.care-entry>small{display:block;margin-top:14px}
</style>
