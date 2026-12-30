<script setup lang="ts">
import {computed} from 'vue'
import UiIcon from './UiIcon.vue'
const props=defineProps<{data:any;name:string;role:string;mode:string;canPublish?:boolean;canReception?:boolean}>()
const emit=defineEmits<{navigate:[tab:string];service:[id:string]}>()
const dateText=computed(()=>props.data?new Intl.DateTimeFormat('zh-CN',{year:'numeric',month:'long',day:'numeric',weekday:'long',timeZone:'UTC'}).format(new Date(props.data.today+'T00:00:00Z')):'')
const features=computed(()=>props.role==='manager'?[
 {title:'一句话经营',text:'查权益、找时段，逐步核对安排',icon:'spark',tab:'工作台',color:'rose'},
 {title:'预约日历',text:'按美容师与床位查看服务安排',icon:'calendar',tab:'预约日历',color:'lilac'},
 ...(props.canReception?[{title:'人工接待',text:'保留原会话，接住需要人的咨询',icon:'chat',tab:'人工接待',color:'mint'}]:[]),
 ...(props.canPublish?[{title:'营销工作台',text:'准备素材，分别跟踪发布交接',icon:'bag',tab:'营销中心',color:'peach'}]:[]),
]:[
 {title:'金牌顾问',text:'告诉我时间、预算和护理偏好',icon:'chat',tab:'工作台',color:'rose'},
 {title:'我的预约',text:'查看每一次已确认的护理安排',icon:'calendar',tab:'预约日历',color:'lilac'},
 {title:'查档预约',text:'选择适合自己的项目和时间',icon:'heart',tab:'手动预约',color:'mint'},
])
const activityMax=computed(()=>Math.max(1,...(props.data?.activity||[]).map((x:any)=>x.appointments)))
const clock=(value:string)=>value.slice(11,16)
const price=(value:number)=>(value/100).toFixed(value%100?2:0)
</script>
<template>
 <div class="workbench">
  <section class="welcome-row"><div><h1>{{data?.greeting||'你好'}}，{{name}} <span class="welcome-sun">☀</span></h1><p>{{dateText}}<span v-if="data?.store.sampleData" class="sample-tag">虚构体验门店</span></p></div><button v-if="data?.canBook" @click="emit('navigate','手动预约')"><UiIcon name="plus" :size="17"/>{{role==='manager'?'新建预约':'预约护理'}}</button></section>
  <section class="command-panel"><div class="panel-title"><span class="icon-tile rose"><UiIcon name="chat"/></span><h2>{{role==='manager'?'一句话经营':'金牌顾问'}}</h2><span class="subtle">{{role==='customer'?'咨询与预约':mode==='stub'?'测试适配器 · 可查档预约':'咨询与预约'}}</span><button class="text-button command-history" @click="emit('navigate','任务记录')"><UiIcon name="clock" :size="16"/>任务记录</button></div><slot name="composer"/><slot name="conversation"/></section>
  <section class="feature-panel panel"><div class="panel-title"><UiIcon name="spark"/><h2>{{role==='manager'?'常用业务':'你的护理助手'}}</h2><span class="subtle">从这里开始，进度都有记录</span></div><div class="feature-grid"><button v-for="f in features" :key="f.title" class="feature-card" :class="f.color" @click="emit('navigate',f.tab)"><span class="feature-title">{{f.title}}</span><small>{{f.text}}</small><strong>进入 <UiIcon name="arrow" :size="15"/></strong><UiIcon class="feature-art" :name="f.icon" :size="67"/></button></div><div class="quick-links"><button @click="emit('navigate','手动预约')"><span class="icon-tile lilac"><UiIcon name="calendar"/></span><span><b>查档与预约</b><small>先查条件，再明确确认</small></span><UiIcon name="chevron" :size="15"/></button><button @click="emit('navigate','任务记录')"><span class="icon-tile peach"><UiIcon name="task"/></span><span><b>我的任务记录</b><small>继续未完成的沟通</small></span><UiIcon name="chevron" :size="15"/></button><button v-if="canReception" @click="emit('navigate','人工接待')"><span class="icon-tile mint"><UiIcon name="users"/></span><span><b>人工会话 <em v-if="data?.humanCount">{{data.humanCount}}</em></b><small>在原会话中回复顾客</small></span><UiIcon name="chevron" :size="15"/></button></div></section>
  <section class="metric-grid"><component :is="m.target?'button':'article'" v-for="(m,i) in data?.metrics||[]" :key="m.label" class="metric-card panel" @click="m.target&&emit('navigate',m.target)"><span class="metric-heading"><span class="icon-tile" :class="['rose','lilac','mint','peach'][Number(i)]"><UiIcon :name="m.icon" :size="18"/></span>{{m.label}}</span><strong>{{m.value}}<small>{{m.unit}}</small></strong><span class="subtle">当前门店数据 · {{data.today}}</span></component></section>
  <div class="workbench-lower"><section class="panel appointments-panel"><div class="panel-title"><h2>{{role==='manager'?'今日预约':'今天的护理'}} <em>{{data?.todayTotal||0}}</em></h2><button class="text-button" @click="emit('navigate','预约日历')">{{role==='manager'?'预约日历':'我的预约'}} <UiIcon name="chevron" :size="15"/></button></div><div v-if="data?.appointments.length" class="day-table"><div class="day-table-head"><span>时间</span><span>{{role==='customer'?'护理项目':'顾客 / 项目'}}</span><span>美容师</span><span>状态</span></div><button v-for="a in data.appointments" :key="a.id" class="day-table-row" @click="emit('navigate','预约日历')"><time><b>{{clock(a.start)}}</b><small>{{clock(a.end)}}</small></time><span><b>{{role==='customer'?a.serviceName:a.customerName}}</b><small>{{role==='customer'?'本次已确认':a.serviceName}}</small></span><span>{{a.staffName}}</span><span class="status-tag">{{a.status}}</span></button></div><div v-else class="empty-panel"><UiIcon name="calendar" :size="35"/><h3>今天还没有护理安排</h3><p>新的预约确认后，会显示在这里。</p><button v-if="data?.nextAppointmentDate" class="soft-button" @click="emit('navigate','预约日历')">查看后续预约</button></div><footer v-if="data?.todayTotal" class="panel-footer">共 {{data.todayTotal}} 项已确认安排 · 此处最多显示 6 项</footer></section>
   <div class="workbench-side"><section class="panel activity-panel"><div class="panel-title"><h2>近七日预约</h2><UiIcon name="calendar" :size="18"/></div><p class="subtle">来自已保存记录，不代表到店或成交</p><div class="activity-bars"><div v-for="d in data?.activity||[]" :key="d.date" :title="d.date+'：'+d.appointments+'项'"><b>{{d.appointments}}</b><i :style="{height:Math.max(3,d.appointments/activityMax*70)+'px'}"></i><small>{{d.date.slice(5)}}</small></div></div></section><section class="panel task-panel"><div class="panel-title"><h2>我的任务</h2><UiIcon name="task" :size="18"/></div><button v-for="t in data?.tasks||[]" :key="t.id" @click="emit('navigate','任务记录')"><span>{{t.status}}<small>任务版本 V{{t.version}}</small></span><UiIcon name="chevron" :size="15"/></button><p v-if="!data?.tasks.length" class="subtle">暂时没有待继续的咨询任务。</p></section></div>
  </div>
  <section v-if="role==='customer'&&data?.options.services.length" class="panel service-panel"><div class="panel-title"><h2>门店护理项目</h2><span class="subtle">在售价来自门店资料</span></div><div class="service-grid"><button v-for="s in data.options.services" :key="s.id" @click="emit('service',s.id)"><span class="service-art"><UiIcon name="heart" :size="29"/></span><div><b>{{s.name}}</b><small>{{s.minutes}} 分钟 · ¥{{price(s.priceFen)}}</small></div><UiIcon name="chevron" :size="15"/></button></div></section>
 </div>
</template>

