<script setup lang="ts">
import {computed,onMounted,onUnmounted,ref} from 'vue'
import AppointmentActions from './AppointmentActions.vue'
import CareRecords from './CareRecords.vue'

type Appointment={id:string;customer:string;customerName:string;staff:string;staffName:string;serviceName:string;start:string;end:string;minutes:number;status:string;bed?:string;extraFen?:number;actor?:string;source?:string;version?:number;appointmentVersion:number;actions?:string[];rescheduleStaff?:Resource[];serviceStartedAt?:string|null;serviceCompletedAt?:string|null}
type Resource={id:string;name:string}
type Calendar={fromDate:string;untilDate:string;today:string;timezone:string;days:number;role:string;canBook:boolean;store:{id:string;name:string;opens:string;closes:string};staff:Resource[];beds:Resource[];appointments:Appointment[];summary:{appointments:number;customers:number;serviceMinutes:number};daily:{date:string;appointments:number;serviceMinutes:number}[];nextAppointmentDate:string|null}
const props=defineProps<{token:string;role:string;openAppointment?:{id:string;date:string}|null}>()
const emit=defineEmits<{book:[value:{date:string;staff:string;time:string}];updated:[]}>()
const data=ref<Calendar|null>(null),date=ref(props.openAppointment?.date||''),days=ref(props.role==='customer'?7:1),staff=ref(''),bed=ref(''),dimension=ref('staff')
const view=ref(props.role==='manager'&&!window.matchMedia('(max-width:700px)').matches?'timeline':'agenda')
const includeCancelled=ref(false),changeBusy=ref(false),notice=ref('')
const careVersion=ref(0),careDirty=ref(false),careBusy=ref(false)
const loading=ref(false),error=ref(''),detailError=ref(''),selected=ref<Appointment|null>(null),detailLoading=ref(false)
let mounted=true
let queryId=0,detailId=0,active:AbortController|undefined,detailRequest:AbortController|undefined
const heading=computed(()=>props.role==='manager'?'预约日历':props.role==='staff'?'我的日程':'我的预约')
const roleIntro=computed(()=>props.role==='manager'?'把今天需要处理的预约放在一条时间线上，状态和下一步都能直接核对。':props.role==='staff'?'先看下一位顾客，再按准备清单推进到店、服务和完成。':'先选护理项目，再查真实档期。查询不会占位，确认前会再次核对价格与权益。')
const stripDays=computed(()=>data.value?.daily||[])
const activeAppointments=computed(()=>[...(data.value?.appointments||[])].filter(a=>a.status!=='已取消').sort((a,b)=>a.start.localeCompare(b.start)))
const managerToday=computed(()=>activeAppointments.value.filter(a=>a.start.slice(0,10)===data.value?.today))
const staffNext=computed(()=>activeAppointments.value.find(a=>a.end>new Date().toISOString())||activeAppointments.value[0]||null)
const staffProgress=computed(()=>{const status=staffNext.value?.status;return status==='已完成'?100:status==='服务中'?72:status==='已到店'?45:status==='待到店'?18:0})
const customerNext=computed(()=>activeAppointments.value[0]||null)
const statusHint=(status:string)=>({待到店:'等待顾客到店',已到店:'可以开始服务',服务中:'正在服务',已完成:'服务已完成',未到店:'需要跟进'}[status]||status)
const columns=computed(()=>{
 const resources=dimension.value==='staff'?data.value?.staff:data.value?.beds
 const chosen=dimension.value==='staff'?staff.value:bed.value
 return (resources||[]).filter(r=>!chosen||r.id===chosen)
})
function shiftDate(value:string,count:number){const d=new Date(value+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+count);return d.toISOString().slice(0,10)}
function weekStart(value:string){const d=new Date(value+'T00:00:00Z');return shiftDate(value,-((d.getUTCDay()+6)%7))}
function friendlyDate(value:string){return new Intl.DateTimeFormat('zh-CN',{month:'long',day:'numeric',weekday:'short',timeZone:'UTC'}).format(new Date(value+'T00:00:00Z'))}
function clock(value:string){return value.slice(11,16)}
function money(value:number){return new Intl.NumberFormat('zh-CN',{style:'currency',currency:'CNY'}).format(value/100)}
function closeDetail(){if(changeBusy.value||careBusy.value)return;if(careDirty.value){detailError.value='护理记录尚未保存，请先保存或撤销编辑。';return;}careVersion.value=0;detailId++;detailRequest?.abort();selected.value=null;detailLoading.value=false;detailError.value=''}
async function read(path:string,signal:AbortSignal){
 const r=await fetch('/api'+path,{signal,headers:{Authorization:'Bearer '+props.token}})
 const body=await r.json();if(!r.ok)throw new Error(body.detail?.message||'日程暂时无法读取');return body
}
async function load(){
 const current=++queryId;active?.abort();active=new AbortController();closeDetail();loading.value=true;error.value=''
 const params=new URLSearchParams({days:String(days.value)})
 if(date.value)params.set('fromDate',days.value===7?weekStart(date.value):date.value)
 if(includeCancelled.value)params.set('includeCancelled','true')
 if(staff.value)params.set('staffId',staff.value)
 if(bed.value)params.set('bedId',bed.value)
 try{
  const result:Calendar=await read('/schedule?'+params,active.signal)
  if(current!==queryId)return
  data.value=result;if(!date.value)date.value=result.today
 }catch(e:any){if(current===queryId&&e.name!=='AbortError'){error.value=e.message;data.value=null}}
 finally{if(current===queryId)loading.value=false}
}
function move(direction:number){if(date.value){date.value=shiftDate(date.value,days.value*direction);load()}}
function jump(value:string|undefined|null){if(value){date.value=value;load()}}
function chooseDate(value:string){if(value===date.value)return;date.value=value;load()}
async function inspect(a:Pick<Appointment,'id'>){
 const current=++detailId;detailRequest?.abort();detailRequest=new AbortController();detailLoading.value=true;detailError.value='';selected.value=null
 try{const result=await read('/schedule/appointments/'+encodeURIComponent(a.id),detailRequest.signal);if(current===detailId)selected.value=result}
 catch(e:any){if(current===detailId&&e.name!=='AbortError')detailError.value=e.message}
 finally{if(current===detailId)detailLoading.value=false}
}
function inDay(a:Appointment,day:string){return a.start.slice(0,10)<=day&&a.end>day+'T00:00:00+08:00'&&a.start<shiftDate(day,1)+'T00:00:00+08:00'}
function dayRows(day:string){return (data.value?.appointments||[]).filter(a=>inDay(a,day))}
function colRows(resource:Resource){return (data.value?.appointments||[]).filter(a=>dimension.value==='staff'?a.staff===resource.id:a.bed===resource.id)}
const minute=(value:string)=>Number(value.slice(0,2))*60+Number(value.slice(3,5))
const lower=computed(()=>{
 let start=minute(data.value?.store.opens||'09:00')
 for(const a of data.value?.appointments||[])start=Math.min(start,a.start.slice(0,10)<date.value?0:minute(clock(a.start)))
 return Math.floor(start/60)*60
})
const upper=computed(()=>{
 let end=minute(data.value?.store.closes||'21:00')
 for(const a of data.value?.appointments||[])end=Math.max(end,a.end.slice(0,10)>date.value?1440:minute(clock(a.end)))
 return Math.ceil(end/60)*60
})
const hours=computed(()=>Array.from({length:(upper.value-lower.value)/60+1},(_,i)=>lower.value+i*60))
const height=computed(()=>(upper.value-lower.value)/60*64)
function position(a:Appointment){
 const start=a.start.slice(0,10)<date.value?0:minute(clock(a.start))
 const end=a.end.slice(0,10)>date.value?1440:minute(clock(a.end))
 return {top:(start-lower.value)/60*64+'px',height:Math.max(28,(end-start)/60*64-4)+'px'}
}
async function changed(a:Appointment){changeBusy.value=false;notice.value='预约状态已更新，预约号保持不变。';date.value=a.start.slice(0,10);await load();await inspect(a);emit('updated')}
function book(){if(data.value)emit('book',{date:date.value,staff:staff.value,time:data.value.store.opens})}
function escape(event:KeyboardEvent){if(event.key==='Escape')closeDetail()}
onMounted(async()=>{window.addEventListener('keydown',escape);await load();if(mounted&&props.openAppointment)await inspect(props.openAppointment)})
onUnmounted(()=>{mounted=false;queryId++;active?.abort();changeBusy.value=false;careBusy.value=false;careDirty.value=false;closeDetail();window.removeEventListener('keydown',escape)})
</script>

<template>
 <section class="schedule-page" :aria-busy="loading">
  <div class="schedule-heading"><div><span class="eyebrow">{{role==='manager'?'门店安排':role==='staff'?'服务安排':'护理安排'}}</span><h1>{{heading}}</h1><p>{{roleIntro}}</p></div><button v-if="data?.canBook" :disabled="loading||date<data.today" @click="book">{{role==='customer'?'＋ 让栖屿帮我查档':'＋ 查档预约'}}</button></div>
  <div v-if="role==='customer'" class="customer-schedule-head">
   <div class="date-strip" aria-label="选择查看日期">
    <button v-for="day in stripDays.slice(0,7)" :key="day.date" type="button" :class="{active:date===day.date}" :disabled="loading" @click="date=day.date;days=1;load()">
      <small>{{friendlyDate(day.date).replace(/星期./,'')}}</small><strong>{{day.date.slice(8)}}</strong><em>{{day.appointments}} 项</em>
    </button>
   </div>
   <div class="customer-next" v-if="customerNext">
    <div><small>下一次护理</small><h2>{{customerNext.serviceName}}</h2><p>{{customerNext.start.slice(0,16).replace('T',' ')}}　·　{{customerNext.staffName}}</p></div>
    <button type="button" @click="inspect(customerNext)">查看安排 <UiIcon name="arrow" :size="16"/></button>
   </div>
   <div class="customer-next customer-empty" v-else><div><small>还没有已确认的护理</small><h2>从项目选择开始</h2><p>先看项目、预算和可约时段，确认前不会占位。</p></div><button type="button" @click="book">查档预约 <UiIcon name="arrow" :size="16"/></button></div>
  </div>
  <div v-else class="schedule-toolbar">
   <div class="date-controls"><button class="soft" :disabled="loading||!date" aria-label="上一段日期" @click="move(-1)">‹</button><label>查看日期<input v-model="date" type="date" :disabled="loading" @change="load"></label><button class="soft" :disabled="loading||!date" aria-label="下一段日期" @click="move(1)">›</button></div>
   <div class="schedule-switch"><button :class="{active:days===1}" :disabled="loading" @click="days=1;load()">日</button><button :class="{active:days===7}" :disabled="loading" @click="days=7;load()">周</button></div>
   <button class="soft" :disabled="loading||!data" @click="jump(data?.today)">今天</button><button class="soft" :disabled="loading||!data?.nextAppointmentDate" @click="jump(data?.nextAppointmentDate)">最近预约</button><button class="soft" :disabled="loading" @click="load">刷新日程</button>
  </div>
  <div v-if="role==='manager'" class="schedule-filters"><label>美容师<select aria-label="筛选美容师" v-model="staff" :disabled="loading" @change="load"><option value="">全部美容师</option><option v-for="r in data?.staff" :key="r.id" :value="r.id">{{r.name}}</option></select></label><label>床位<select aria-label="筛选床位" v-model="bed" :disabled="loading" @change="load"><option value="">全部床位</option><option v-for="r in data?.beds" :key="r.id" :value="r.id">{{r.name}}</option></select></label><div v-if="days===1" class="schedule-switch"><button :class="{active:view==='timeline'}" @click="view='timeline'">时间轴</button><button :class="{active:view==='agenda'}" @click="view='agenda'">列表</button></div><label v-if="days===1&&view==='timeline'">分列方式<select aria-label="时间轴分列方式" v-model="dimension"><option value="staff">按美容师</option><option value="bed">按床位</option></select></label></div>
  <label class="cancelled-toggle"><input v-model="includeCancelled" type="checkbox" :disabled="loading" @change="load">显示已取消记录</label><p v-if="notice" class="result-note" role="status">{{notice}}</p>
  <p v-if="error" class="error" role="alert">{{error}}</p><p v-if="loading" role="status">正在读取日程…</p>
  <template v-if="data&&!loading">
   <div class="schedule-summary"><div><b>{{data.summary.appointments}}</b><span>预约</span></div><div><b>{{data.summary.customers}}</b><span>{{role==='customer'?'服务对象':'顾客'}}</span></div><div><b>{{data.summary.serviceMinutes}}</b><span>服务分钟</span></div><small>{{data.store.name}} · 上海时间</small></div>
   <p class="schedule-note">空白时段仍需查档。{{role==='customer'?'在预约详情中改期或取消，服务完成后可在「消费收据」核对费用及卡次。':role==='staff'?'打开已指派预约登记服务进度，完成后可查看交接状态。':'按岗位权限处理到店和服务。店长在「完工结算」核对线下收付和次卡。'}}</p>
   <div v-if="role==='manager'&&days===1&&view==='timeline'&&!includeCancelled" class="schedule-scroll">
    <div v-if="columns.length" class="timeline" :style="{gridTemplateColumns:'62px repeat('+columns.length+',minmax(170px,1fr))'}">
     <div class="timeline-heading">时间</div><div v-for="r in columns" :key="r.id" class="timeline-heading">{{r.name}} <small>{{colRows(r).length}} 项</small></div>
     <div class="time-axis" :style="{height:height+'px'}"><span v-for="h in hours" :key="h" :style="{top:(h-lower)/60*64+'px'}">{{String(Math.floor(h/60)).padStart(2,'0')}}:00</span></div>
     <div v-for="r in columns" :key="r.id" class="timeline-lane" :style="{height:height+'px'}"><div v-for="h in hours" :key="h" class="hour-line" :style="{top:(h-lower)/60*64+'px'}"></div><button v-for="a in colRows(r)" :key="a.id" class="timeline-slot" :style="position(a)" :title="a.customerName+' · '+a.serviceName+' · '+clock(a.start)+'—'+clock(a.end)" @click="inspect(a)"><b>{{clock(a.start)}} {{a.customerName}}</b><span>{{a.serviceName}}</span><small>{{dimension==='staff'?a.bed:a.staffName}} · {{a.status}}</small></button></div>
    </div><p v-else>暂无可显示的资源。</p>
   </div>
   <div v-else class="agenda" :class="{'week-agenda':days===7}"><article v-for="day in data.daily" :key="day.date" class="agenda-day"><h2>{{friendlyDate(day.date)}} <span v-if="day.date===data.today">今天</span></h2><small>{{day.appointments}} 项预约 · {{day.serviceMinutes}} 分钟</small><button v-for="a in dayRows(day.date)" :key="a.id" class="agenda-card" @click="inspect(a)"><time>{{clock(a.start)}}—{{clock(a.end)}} <small v-if="a.start.slice(0,10)!==a.end.slice(0,10)">跨日</small></time><div><b>{{role==='customer'?a.serviceName:a.customerName}}</b><span>{{role==='customer'?a.staffName:a.serviceName}}</span><small>{{a.staffName}}<template v-if="a.bed"> · {{a.bed}}</template> · {{a.status}}</small></div><span aria-hidden="true">›</span></button><p v-if="!dayRows(day.date).length" class="agenda-empty">当天暂无已确认预约</p></article></div>
  </template>
  <div v-if="selected||detailLoading||detailError" class="overlay" @click.self="closeDetail" @keydown.esc="closeDetail"><section class="dialog schedule-detail" role="dialog" aria-modal="true" aria-label="预约详情"><button class="soft detail-close" :disabled="changeBusy||careBusy" @click="closeDetail">关闭</button><p v-if="detailLoading">正在读取详情…</p><p v-if="detailError" class="error">{{detailError}}</p><template v-if="selected"><span class="eyebrow">{{selected.status}}</span><h2>{{selected.serviceName}}</h2><dl><dt>顾客</dt><dd>{{selected.customerName}}</dd><dt>美容师</dt><dd>{{selected.staffName}}</dd><dt>服务时间</dt><dd>{{selected.start.slice(0,10)}}<br>{{clock(selected.start)}} — <template v-if="selected.end.slice(0,10)!==selected.start.slice(0,10)">{{selected.end.slice(0,10)}} </template>{{clock(selected.end)}}</dd><dt>服务时长</dt><dd>{{selected.minutes}} 分钟</dd><template v-if="selected.bed"><dt>床位</dt><dd>{{selected.bed}}</dd></template><template v-if="selected.extraFen!==undefined"><dt>预计另付</dt><dd>{{money(selected.extraFen)}}<small>预约时的报价，不代表收款或核销</small></dd></template><template v-if="selected.actor"><dt>预约办理人</dt><dd>{{selected.actor}} · {{selected.source==='manager'?'店长代约':'顾客自助'}}</dd></template><template v-if="selected.serviceStartedAt"><dt>实际开始</dt><dd>{{selected.serviceStartedAt.slice(0,16).replace('T',' ')}}</dd></template><template v-if="selected.serviceCompletedAt"><dt>实际完成</dt><dd>{{selected.serviceCompletedAt.slice(0,16).replace('T',' ')}}</dd></template><dt>预约号</dt><dd class="appointment-id">{{selected.id}}</dd></dl><p class="schedule-note">预约版本 V{{selected.appointmentVersion}}。变更前请核对条件，不扣款、不扣次。</p><AppointmentActions :key="selected.id+':'+selected.appointmentVersion" :appointment="selected" :token="token" :care-version="careVersion" :care-dirty="careDirty" :care-busy="careBusy" @busy="changeBusy=$event" @changed="changed"/><CareRecords :key="'care:'+selected.id+':'+selected.appointmentVersion" :appointment="selected" :token="token" :locked="changeBusy" @version="careVersion=$event" @dirty="careDirty=$event" @busy="careBusy=$event" @refresh="inspect(selected)"/></template></section></div>
 </section>
</template>

<style scoped>
.schedule-heading{display:flex;justify-content:space-between;align-items:center;gap:16px}.schedule-heading h1{margin:10px 0}.schedule-heading p,.schedule-note{font-size:13px;color:var(--color-muted)}.schedule-toolbar{display:flex;align-items:center;flex-wrap:wrap;gap:10px;margin:25px 0 18px}.date-controls{display:flex;gap:8px;align-items:end}.date-controls label{font-size:12px;margin:0}.date-controls input{padding:9px}.soft{background:#f2e7ec;color:#995d74;padding:10px 14px}.schedule-switch{display:flex;background:#eee7e9;padding:3px;border-radius:10px;align-self:end}.schedule-switch button{background:transparent;color:var(--color-muted);padding:9px 15px}.schedule-switch button.active{background:white;color:#a34d64;box-shadow:0 2px 8px #dacbd3}.schedule-filters{display:flex;gap:14px;align-items:end;flex-wrap:wrap}.schedule-filters label{min-width:145px;font-size:12px;margin:0}.schedule-filters select{padding:9px}.schedule-summary{display:flex;align-items:center;gap:28px;margin:24px 0 14px;padding:18px 22px;background:white;border:1px solid #ece0e5;border-radius:14px}.schedule-summary>div{display:grid;gap:5px}.schedule-summary b{font-size:24px;color:#a34d64;font-weight:500}.schedule-summary span{font-size:12px;color:var(--color-muted)}.schedule-summary>small{margin-left:auto}.schedule-scroll{overflow:auto;background:white;border:1px solid #e9dde2;border-radius:12px;padding-bottom:16px}.timeline{display:grid;min-width:max(650px,100%)}.timeline-heading{padding:16px 12px;border-bottom:1px solid #e9dde2;border-right:1px solid #f1e9ec;font-size:14px}.timeline-heading small{display:block;margin-top:5px}.time-axis{position:relative;font-size:11px;color:var(--color-muted)}.time-axis span{position:absolute;right:8px;transform:translateY(-4px)}.timeline-lane{position:relative;border-left:1px solid #f1e9ec}.hour-line{position:absolute;left:0;right:0;border-top:1px solid #f4edf0;pointer-events:none}.timeline-slot{position:absolute;left:4px;right:4px;text-align:left;overflow:hidden;padding:7px 9px;background:#fff2e5;border-left:3px solid #c28b56;border-radius:6px;color:#725343;font-size:12px}.timeline-slot span,.timeline-slot small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;line-height:1.7}.timeline-slot small{color:var(--color-muted)}.agenda-day{background:white;border:1px solid #ece0e5;border-radius:13px;padding:20px;margin-bottom:14px}.agenda-day h2{font-size:17px;margin:0 0 7px}.agenda-day h2 span{font-size:11px;background:#f6e6ec;color:#a34d64;padding:4px 7px;border-radius:6px;margin-left:8px}.agenda-card{display:flex;align-items:center;gap:20px;width:100%;text-align:left;background:#fff9fb;color:#624b56;border:1px solid #f0e3e8;margin-top:14px;padding:18px}.agenda-card time{font-size:14px;white-space:nowrap;color:var(--color-cta)}.agenda-card div{flex:1;min-width:0}.agenda-card div>span,.agenda-card small{display:block;font-size:12px;margin-top:7px;white-space:normal}.agenda-empty{color:var(--color-muted);font-size:13px;margin:24px 0 8px}.week-agenda{display:grid;grid-template-columns:repeat(auto-fit,minmax(275px,1fr));gap:14px}.week-agenda .agenda-card{display:block}.schedule-detail{position:relative;width:min(620px,94vw);max-height:88vh;overflow:auto}.detail-close{float:right}.schedule-detail dl{display:grid;grid-template-columns:95px 1fr;gap:16px 10px;margin-top:28px;font-size:14px}.schedule-detail dt{color:var(--color-muted)}.schedule-detail dd{margin:0;overflow-wrap:anywhere}.schedule-detail dd small{display:block;margin-top:8px}.appointment-id{font-size:12px}.schedule-page .error{color:#b94b60}@media(max-width:700px){.schedule-heading{align-items:flex-start}.schedule-heading h1{font-size:26px}.schedule-heading>button{font-size:12px;white-space:nowrap}.schedule-summary{gap:18px;padding:15px;flex-wrap:wrap}.schedule-summary>small{margin-left:0;width:100%}.schedule-toolbar{gap:8px}.schedule-toolbar button{font-size:12px}.date-controls input{max-width:165px}.agenda-day{padding:16px}.agenda-card{padding:14px;gap:12px}.agenda-card time{font-size:13px}.schedule-filters label{min-width:125px;flex:1}.schedule-summary b{font-size:22px}.week-agenda{display:block}}
.cancelled-toggle{display:flex;align-items:center;gap:8px;margin:16px 0;color:var(--color-muted);font-size:12px}.cancelled-toggle input{width:15px}.schedule-switch button.active{color:#1767c4}.soft{background:#edf3fc;color:#3976be}.schedule-summary b{color:#286cc3}@media(max-width:480px){.schedule-detail dl{grid-template-columns:1fr;gap:4px}.schedule-detail dt{margin-top:8px}}
</style>
