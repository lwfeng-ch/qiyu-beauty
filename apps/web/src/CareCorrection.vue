<script setup lang="ts">
import {ref,computed,watch,onUnmounted} from 'vue'
const props=defineProps<{appointment:any;record:any;token:string;locked:boolean}>()
const emit=defineEmits<{busy:[value:boolean];dirty:[value:boolean];changed:[]}>()
const editing=ref(false),busy=ref(false),error=ref(''),review=ref<any>(null)
const summary=ref(''),aftercare=ref(''),internalNotes=ref(''),reason=ref('')
const dirty=computed(()=>editing.value&&(summary.value!==props.record.summary||aftercare.value!==props.record.aftercare||internalNotes.value!==(props.record.internalNotes||'')||!!reason.value))
watch(dirty,value=>emit('dirty',value))
watch([summary,aftercare,internalNotes,reason],()=>{review.value=null;key=''})
let active=true,key=''
const controller=new AbortController()
onUnmounted(()=>{active=false;controller.abort()})
function begin(){summary.value=props.record.summary;aftercare.value=props.record.aftercare;internalNotes.value=props.record.internalNotes||'';reason.value='';editing.value=true;error.value='';review.value=null}
async function post(path:string,body:unknown){
 const r=await fetch('/api'+path,{method:'POST',signal:controller.signal,headers:{'Content-Type':'application/json',Authorization:'Bearer '+props.token},body:JSON.stringify(body)})
 const data=await r.json();if(!r.ok)throw new Error(data.detail?.message||'更正未完成，请刷新核对');return data
}
async function act(fn:()=>Promise<void>){busy.value=true;emit('busy',true);error.value='';try{await fn()}catch(e:any){if(active&&e.name!=='AbortError')error.value=e.message}finally{if(active){busy.value=false;emit('busy',false)}}}
function prepare(){return act(async()=>{const data=await post('/appointments/'+props.appointment.id+'/care-corrections',{appointmentVersion:props.appointment.appointmentVersion,baseVersion:props.record.revision,summary:summary.value,aftercare:aftercare.value,internalNotes:internalNotes.value,reason:reason.value});if(active){review.value=data;key=crypto.randomUUID()}})}
function confirm(){return act(async()=>{await post('/care-corrections/'+review.value.id+'/confirm',{requestKey:key});if(active){editing.value=false;emit('dirty',false);emit('changed')}})}
</script>
<template>
 <div class="care-correction">
  <button v-if="!editing" class="secondary" :disabled="locked" @click="begin">更正护理记录</button>
  <template v-else>
   <div class="correction-heading"><h4>追加更正版本</h4><button class="text-button" :disabled="busy" @click="editing=false">取消更正</button></div>
   <p class="subtle">原记录保留。更正摘要和护理提醒会作为新的公开版本，原因和内部备注仅门店可见。</p>
   <template v-if="!review">
    <label>更正后的服务摘要<textarea v-model="summary" :disabled="busy||locked" maxlength="2000"></textarea></label>
    <label>更正后的护理提醒<textarea v-model="aftercare" :disabled="busy||locked" maxlength="2000"></textarea></label>
    <label>更正后的内部备注<textarea v-model="internalNotes" :disabled="busy||locked" maxlength="2000"></textarea></label>
    <label>更正原因（仅门店，必填）<textarea v-model="reason" :disabled="busy||locked" maxlength="500"></textarea></label>
    <button :disabled="busy||locked||!reason.trim()||!summary.trim()" @click="prepare">生成更正核对单</button>
   </template>
   <section v-else class="correction-review" aria-label="护理更正核对">
    <h4>请核对更正内容</h4><p>原摘要：{{review.before.summary}}</p><p>新摘要：{{review.after.summary}}</p><p>新护理提醒：{{review.after.aftercare||'无'}}</p><p>内部备注：{{review.after.internalNotes||'无'}}</p><p>更正原因：{{review.reason}}</p>
    <button :disabled="busy||locked" @click="confirm">明确确认并追加更正</button><button class="secondary" :disabled="busy" @click="review=null">返回修改</button>
   </section>
  </template>
  <p v-if="error" class="error" role="alert">{{error}}</p>
 </div>
</template>
<style scoped>
.care-correction{margin:16px 0;padding:16px;background:#edf4ff;border-radius:10px}.correction-heading{display:flex;align-items:center;justify-content:space-between;gap:10px}.correction-heading h4{margin:0;font-size:14px}.care-correction label{margin-top:14px}.care-correction textarea{min-height:65px}.correction-review p{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;margin:10px 0}.care-correction .error{margin-top:15px}
</style>
