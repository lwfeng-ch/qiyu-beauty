<script setup lang="ts">
import {ref,onUnmounted,watch} from 'vue'
type Kind='reschedule'|'cancel'|'arrive'|'start'|'finish'
const props=defineProps<{appointment:any;token:string;careVersion:number;careDirty:boolean;careBusy:boolean}>()
const emit=defineEmits<{busy:[value:boolean];changed:[appointment:any]}>()
const mode=ref<Kind|null>(null),start=ref(''),staff=ref(''),reason=ref('')
const review=ref<any>(null),busy=ref(false),error=ref('')
const names:Record<Kind,string>={reschedule:'改期',cancel:'取消预约',arrive:'登记到店',start:'开始服务',finish:'完成服务'}
let alive=true,confirmationKey=''
const request=new AbortController()
onUnmounted(()=>{alive=false;request.abort()})
watch([start,staff,reason],()=>{review.value=null;confirmationKey=''})
watch(()=>[props.careVersion,props.careDirty],()=>{if(mode.value==='finish'){review.value=null;confirmationKey=''}})
function begin(kind:Kind){mode.value=kind;start.value=props.appointment.start.slice(0,16);staff.value=props.appointment.staff;reason.value='';review.value=null;error.value='';confirmationKey=''}
async function post(path:string,body:unknown){
 const response=await fetch('/api'+path,{method:'POST',signal:request.signal,headers:{'Content-Type':'application/json',Authorization:'Bearer '+props.token},body:JSON.stringify(body)})
 const result=await response.json();if(!response.ok)throw new Error(result.detail?.message||'操作未完成，请重新读取预约状态')
 return result
}
async function act(fn:()=>Promise<void>){busy.value=true;emit('busy',true);error.value='';try{await fn()}catch(e:any){if(alive&&e.name!=='AbortError')error.value=e.message}finally{if(alive){busy.value=false;emit('busy',false)}}}
function prepare(){return act(async()=>{
 const result=await post('/appointments/'+props.appointment.id+'/changes',{kind:mode.value,version:props.appointment.appointmentVersion,reason:reason.value,...(mode.value==='finish'?{careVersion:props.careVersion||undefined}:{}),...(mode.value==='reschedule'?{start:start.value+':00+08:00',staff:staff.value}:{})})
 if(alive){review.value=result;confirmationKey=crypto.randomUUID()}
})}
function confirm(){return act(async()=>{
 const result=await post('/appointment-changes/'+review.value.id+'/confirm',{requestKey:confirmationKey})
 if(alive){emit('busy',false);emit('changed',result.appointment)}
})}
const when=(value:string)=>value.slice(0,16).replace('T',' ')
</script>
<template>
 <section class="appointment-actions">
  <div v-if="!mode" class="action-buttons"><button v-for="kind in (appointment.actions||[]) as Kind[]" :key="kind" class="secondary" :disabled="careDirty||careBusy" @click="begin(kind)">{{names[kind]}}</button><p v-if="!appointment.actions?.length" class="subtle">当前身份、日期或预约状态下暂无可用变更。</p></div>
  <p v-if="careDirty" class="subtle">请先保存或撤销护理记录编辑，再变更服务状态。</p>
  <template v-if="mode">
   <div class="action-heading"><h3>{{names[mode]}}</h3><button class="text-button" :disabled="busy" @click="mode=null">返回详情</button></div>
   <template v-if="!review">
    <template v-if="mode==='reschedule'"><label>新的到店时间<input v-model="start" :disabled="busy" type="datetime-local"></label><label>新的美容师<select v-model="staff" :disabled="busy"><option v-for="p in appointment.rescheduleStaff" :key="p.id" :value="p.id">{{p.name}}</option></select></label><p class="subtle">项目与顾客保持不变，重新核对价格与权益。原最晚离店时间不沿用，请核对新结束时间。</p></template>
    <p v-else class="subtle">{{mode==='cancel'?'取消后释放本次预约时段，保留预约号与记录。':mode==='arrive'?'登记实际到店状态，不代表完成服务。':mode==='start'?'开始后记录服务器实际时间，进入服务中。':'完成前请保存护理草稿，核对本次公开摘要与提醒。'}}</p>
    <label>备注（选填）<textarea v-model="reason" :disabled="busy" maxlength="500" rows="2" placeholder="记录本次操作原因"></textarea></label>
    <button :disabled="busy||careBusy||careDirty||(mode==='finish'&&!careVersion)" @click="prepare">{{busy?'处理中…':'生成核对单'}}</button>
   </template>
   <section v-else class="action-review" aria-label="预约变更核对">
    <h3>{{review.title}}核对单</h3><p>预约号 {{review.before.id}} · V{{review.before.appointmentVersion}} → V{{review.after.appointmentVersion}}</p>
    <div class="change-comparison"><article><small>原安排</small><b>{{when(review.before.start)}}</b><span>结束 {{when(review.before.end)}}</span><span>{{review.before.staffName}} · {{review.before.status}}</span></article><article><small>确认后</small><b>{{when(review.after.start)}}</b><span>结束 {{when(review.after.end)}}</span><span>{{review.after.staffName}} · {{review.after.status}}</span></article></div>
    <p v-if="mode==='reschedule'">预计另付 ¥{{review.before.extraFen/100}} → ¥{{review.after.extraFen/100}} · {{review.after.usesCard?'使用已有次卡':'按次付费'}}</p>
    <div v-if="review.care" class="care-review"><h4>将发布草稿 V{{review.care.revision}} 的内容</h4><p>服务摘要：{{review.care.summary}}</p><p>护理提醒：{{review.care.aftercare||'无'}}</p><small>内部备注不向顾客发布。</small></div><p v-if="review.reason">备注：{{review.reason}}</p><p class="subtle">{{review.notice}}</p>
    <button :disabled="busy||careBusy||careDirty" @click="confirm">{{busy?'正在确认…':'明确确认'+names[mode]}}</button><button class="secondary" :disabled="busy" @click="review=null">返回修改</button>
   </section>
  </template>
  <p v-if="error" class="error" role="alert">{{error}}</p>
 </section>
</template>
<style scoped>
.appointment-actions{border-top:1px solid #e2e9f3;margin-top:20px;padding-top:15px}.action-buttons{display:flex;flex-wrap:wrap;gap:8px}.action-heading{display:flex;align-items:center;justify-content:space-between;margin:0 0 18px}.action-heading h3{margin:0}.appointment-actions label{margin-top:15px}.appointment-actions textarea{min-height:60px}.action-review h3{color:#215da9}.change-comparison{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:15px 0}.change-comparison article{display:flex;flex-direction:column;gap:6px;padding:13px;background:#f1f6fe;border-radius:9px;font-size:11px}.change-comparison b{font-size:12px}.action-review .subtle{line-height:1.9}.appointment-actions .error{margin-top:12px}@media(max-width:440px){.change-comparison{grid-template-columns:1fr}.action-review button{width:100%;margin-right:0}}
</style>
