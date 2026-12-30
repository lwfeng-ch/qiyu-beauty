<script setup lang="ts">
import {ref,onMounted,computed,watch,nextTick,defineAsyncComponent} from 'vue'
import Schedule from './Schedule.vue'
import Workbench from './Workbench.vue'
import UiIcon from './UiIcon.vue'
import QuoteCard from './QuoteCard.vue'
import BrandLogo from './BrandLogo.vue'
import logoUrl from './assets/qiyu-logo.svg'
import {errorMessage} from './api'
const AccountSecurity = defineAsyncComponent(() => import('./AccountSecurity.vue'))
const Publishing = defineAsyncComponent(() => import('./Publishing.vue'))
const ServiceHistory = defineAsyncComponent(() => import('./ServiceHistory.vue'))
const StoreAccess = defineAsyncComponent(() => import('./StoreAccess.vue'))
const Personnel = defineAsyncComponent(() => import('./Personnel.vue'))
const Audit = defineAsyncComponent(() => import('./Audit.vue'))
const RoleMaster = defineAsyncComponent(() => import('./RoleMaster.vue'))
const LedgerPage = defineAsyncComponent(() => import('./LedgerPage.vue'))
const WaitlistPage = defineAsyncComponent(() => import('./WaitlistPage.vue'))
const CustomerRetention = defineAsyncComponent(() => import('./CustomerRetention.vue'))
const MarketingPage = defineAsyncComponent(() => import('./MarketingPage.vue'))
const AgentWorkflow = defineAsyncComponent(() => import('./AgentWorkflow.vue'))
const AnalyticsPage = defineAsyncComponent(() => import('./AnalyticsPage.vue'))
const CustomerProfile = defineAsyncComponent(() => import('./CustomerProfile.vue'))
const token=ref(sessionStorage.getItem('qiyu.token')||'')
const me=ref<any>(null), account=ref('DEMO_M1'), username=ref(''), password=ref(''), error=ref(''), busy=ref(false)
const loginMode=ref('password'),forcePassword=ref(false),accountNotice=ref('')
const quickRoles=[
 {id:'DEMO_M1',label:'经营店长',name:'林店长',scope:'经营端 · 全权限',desc:'全局经营、人员权限、交易账本与模型对话',icon:'spark',code:'store_manager'},
 {id:'DEMO_F1',label:'前台接待',name:'周前台',scope:'前台端 · 15 项权限',desc:'接待查档与预约，可查看经营只读数据',icon:'calendar',code:'front_desk'},
 {id:'DEMO_M2',label:'只读访客',name:'只读同事',scope:'只读端 · 13 项权限',desc:'仅浏览业务数据，写操作由后端拒绝',icon:'search',code:'readonly'},
 {id:'DEMO_E1',label:'美容师',name:'苏棠',scope:'美容师端 · 我的日程',desc:'查看本人服务日程与服务记录',icon:'clock',code:'beautician'},
 {id:'DEMO_C1',label:'顾客本人',name:'林知夏',scope:'顾客端 · 个人空间',desc:'金牌顾问对话、我的档案与卡券权益',icon:'heart',code:'customer'},
]
const switchingRole=ref(''),roleMenuOpen=ref(false)
function roleLabel(code:string){return ({store_manager:'经营端',front_desk:'前台端',readonly:'只读体验',beautician:'美容师端',customer:'顾客端'} as Record<string,string>)[code]||code}
watch(loginMode,()=>{password.value='';error.value=''})
const tasks=ref<any[]>([]), bookings=ref<any[]>([]), handoffs=ref<any[]>([]), messages=ref<any[]>([])
const task=ref<any>(null), text=ref(''), tab=ref('工作台'), modal=ref<any>(null), selected=ref<any>(null)
const customer=ref('C1'), staff=ref('E1'), service=ref('1'), start=ref(''), quoteResult=ref<any>(null)
const replyText=ref(''), replyTask=ref(''), mode=ref('stub')
const workspace=ref<any>(null),navOpen=ref(false),composerText=ref<HTMLTextAreaElement|null>(null)
const historySelection=ref<{id:string;date:string}|null>(null)
function openHistory(value:{id:string;date:string}){historySelection.value=value;tab.value='预约日历';navOpen.value=false}
let authEpoch=0,operation=0
const perm=(code:string)=>!!(me.value?.permissions||[]).includes(code)
const perms=(...codes:string[])=>codes.some(c=>perm(c))
const allPerms=(...codes:string[])=>codes.every(c=>perm(c))
const showOperations=computed(()=>perms('masterdata.view','ledger.view','waitlist.view','customer.read','retention.view','content.view','agent.view','workflow.view','analytics.view'))
const showDaily=computed(()=>me.value?.role!=='staff')
// 入口需同时满足组件首屏并发请求的全部权限域，避免自定义角色只具其一导致整页 403
const tabPermissions:Record<string,string[]>={
 '人工接待':['reception.view'],'角色与主数据':['masterdata.view'],'交易账本':['ledger.view'],
 '候补排班':['waitlist.view'],'客户经营':['customer.read','retention.view'],'获客内容':['content.view'],
 '智能体与工作流':['agent.view','workflow.view'],'经营分析':['analytics.view']}
function canVisit(value:string){
 const role=me.value?.role
 if(value==='我的档案')return role==='customer'
 if(value==='人员权限')return role==='manager'&&!!me.value?.canManageAccess
 if(value==='人员管理'||value==='操作审计')return !!me.value?.canManageAccess
 if(value==='营销中心')return !!me.value?.canPublish
 if(['手动预约','任务记录'].includes(value))return showDaily.value
 if(tabPermissions[value])return allPerms(...tabPermissions[value])
 return ['工作台','预约日历','服务历史','账号安全'].includes(value)
}
const availableStaff=computed(()=>(workspace.value?.options.staff||[]).filter((p:any)=>p.serviceIds.includes(service.value)))
const mobileNav=computed(()=>me.value?.role==='staff'?[{tab:'工作台',label:'今日安排',icon:'home'},{tab:'服务历史',label:'服务历史',icon:'clock'}]:[{tab:'工作台',label:me.value?.role==='manager'?'工作台':'顾问',icon:'home'},{tab:'预约日历',label:'预约',icon:'calendar'},{tab:'手动预约',label:'查档',icon:'plus'},...(me.value?.role==='customer'?[{tab:'我的档案',label:'我的档案',icon:'users'}]:[{tab:'任务记录',label:'任务',icon:'task'}])])
watch(service,()=>{if(!availableStaff.value.some((p:any)=>p.id===staff.value))staff.value=availableStaff.value[0]?.id||''})
watch([customer,staff,service,start],()=>{selected.value=null;modal.value=null;quoteResult.value=null;confirmationKey=''},{flush:'sync'})
function navigate(value:string){if(me.value&&!canVisit(value)){error.value='当前身份无权打开「'+value+'」';return}historySelection.value=null;tab.value=value;navOpen.value=false;error.value='';if(value==='工作台'&&me.value?.role!=='staff')nextTick(()=>composerText.value?.focus())}
function chooseService(id:string){service.value=id;selected.value=null;quoteResult.value=null;navigate('手动预约')}
async function api(path:string,body?:any,session=token.value){
 const r=await fetch('/api'+path,{method:body===undefined?'GET':'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+session},body:body===undefined?undefined:JSON.stringify(body)})
 const d=await r.json().catch(()=>({}));if(path!=='/dev/login'&&session!==token.value){const e=new Error('身份已变更');e.name='SessionChanged';throw e}if(!r.ok)throw new Error(errorMessage(d));return d
}
async function safe(fn:()=>Promise<void>){const current=++operation;busy.value=true;error.value='';try{await fn()}catch(e:any){if(current===operation&&e.name!=='SessionChanged')error.value=e.message}finally{if(current===operation)busy.value=false}}
async function refresh(){
 const epoch=authEpoch,session=token.value
 const profile=await api('/me',undefined,session)
 if(epoch!==authEpoch||session!==token.value)return
 if(profile.mustChangePassword){me.value=profile;forcePassword.value=true;return}
 forcePassword.value=false
 // 先落地身份，再按权限并行加载；可选端点单独降级，避免单点 403 使用户卡在登录页
 me.value=profile
 const optional=(path:string)=>api(path,undefined,session).catch(()=>[])
 const [ws,appointments,taskRows,humanRows]=await Promise.all([
  api('/workspace',undefined,session).catch(()=>null),
  api('/appointments',undefined,session).catch(()=>[]),
  profile.role==='staff'?Promise.resolve([]):optional('/tasks'),
  perms('reception.view')?optional('/handoffs'):Promise.resolve([])])
 if(epoch!==authEpoch||session!==token.value)return
 if(!ws){error.value='工作台数据暂时无法读取，请刷新重试';return}
 workspace.value=ws;bookings.value=appointments;tasks.value=taskRows;handoffs.value=humanRows
 if(profile.role==='customer')customer.value=profile.id
 else if(!ws.options.customers.some((p:any)=>p.id===customer.value))customer.value=ws.options.customers[0]?.id||''
 if(!ws.options.services.some((p:any)=>p.id===service.value))service.value=ws.options.services[0]?.id||''
 if(!availableStaff.value.some((p:any)=>p.id===staff.value))staff.value=availableStaff.value[0]?.id||''
 if(!canVisit(tab.value))tab.value='工作台'
 if(!start.value){
  const tomorrow=new Date(ws.today+'T00:00:00Z');tomorrow.setUTCDate(tomorrow.getUTCDate()+1)
  const date=ws.nextAppointmentDate&&ws.nextAppointmentDate>ws.today?ws.nextAppointmentDate:tomorrow.toISOString().slice(0,10)
  start.value=date+'T'+ws.store.opens
 }
}
async function login(){const epoch=++authEpoch;await safe(async()=>{const d=await api(loginMode.value==='password'?'/auth/login':'/dev/login',loginMode.value==='password'?{username:username.value,password:password.value}:{account:account.value,password:password.value});if(epoch!==authEpoch)return;token.value=d.token;password.value='';sessionStorage.setItem('qiyu.token',d.token);await refresh()})}
async function switchRole(roleId:string){
 if(switchingRole.value)return
 const epoch=++authEpoch,old=token.value
 switchingRole.value=roleId;roleMenuOpen.value=false;error.value=''
 try{
  const d=await api('/dev/login',{account:roleId,password:'qiyu-demo'})
  if(epoch!==authEpoch)return
  if(old)fetch('/api/auth/logout',{method:'POST',headers:{Authorization:'Bearer '+old}}).catch(()=>{})
  token.value=d.token;password.value='';sessionStorage.setItem('qiyu.token',d.token)
  forcePassword.value=false;historySelection.value=null;workspace.value=null;navOpen.value=false
  start.value='';tab.value='工作台';task.value=null;messages.value=[];modal.value=null;selected.value=null
  quoteResult.value=null;bookings.value=[];tasks.value=[];handoffs.value=[];replyTask.value='';replyText.value=''
  confirmationKey='';text.value='';accountNotice.value='';operation++
  await refresh()
 }catch(e:any){
  if(epoch===authEpoch&&e?.name!=='SessionChanged')error.value=e?.message||'角色切换失败，请稍后重试'
 }finally{
  if(epoch===authEpoch)switchingRole.value=''
 }
}
function passwordChanged(value:string){authEpoch++;token.value=value;sessionStorage.setItem('qiyu.token',value);accountNotice.value='密码已更新，其他会话已退出。';safe(refresh)}
async function logout(){if(busy.value)return;busy.value=true;const old=token.value;let disconnected=false;try{if(old){const r=await fetch('/api/auth/logout',{method:'POST',headers:{Authorization:'Bearer '+old},signal:AbortSignal.timeout(8000)});disconnected=!r.ok&&r.status!==401}}catch{disconnected=true}historySelection.value=null;authEpoch++;operation++;workspace.value=null;navOpen.value=false;roleMenuOpen.value=false;switchingRole.value='';busy.value=false;start.value='';tab.value='工作台';sessionStorage.removeItem('qiyu.token');token.value='';me.value=null;forcePassword.value=false;accountNotice.value='';error.value=disconnected?'网络未连通，已退出本机页面；服务端会话未确认注销。':'';password.value='';task.value=null;messages.value=[];modal.value=null;selected.value=null;quoteResult.value=null;bookings.value=[];tasks.value=[];handoffs.value=[];replyTask.value='';replyText.value='';confirmationKey='';text.value=''}
async function send(){if(!text.value.trim())return;await safe(async()=>{if(!task.value)task.value=await api('/conversations',{});task.value=await api('/conversations/'+task.value.id+'/messages',{text:text.value,clientId:crypto.randomUUID(),version:task.value.version});messages.value=await api('/conversations/'+task.value.id+'/messages');text.value='';selected.value=task.value.result?.quote;await refresh()})}
async function load(t:any){await safe(async()=>{task.value=await api('/tasks/'+t.id);selected.value=task.value.result?.quote;messages.value=await api('/conversations/'+t.id+'/messages');tab.value='工作台'})}
async function review(){await safe(async()=>{modal.value=await api('/reviews',{quoteId:selected.value.id,version:selected.value.version})})}
let confirmationKey=''
async function commit(){await safe(async()=>{confirmationKey ||= crypto.randomUUID();const a=await api('/appointments',{quoteId:modal.value.quote.id,version:modal.value.quote.version,reviewId:modal.value.reviewId,key:confirmationKey});modal.value=null;confirmationKey='';quoteResult.value={message:'预约已成功，编号 '+a.id};selected.value=null;if(task.value)task.value=await api('/tasks/'+task.value.id);await refresh();tab.value='预约日历'})}
async function manual(){await safe(async()=>{selected.value=await api('/quotes',{customer:me.value.role==='customer'?me.value.id:customer.value,staff:staff.value,service:service.value,start:start.value+':00+08:00',allowExistingCard:true});quoteResult.value={message:'查档完成，请核对方案。'}})}
function scheduleBooking(value:{date:string;staff:string;time:string}){start.value=value.date+'T'+value.time;if(value.staff)staff.value=value.staff;selected.value=null;quoteResult.value=null;tab.value='手动预约'}
async function cancel(){await safe(async()=>{task.value=await api('/tasks/'+task.value.id+'/cancel',{version:task.value.version});selected.value=null;await refresh()})}
async function reply(){await safe(async()=>{await api('/handoffs/'+replyTask.value+'/reply',{text:replyText.value,clientId:crypto.randomUUID(),version:0});replyText.value='';await refresh()})}
onMounted(()=>safe(async()=>{mode.value=(await api('/health')).mode;if(token.value)await refresh()}))
</script>

<template>
 <main v-if="!me" class="login-page"><section class="login-story"><BrandLogo/><div class="login-copy"><span class="eyebrow">让每一次相遇，都有回应</span><h1>经营有序，<br>服务有温度。</h1><p>从一次认真倾听，到每一份安心安排。<br>把琐碎交给工作台，把时间留给顾客。</p><div class="login-points"><span><UiIcon name="chat"/>咨询有回应</span><span><UiIcon name="calendar"/>预约有依据</span><span><UiIcon name="heart"/>服务有温度</span></div></div><img class="login-watermark" :src="logoUrl" alt="" aria-hidden="true"><small>QIYU · BEAUTY WORKSPACE</small></section><section class="login-form-panel"><div class="login-form"><span class="login-kicker">栖屿美业智能经营系统</span><h2>开启今天的美好服务</h2><p>点击角色卡片免密直达，也可使用账号密码登录</p><div class="quick-role-box"><div class="quick-role-head"><span>免密一键体验</span><small>本机演示专用 · 虚构数据</small></div><div class="quick-role-grid"><button v-for="r in quickRoles" :key="r.id" type="button" class="quick-role-card" :title="r.desc" :disabled="!!switchingRole" @click="switchRole(r.id)"><span class="quick-role-icon"><UiIcon :name="r.icon" :size="17"/></span><span class="quick-role-text"><b>{{switchingRole===r.id?'正在进入…':r.label+' · '+r.name}}</b><small>{{r.scope}}</small></span></button></div></div><div class="login-divider"><span>账号密码登录</span></div><label>登录方式<select v-model="loginMode" :disabled="busy"><option value="password">账号密码</option><option value="development">开发体验身份</option></select></label><label v-if="loginMode==='password'">登录账号<input v-model="username" autocomplete="username" maxlength="64" placeholder="请输入你的账号" :disabled="busy"></label><label v-else>独立测试账号<select v-model="account" :disabled="busy"><optgroup label="今日虚构体验店"><option value="DEMO_M1">林店长 · 体验店经营端</option><option value="DEMO_F1">周前台 · 体验店前台</option><option value="DEMO_E1">苏棠 · 体验店美容师</option><option value="DEMO_C1">林知夏 · 体验店顾客</option><option value="DEMO_M2">只读同事 · 体验店</option></optgroup><optgroup label="原有验收门店"><option value="M1">林店长 · 经营端</option><option value="C1">林知夏 · 顾客端</option><option value="E1">苏棠 · 美容师端</option><option value="M2">只读同事 · 经营端</option><option value="C2">陈曼婷 · 顾客端</option></optgroup></select></label><label>{{loginMode==='password'?'登录密码':'测试密码'}}<input v-model="password" type="password" autocomplete="current-password" maxlength="128" :disabled="busy" @keyup.enter="!busy&&login()"></label><button class="login-submit" :disabled="busy" @click="login">{{busy?'正在进入…':'登录工作台'}} <UiIcon name="arrow" :size="18"/></button><p v-if="error" class="error" role="alert">{{error}}</p><div class="login-notice"><UiIcon name="spark" :size="16"/><span>当前为本机开发体验，使用虚构门店数据。每个标签页独立登录，便于多身份核对。</span></div></div></section></main>
 <main v-else-if="forcePassword" class="password-gate"><BrandLogo/><AccountSecurity :token="token" :forced="true" :session-kind="me.sessionKind" @changed="passwordChanged" @logout="logout"/></main>
 <div v-else class="layout" :class="{'nav-is-open':navOpen}">
  <div v-if="navOpen" class="nav-backdrop" @click="navOpen=false"></div>
  <aside class="app-sidebar"><BrandLogo/><div class="sidebar-store"><span class="store-dot"></span><span>{{workspace?.store.name||'门店工作台'}}<small>{{workspace?.store.sampleData?'虚构体验门店':'本机开发环境'}}</small></span></div><p class="nav-label">{{me.role==='manager'?'经营与服务':me.role==='staff'?'我的服务':'专属护理'}}</p><button class="nav-button" :class="{active:tab==='工作台'}" @click="navigate('工作台')"><UiIcon name="home"/>{{me.role==='manager'?'工作台':me.role==='staff'?'今日安排':'金牌顾问'}}</button><button class="nav-button" :class="{active:tab==='预约日历'}" @click="navigate('预约日历')"><UiIcon name="calendar"/>{{me.role==='staff'?'我的日程':'预约日历'}}</button><button class="nav-button" :class="{active:tab==='服务历史'}" @click="navigate('服务历史')"><UiIcon name="clock"/>服务历史</button><button v-if="me.role==='customer'" class="nav-button" :class="{active:tab==='我的档案'}" @click="navigate('我的档案')"><UiIcon name="users"/>我的档案</button><details v-if="showDaily" open class="nav-group"><summary>日常业务</summary><button class="nav-button" :class="{active:tab==='手动预约'}" @click="navigate('手动预约')"><UiIcon name="plus"/>查档与预约</button><button class="nav-button" :class="{active:tab==='任务记录'}" @click="navigate('任务记录')"><UiIcon name="task"/>任务记录</button><button v-if="perm('reception.view')" class="nav-button" :class="{active:tab==='人工接待'}" @click="navigate('人工接待')"><UiIcon name="chat"/>人工接待 <span v-if="handoffs.length" class="nav-count">{{handoffs.length}}</span></button><button v-if="me.role==='manager'&&me.canManageAccess" class="nav-button" :class="{active:tab==='人员权限'}" @click="navigate('人员权限')"><UiIcon name="users"/>人员权限</button></details><details class="nav-group" :open="['账号安全','人员管理','操作审计'].includes(tab)"><summary>账号与管理</summary><button class="nav-button" :class="{active:tab==='账号安全'}" @click="navigate('账号安全')"><UiIcon name="users"/>账号安全</button><template v-if="me.canManageAccess"><button class="nav-button" :class="{active:tab==='人员管理'}" @click="navigate('人员管理')"><UiIcon name="users"/>人员管理</button><button class="nav-button" :class="{active:tab==='操作审计'}" @click="navigate('操作审计')"><UiIcon name="task"/>操作审计</button></template></details><details v-if="me.canPublish" class="nav-group" :open="tab==='营销中心'"><summary>沟通与营销</summary><button class="nav-button" :class="{active:tab==='营销中心'}" @click="navigate('营销中心')"><UiIcon name="bag"/>一键发布</button></details><details v-if="showOperations" class="nav-group" :open="['角色与主数据','交易账本','候补排班','客户经营','获客内容','智能体与工作流','经营分析'].includes(tab)"><summary>经营中心</summary><button v-if="perm('masterdata.view')" class="nav-button" :class="{active:tab==='角色与主数据'}" @click="navigate('角色与主数据')"><UiIcon name="users"/>角色与主数据</button><button v-if="perm('ledger.view')" class="nav-button" :class="{active:tab==='交易账本'}" @click="navigate('交易账本')"><UiIcon name="bag"/>交易账本与对账</button><button v-if="perm('waitlist.view')" class="nav-button" :class="{active:tab==='候补排班'}" @click="navigate('候补排班')"><UiIcon name="clock"/>候补与排班提示</button><button v-if="allPerms('customer.read','retention.view')" class="nav-button" :class="{active:tab==='客户经营'}" @click="navigate('客户经营')"><UiIcon name="heart"/>客户经营</button><button v-if="perm('content.view')" class="nav-button" :class="{active:tab==='获客内容'}" @click="navigate('获客内容')"><UiIcon name="spark"/>获客内容</button><button v-if="allPerms('agent.view','workflow.view')" class="nav-button" :class="{active:tab==='智能体与工作流'}" @click="navigate('智能体与工作流')"><UiIcon name="task"/>智能体与工作流</button><button v-if="perm('analytics.view')" class="nav-button" :class="{active:tab==='经营分析'}" @click="navigate('经营分析')"><UiIcon name="search"/>经营分析</button></details><div class="identity"><span class="person-initial">{{me.name.slice(0,1)}}</span><span>{{me.name}}<small>{{roleLabel(me.roleCode)}} · {{me.id}}</small></span><button aria-label="退出登录" :disabled="busy" @click="logout"><UiIcon name="exit" :size="17"/></button></div></aside>
  <div class="workspace"><header class="topbar"><div class="topbar-left"><button class="mobile-menu" aria-label="展开菜单" @click="navOpen=!navOpen"><UiIcon name="menu"/></button><UiIcon class="desktop-mark" name="home" :size="17"/><b>{{workspace?.store.name}}</b><span class="topbar-divider">/</span><span>{{tab==='工作台'?(me.role==='manager'?'工作台':me.role==='staff'?'今日安排':'金牌顾问'):tab}}</span></div><div class="topbar-right"><div class="role-switcher"><button type="button" class="role-switch-btn" :disabled="!!switchingRole" aria-haspopup="true" :aria-expanded="roleMenuOpen" @click="roleMenuOpen=!roleMenuOpen"><UiIcon name="users" :size="14"/><span>{{switchingRole?'切换中…':roleLabel(me.roleCode)}}</span><i class="switch-caret">⌄</i></button><template v-if="roleMenuOpen"><div class="role-menu-backdrop" @click="roleMenuOpen=false"></div><div class="role-menu" role="menu"><p>免密切换身份</p><button v-for="r in quickRoles" :key="r.id" type="button" role="menuitem" :class="{active:me.id===r.id}" :disabled="!!switchingRole" @click="switchRole(r.id)"><span><b>{{r.label}} · {{r.name}}</b><small>{{r.scope}}</small></span><em v-if="me.id===r.id">当前</em></button></div></template></div><span class="data-badge">{{workspace?.store.sampleData?'模拟数据':'开发环境'}}</span><span v-if="me.role!=='customer'" class="mode-badge">{{mode==='stub'?'测试适配器':'真实模型'}}</span><span class="profile-mini">{{me.name.slice(0,1)}}</span></div></header>
   <div class="workspace-body"><p v-if="error" role="alert" class="error">{{error}}</p>
    <Workbench v-if="tab==='工作台'&&me.role!=='staff'" :data="workspace" :name="me.name" :role="me.role" :mode="mode" :can-publish="!!me.canPublish" :can-reception="perm('reception.view')" @navigate="navigate" @service="chooseService"><template #composer><div class="composer"><textarea ref="composerText" v-model="text" :placeholder="me.role==='manager'?'试试：查林知夏的权益，帮她安排周五的护理':'告诉我你的护理需求、时间和预算…'" rows="2"></textarea><button :disabled="busy" @click="send">{{busy?'处理中…':'发送'}} <UiIcon name="arrow" :size="17"/></button></div><div class="examples"><button v-for="example in me.role==='manager'?['查林知夏的权益','帮她约周五苏棠做水光','改到下午五点，其他不变']:['我的余额和补水卡还剩多少？','周五六点半能到，七点二十得走，预算 150 元，不办卡。','那就七点半再走，其他不变。']" :key="example" @click="text=example;composerText?.focus()">{{example}}</button><button v-if="task" :disabled="busy" @click="task=null;messages=[];selected=null;quoteResult=null">开始新任务</button></div></template><template #conversation><div v-if="task||messages.length" class="conversation"><article v-for="(m,i) in messages" :key="i" :class="{outgoing:m.actor===me.id}"><small>{{m.actor===me.id?'我':'门店'}}</small><p>{{m.text}}</p></article><article v-if="task?.result" class="answer-card"><p>{{task.result.message}}</p><div v-if="task.result.benefits"><b>{{task.result.benefits.name}}</b> · 余额 ¥{{(task.result.benefits.balanceFen||0)/100}}<p v-for="c in task.result.benefits.cards">次卡余 {{c.remaining}} 次 · 有效至 {{c.validThrough}}</p></div><small>任务 {{task.id.slice(0,8)}} · V{{task.version}} · {{task.status}}</small><button v-if="task.status==='待确认'" class="secondary" @click="cancel">取消草案</button></article><QuoteCard v-if="selected" :quote="selected" :busy="busy" @review="review"/></div></template></Workbench>
    <AccountSecurity v-if="tab==='账号安全'" :key="me.id" :token="token" :session-kind="me.sessionKind" @changed="passwordChanged"/><p v-if="tab==='账号安全'&&accountNotice" class="result-note" role="status">{{accountNotice}}</p><Personnel v-if="tab==='人员管理'&&me.canManageAccess" :key="me.id" :token="token" :actor-id="me.id"/><Audit v-if="tab==='操作审计'&&me.canManageAccess" :key="me.id" :token="token"/>
    <ServiceHistory v-if="tab==='服务历史'" :key="me.id" :token="token" @open="openHistory"/><StoreAccess v-if="tab==='人员权限'&&me.role==='manager'&&me.canManageAccess" :key="me.id" :token="token" :actor-id="me.id"/>
    <CustomerProfile v-if="tab==='我的档案' && me.role==='customer'" :key="me.id" :token="token" :customer-id="me.id"/>
    <Publishing v-if="tab==='营销中心'&&me.canPublish" :key="me.id" :token="token" :actor-id="me.id" @busy="busy=$event"/>
    <Schedule v-if="tab==='预约日历'||(me.role==='staff'&&tab==='工作台')" :key="me.id+(historySelection?.id||'')" :token="token" :role="me.role" :open-appointment="historySelection" @book="scheduleBooking" @updated="safe(refresh)"/>
    <section v-if="tab==='手动预约'" class="booking-page"><div class="page-heading"><span class="eyebrow">安心安排每一次护理</span><h1>查档与预约</h1><p>选择项目与时间，查看真实可约方案后再确认。</p></div><div class="booking-form-layout"><div class="panel form"><label v-if="me.role==='manager'">服务顾客<select v-model="customer" :disabled="busy"><option v-for="p in workspace?.options.customers||[]" :key="p.id" :value="p.id">{{p.name}}</option></select></label><label>护理项目<select v-model="service" :disabled="busy"><option v-for="s in workspace?.options.services||[]" :key="s.id" :value="s.id">{{s.name}} · {{s.minutes}}分钟 · ¥{{s.priceFen/100}}</option></select></label><label>美容师<select aria-label="美容师" v-model="staff" :disabled="busy"><option v-for="p in availableStaff" :key="p.id" :value="p.id">{{p.name}}</option></select></label><label>到店时间<input v-model="start" :disabled="busy" type="datetime-local"></label><button :disabled="busy||!workspace?.canBook||!staff||!service" @click="manual">查询可约方案 <UiIcon name="arrow" :size="16"/></button><p class="subtle">查询不占位。预约不扣款、不扣次。</p></div><div class="booking-help"><span class="icon-tile rose"><UiIcon name="heart" :size="28"/></span><h2>每一步，都先看清楚</h2><p>方案会列明项目、美容师、起止时间和预计另付金额。</p><p>确认时会再次核对档期、价格和权益。若条件变化，将返回修改提示。</p></div></div><QuoteCard v-if="selected" :quote="selected" :busy="busy" @review="review"/><p v-if="quoteResult" class="result-note">{{quoteResult.message}}</p></section>
    <section v-if="tab==='任务记录'" class="tasks-page"><div class="page-heading"><span class="eyebrow">沟通有始有终</span><h1>我的任务记录</h1><p>查看历史条件，继续未完成的咨询和预约。</p></div><div v-if="!tasks.length" class="panel empty-panel"><UiIcon name="task" :size="36"/><h3>还没有咨询任务</h3><button class="secondary" @click="navigate('工作台')">回到顾问</button></div><article v-for="t in tasks" :key="t.id" class="panel task-record"><span class="status-tag">{{t.status}}</span><small>V{{t.version}}</small><p>{{t.result.message||'打开任务查看本次沟通进度'}}</p><button class="secondary" @click="load(t)">打开任务 {{t.id.slice(0,8)}} <UiIcon name="arrow" :size="16"/></button></article></section>
    <section v-if="tab==='人工接待'" class="human-page"><div class="page-heading"><span class="eyebrow">重要的沟通，由你接住</span><h1>人工接待</h1><p>接手后保留原会话，自动回复保持暂停。</p></div><div class="human-layout"><div class="panel"><p v-if="!handoffs.length" class="subtle">暂时没有需要接待的会话。</p><button v-for="h in handoffs" :key="h.id" class="human-thread" @click="safe(async()=>{replyTask=h.id;messages=await api('/conversations/'+h.id+'/messages')})"><span class="icon-tile lilac"><UiIcon name="chat"/></span><span><b>{{h.status}}</b><small>{{h.id.slice(0,12)}}</small></span><UiIcon name="chevron" :size="16"/></button></div><div class="panel"><p v-if="!replyTask" class="subtle">选择左侧会话，查看顾客原文并回复。</p><article v-for="(m,i) in messages" v-if="replyTask" :key="i" class="human-message"><small>{{m.actor===me.id?'我':'顾客'}}</small><p>{{m.text}}</p></article><div v-if="replyTask && perm('reception.reply')" class="human-reply"><textarea v-model="replyText" placeholder="向顾客回复进度"></textarea><button :disabled="busy||!replyText.trim()" @click="reply">发送人工回复 <UiIcon name="arrow" :size="16"/></button></div><p v-if="replyTask && !perm('reception.reply')" class="subtle">当前身份可查看会话，无人工回复权限。</p></div></div></section>
    <RoleMaster v-if="tab==='角色与主数据' && perm('masterdata.view')" :key="me.id" :token="token" :can-manage="perm('masterdata.manage')"/>
    <LedgerPage v-if="tab==='交易账本' && perm('ledger.view')" :key="me.id" :token="token" :can-write="perm('ledger.write')"/>
    <WaitlistPage v-if="tab==='候补排班' && perm('waitlist.view')" :key="me.id" :token="token" :can-manage="perm('waitlist.manage')"/>
    <CustomerRetention v-if="tab==='客户经营' && allPerms('customer.read','retention.view')" :key="me.id" :token="token" :can-manage="perm('customer.manage')" :can-view="perm('retention.view')"/>
    <MarketingPage v-if="tab==='获客内容' && perm('content.view')" :key="me.id" :token="token" :can-manage="perm('content.manage')" :can-view="perm('content.view')"/>
    <AgentWorkflow v-if="tab==='智能体与工作流' && allPerms('agent.view','workflow.view')" :key="me.id" :token="token" :can-manage-agent="perm('agent.manage')" :can-manage-workflow="perm('workflow.manage')"/>
    <AnalyticsPage v-if="tab==='经营分析' && perm('analytics.view')" :key="me.id" :token="token" :can-manage="perm('analytics.manage')"/>

   </div>
  </div>
  <nav class="mobile-bottom-nav" aria-label="移动端导航"><button v-for="item in mobileNav" :key="item.tab" :class="{active:tab===item.tab}" @click="navigate(item.tab)"><UiIcon :name="item.icon" :size="21"/><span>{{item.label}}</span></button><button @click="navOpen=true"><UiIcon name="menu" :size="21"/><span>更多</span></button></nav>
  <div v-if="modal" class="overlay"><section role="dialog" aria-modal="true" aria-label="预约核对单" class="dialog"><div class="eyebrow">请核对本次安排</div><h2>预约核对单</h2><p>办理人 {{me.name}} · 服务顾客 {{modal.quote.customerName}}</p><h3>{{modal.quote.serviceName}}</h3><p>{{modal.quote.start.slice(0,16).replace('T',' ')}} — {{modal.quote.end.slice(11,16)}}</p><p>美容师 {{modal.quote.staffName}} · 床位 {{modal.quote.bed}}</p><p>标价 ¥{{modal.quote.priceFen/100}} · {{modal.quote.plannedCard?'拟用已有次卡 1 次':'按次付费'}}</p><h2>预计另付 ¥{{modal.quote.extraFen/100}}</h2><p>预约不扣款、不扣次。确认时将重新核对档期和权益。</p><button :disabled="busy" @click="commit">明确确认预约</button><button class="secondary" @click="modal=null;confirmationKey=''">返回核对</button></section></div>
 </div>
</template>

<style scoped>
.password-gate{min-height:100vh;padding:38px clamp(20px,6vw,100px);background:#f5f7fc}.password-gate>:first-child{margin-bottom:45px}
</style>
