<script setup lang="ts">
import {ref,onMounted,onBeforeUnmount,computed,watch,nextTick,defineAsyncComponent} from 'vue'
import Schedule from './Schedule.vue'
import Workbench from './Workbench.vue'
import TaskNavigation from './TaskNavigation.vue'
import ReceptionTools from './ReceptionTools.vue'
import StaffPrepPanel from './StaffPrepPanel.vue'
import GuestEntry from './GuestEntry.vue'
import AssistantDock from './AssistantDock.vue'
import SectionMeter from './SectionMeter.vue'
const bookingItem=computed(()=>workspace.value?.options?.services?.find((item:any)=>item.id===service.value))
const bookingStaff=computed(()=>availableStaff.value.find((item:any)=>item.id===staff.value)?.name)
const chatFilter=ref('all')
const filteredChats=computed(()=>handoffs.value.filter(h=>chatFilter.value==='all'||(chatFilter.value==='late'?h.overdue:chatFilter.value==='mine'?h.ownerId===me.value?.id:!h.ownerId)))
const inboxCounts=computed(()=>[
 {label:'待认领', value:handoffs.value.filter(h=>!h.ownerId).length},
 {label:'我在接待', value:handoffs.value.filter(h=>h.ownerId===me.value?.id).length},
 {label:'其他同事接待',value:handoffs.value.filter(h=>h.ownerId&&h.ownerId!==me.value?.id).length},
 {label:'等待超时',value:handoffs.value.filter(h=>h.overdue).length}
])
const CopilotHome = defineAsyncComponent(() => import('./CopilotHome.vue'))
const JourneyPage = defineAsyncComponent(() => import('./JourneyPage.vue'))
const ServiceProfiles = defineAsyncComponent(() => import('./ServiceProfiles.vue'))
const SettlementDesk = defineAsyncComponent(() => import('./SettlementDesk.vue'))
const TeamOps = defineAsyncComponent(() => import('./TeamOps.vue'))
const DistributionDesk = defineAsyncComponent(() => import('./DistributionDesk.vue'))
import Concierge from './Concierge.vue'
import CopilotPolicyPage from './CopilotPolicyPage.vue'
import PrivacyGovernancePage from './PrivacyGovernancePage.vue'
const BusinessBrief = defineAsyncComponent(() => import('./BusinessBrief.vue'))
const navigation = ref<InstanceType<typeof TaskNavigation>>()
const guide = ref<InstanceType<typeof Concierge>>()
const landing = new URLSearchParams(location.search)
const guestShop = ref(landing.get('shop') || 'hx')
const previewOpen = ref(landing.has('shop'))
const enterGuest = ref(false)
const requestedService = ref(landing.get('service') || '')
const originAppointment = ref('')
const source = ref(landing.get('src') || '')
const queued = ref<{customer:string;service:string;queueId:string}>()
const inboxTicket = computed(()=>handoffs.value.find(thread=>thread.id===replyTask.value))
const requestedQuestion = ref('')
const receptionMessages = ref<Array<{ actor: string; text: string; fromGuest: boolean }>>([])
const titleFor = (id:string) => ({
  '人工接待':'接待顾客','营销中心':'做推广','手动预约':'查档与预约','任务记录':'咨询记录',
  '获客内容':'内容与审核','角色与主数据':'门店与项目','交易账本':'交易与对账','客户经营':'顾客管理','多店 AI 策略':'多店 AI 策略','隐私与数据治理':'隐私与数据治理'
} as Record<string,string>)[id] || id
import UiIcon from './UiIcon.vue'
import QuoteCard from './QuoteCard.vue'
import BrandLogo from './BrandLogo.vue'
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
 {id:'DEMO_M1',label:'经营店长',name:'林店长',scope:'找经营异常、派任务、做推广',desc:'全局经营、人员权限、交易账本与模型对话',icon:'spark',code:'store_manager'},
 {id:'DEMO_F1',label:'前台接待',name:'周前台',scope:'看日程、登记候补',desc:'接待查档与预约，可查看经营只读数据',icon:'calendar',code:'front_desk'},
 {id:'DEMO_M2',label:'只读访客',name:'只读同事',scope:'浏览经营数据',desc:'仅浏览业务数据，写操作由后端拒绝',icon:'search',code:'readonly'},
 {id:'DEMO_E1',label:'美容师',name:'苏棠',scope:'查下一单，整理护理记录',desc:'查看本人服务日程与服务记录',icon:'clock',code:'beautician'},
 {id:'DEMO_C1',label:'顾客本人',name:'林知夏',scope:'说出你的需求，直接查档预约',desc:'金牌顾问对话、我的档案与卡券权益',icon:'heart',code:'customer'},
]
quickRoles.push({id:'DEMO_M3',label:'城西店长',name:'吴店长',scope:'接收跨店任务与回执',desc:'城西店负责人',icon:'store',code:'store_manager'})
quickRoles.push({id:'DEMO_E2',label:'美容师',name:'许静',scope:'查看交接与待办',desc:'查看本人站内任务',icon:'clock',code:'beautician'})
quickRoles.push({id:'DEMO_E3',label:'美容师',name:'林悦',scope:'查看交接与待办',desc:'查看本人站内任务',icon:'clock',code:'beautician'})
const roleOrder=[0,4,1,3,2,5].map(i=>quickRoles[i]!)
const switchingRole=ref(''),roleMenuOpen=ref(false)
function roleLabel(code:string){return ({store_manager:'经营端',front_desk:'前台端',readonly:'只读体验',beautician:'美容师端',customer:'顾客端'} as Record<string,string>)[code]||code}
watch(loginMode,()=>{password.value='';error.value=''})
const tasks=ref<any[]>([]), bookings=ref<any[]>([]), handoffs=ref<any[]>([]), messages=ref<any[]>([])
const task=ref<any>(null), text=ref(''), tab=ref('栖屿助手'), modal=ref<any>(null), selected=ref<any>(null)
const customer=ref('C1'), staff=ref('E1'), service=ref('1'), start=ref(''), quoteResult=ref<any>(null)
const replyText=ref(''), replyTask=ref(''), mode=ref('stub')
const workspace=ref<any>(null),navOpen=ref(false),composerText=ref<HTMLTextAreaElement|null>(null)
const historySelection=ref<{id:string;date:string}|null>(null)
function openHistory(value:{id:string;date:string}){historySelection.value=value;tab.value='预约日历';navOpen.value=false}
let authEpoch=0,operation=0
const perm=(code:string)=>!!(me.value?.permissions||[]).includes(code)
const allPerms=(...codes:string[])=>codes.every(c=>perm(c))
const showDaily=computed(()=>me.value?.role!=='staff')
// 入口需同时满足组件首屏并发请求的全部权限域，避免自定义角色只具其一导致整页 403
const tabPermissions:Record<string,string[]>={
 '经营简报':['analytics.view'],'人工接待':['reception.view'],'角色与主数据':['masterdata.view'],'交易账本':['ledger.view'],
 '候补排班':['waitlist.view'],'客户经营':['customer.read','retention.view'],'获客内容':['content.view'],
 '智能体与工作流':['agent.view','workflow.view'],'经营分析':['analytics.view']}
function canVisit(value:string){
 const role=me.value?.role
 if(value==='我的档案'||value==='我的护理')return role==='customer'
 if(value==='完工结算')return role==='customer'||role==='staff'||perm('ledger.view')
 if(value==='项目资料')return me.value?.roleCode==='store_manager'&&perm('masterdata.manage')
 if(value==='到店处理')return (me.value?.roleCode==='store_manager'&&me.value?.canBook)|| (me.value?.roleCode==='front_desk'&&perm('appointment.view'))
 if(value==='团队协作')return perm('schedule.view')&&(role==='staff'||(me.value?.roleCode==='store_manager'&&perm('masterdata.manage')&&(me.value.canBook||me.value.canManageAccess||!!me.value.mappedRole)))
 if(value==='获客追踪')return perm('analytics.view')
 if(value==='平台分发')return !!me.value?.canPublish
 if(value==='人员权限')return role==='manager'&&!!me.value?.canManageAccess
 if(value==='多店 AI 策略')return me.value?.roleCode==='store_manager'&&perm('analytics.view')
 if(value==='隐私与数据治理')return me.value?.roleCode==='store_manager'&&perm('customer.read')
 if(value==='人员管理'||value==='操作审计')return !!me.value?.canManageAccess
 if(value==='营销中心')return !!me.value?.canPublish
 if(['手动预约','任务记录'].includes(value))return showDaily.value
 if(tabPermissions[value])return allPerms(...tabPermissions[value])
 return ['栖屿助手','工作台','预约日历','服务历史','账号安全'].includes(value)
}
const availableStaff=computed(()=>(workspace.value?.options.staff||[]).filter((p:any)=>p.serviceIds.includes(service.value)))
const mobileNav = computed(() => {
  if (me.value?.role === 'staff') return [{tab:'栖屿助手',label:'助手',icon:'spark'},{tab:'工作台',label:'日程',icon:'home'},{tab:'团队协作',label:'团队',icon:'users'},{tab:'完工结算',label:'交接',icon:'task'},{tab:'服务历史',label:'历史',icon:'clock'}]
  const guest = me.value?.role === 'customer'
  return [
    { tab:'栖屿助手',label:'助手',icon:'spark' },
    { tab:'工作台',label:guest?'选护理':'门店',icon:'home' },
    { tab:'预约日历',label:guest?'我的预约':'预约',icon:'calendar' },
    ...(guest ? [{tab:'我的护理',label:'再约',icon:'heart'},{tab:'我的档案',label:'档案',icon:'users'}] :
      [{tab:'人工接待',label:'接待',icon:'chat'},
       ...(me.value?.canPublish ? [{tab:'营销中心',label:'推广',icon:'spark'}]:[])].filter(i=>canVisit(i.tab)))
  ]
})
watch(service,()=>{if(!availableStaff.value.some((p:any)=>p.id===staff.value))staff.value=availableStaff.value[0]?.id||''})
watch([customer,staff,service,start],()=>{selected.value=null;modal.value=null;quoteResult.value=null;confirmationKey=''},{flush:'sync'})
const inboxPending = ref(false)
const inboxError = ref('')
let inboxEpoch = 0
async function syncInbox() {
  const id = ++inboxEpoch
  const session = token.value
  const customerThread = tab.value === '工作台' && task.value?.human ? task.value.id : ''
  const storeInbox = tab.value === '人工接待' && perm('reception.view')
  if (!customerThread && !storeInbox) return
  const thread = storeInbox ? replyTask.value : customerThread
  inboxPending.value = true
  try {
    if (storeInbox) {
      const queue = await api('/handoffs')
      if (id !== inboxEpoch || token.value !== session) return
      handoffs.value = queue
      if (replyTask.value && !queue.some((item:any)=>item.id===replyTask.value)) clearTicket()
      if (thread && replyTask.value === thread) {
        const conversation=await api('/conversations/'+thread+'/messages')
        if (id === inboxEpoch && replyTask.value === thread) receptionMessages.value = conversation
      }
    } else if (task.value?.id === thread) {
      const conversation=await api('/conversations/'+thread+'/messages')
      if (id !== inboxEpoch || token.value !== session || task.value?.id!==thread) return
      messages.value = conversation
      const live = await api('/tasks/'+thread)
      if (id===inboxEpoch && task.value?.id===thread && !live.human) { task.value=live; selected.value=null }
    }
    inboxError.value = ''
  } catch (e) {
    if (id === inboxEpoch && session === token.value) {
      inboxError.value = e instanceof Error ? e.message : '会话刷新失败，请重试。'
    }
  } finally {
    if (id === inboxEpoch) inboxPending.value = false
  }
}
const inboxTimer = window.setInterval(() => {
  if (!document.hidden && !busy.value && !inboxPending.value &&
      (tab.value === '人工接待' || (tab.value === '工作台' && task.value?.human))) {
    void syncInbox()
  }
}, 12000)
onBeforeUnmount(() => window.clearInterval(inboxTimer))
watch([tab,token], () => {
  inboxEpoch++
  inboxPending.value=false
  inboxError.value=''
  if (tab.value === '人工接待' && !switchingRole.value) void syncInbox()
})
watch(tab, (value, previous) => {
  if (previous === '工作台' && value !== '工作台') requestedQuestion.value = ''
})
function navigate(value:string) {
  if (value==='门店工作台') value='工作台'
  if (me.value && !canVisit(value)) { error.value='当前身份无权打开「'+value+'」'; return }
  if (value!=='手动预约'&&queued.value) unlinkQueue()
  historySelection.value=null
  tab.value=value
  navOpen.value=false
  roleMenuOpen.value=false
  error.value=''
  quoteResult.value=null
  window.scrollTo({top:0})
}
function viewAsGuest(id: string, question = '') {
  if(id!==requestedService.value) {source.value='';originAppointment.value=''}
  requestedQuestion.value = question
  requestedService.value = id
  enterGuest.value = true
  window.scrollTo({top:0})
}
function clearTicket(){
  replyTask.value='';replyText.value='';receptionMessages.value=[]
}
function assignmentUpdated(closed:boolean){
  if (closed) clearTicket()
  void syncInbox()
}
function startRebook(id:string,aid:string){
  requestedService.value=id
  requestedQuestion.value=''
  originAppointment.value=aid
  source.value=''
  task.value=null;messages.value=[];selected.value=null
  navigate('工作台')
}
function unlinkQueue(){
  queued.value=undefined;selected.value=null;modal.value=null;quoteResult.value=null;confirmationKey=''
}
function fromQueue(item:{customer:string;service:string;queueId:string}){
  queued.value=item
  customer.value=item.customer
  service.value=item.service
  const local=new Date(Date.now()+8*3600000)
  const step=workspace.value?.store.step||30
  local.setUTCMinutes((Math.floor(local.getUTCMinutes()/step)+1)*step,0,0)
  start.value=local.toISOString().slice(0,16)
  navigate('手动预约')
}
function clearLanding(){
  source.value='';originAppointment.value='';requestedService.value='';requestedQuestion.value=''
  enterGuest.value=false;previewOpen.value=false;queued.value=undefined
  if(location.search)window.history.replaceState(null,'',location.pathname)
}
async function receiveGuestToken(value:string) {
  const epoch=++authEpoch
  await safe(async()=>{
    token.value=value
    tab.value = requestedService.value || requestedQuestion.value ? '工作台' : '栖屿助手'
    sessionStorage.setItem('qiyu.token', value)
    enterGuest.value=false;previewOpen.value=false
    await refresh()
    if(epoch===authEpoch&&me.value?.role!=='customer')clearLanding()
    window.scrollTo({top:0})
  })
}
function openGuideQuote(quote: any) {
  confirmationKey=''
  selected.value=quote
  void review()
}
async function requestHuman(message: string) {
  if (busy.value) {
    const session=token.value
    const waitForReady=watch(busy, pending=>{
      if(pending) return
      waitForReady()
      if(token.value===session && me.value?.role==='customer' && workspace.value) void requestHuman(message)
    })
    return
  }
  requestedQuestion.value=''
  requestedService.value=''
  if (task.value && ['已取消','已完成'].includes(task.value.status)) {
    task.value=null
    messages.value=[]
  }
  text.value=message
  await send()
  await nextTick()
  document.querySelector('#conversation-panel')?.scrollIntoView({block:'center'})
}
async function openReception(id: string) {
  inboxEpoch++
  inboxPending.value=false
  replyTask.value=id
  replyText.value=''
  receptionMessages.value=[]
  const result = await api('/conversations/'+id+'/messages')
  if (replyTask.value === id) receptionMessages.value=result
}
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
  perm('reception.view')?optional('/handoffs'):Promise.resolve([])])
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
 if(switchingRole.value || busy.value)return
 if (roleId !== 'DEMO_C1' || me.value) clearLanding()
 else {enterGuest.value=false;previewOpen.value=false}
 const epoch=++authEpoch,old=token.value
 switchingRole.value=roleId;roleMenuOpen.value=false;error.value=''
 try{
  const d=await api('/dev/login',{account:roleId,password:'qiyu-demo'})
  if(epoch!==authEpoch)return
  if(old)fetch('/api/auth/logout',{method:'POST',headers:{Authorization:'Bearer '+old}}).catch(()=>{})
  me.value=null
  token.value=d.token;password.value='';sessionStorage.setItem('qiyu.token',d.token)
  forcePassword.value=false;historySelection.value=null;workspace.value=null;navOpen.value=false
  start.value='';tab.value=roleId==='DEMO_C1'&&(requestedService.value||requestedQuestion.value)?'工作台':'栖屿助手';task.value=null;messages.value=[];modal.value=null;selected.value=null
  quoteResult.value=null;bookings.value=[];tasks.value=[];handoffs.value=[];replyTask.value='';replyText.value='';receptionMessages.value=[]
  confirmationKey='';text.value='';accountNotice.value='';operation++;busy.value=false
  await refresh()
 }catch(e:any){
  if(epoch===authEpoch&&e?.name!=='SessionChanged'){
    if (!me.value) {token.value='';sessionStorage.removeItem('qiyu.token')}
    error.value=e?.message||'角色切换失败，请稍后重试'
  }
 }finally{
  if(epoch===authEpoch)switchingRole.value=''
 }
}
function passwordChanged(value:string){authEpoch++;token.value=value;sessionStorage.setItem('qiyu.token',value);accountNotice.value='密码已更新，其他会话已退出。';safe(refresh)}
async function logout(){if(busy.value)return;clearLanding();busy.value=true;const old=token.value;let disconnected=false;try{if(old){const r=await fetch('/api/auth/logout',{method:'POST',headers:{Authorization:'Bearer '+old},signal:AbortSignal.timeout(8000)});disconnected=!r.ok&&r.status!==401}}catch{disconnected=true}historySelection.value=null;authEpoch++;operation++;workspace.value=null;navOpen.value=false;roleMenuOpen.value=false;switchingRole.value='';busy.value=false;start.value='';tab.value='栖屿助手';sessionStorage.removeItem('qiyu.token');token.value='';me.value=null;forcePassword.value=false;accountNotice.value='';error.value=disconnected?'网络未连通，已退出本机页面；服务端会话未确认注销。':'';password.value='';task.value=null;messages.value=[];modal.value=null;selected.value=null;quoteResult.value=null;bookings.value=[];tasks.value=[];handoffs.value=[];replyTask.value='';replyText.value='';receptionMessages.value=[];confirmationKey='';text.value=''}
async function send(){
  if(!text.value.trim() || busy.value) return
  if(task.value && ['已完成','已取消'].includes(task.value.status)){task.value=null; messages.value=[]; selected.value=null}
  if (me.value.role === 'customer' && !task.value?.human && guide.value &&
      /了解|介绍|步骤|适合|推荐|先看看|哪个项目|哪些项目/.test(text.value) &&
      !/人工|店员|投诉|真人|不适|过敏|怀孕|不舒服|权益|余额/.test(text.value)) {
    const question = text.value
    text.value = ''
    await guide.value.ask(question)
    document.querySelector('.guide')?.scrollIntoView({block:'start'})
    return
  }
  await safe(async()=>{if(!task.value)task.value=await api('/conversations',{});task.value=await api('/conversations/'+task.value.id+'/messages',{text:text.value,clientId:crypto.randomUUID(),version:task.value.version});messages.value=await api('/conversations/'+task.value.id+'/messages');text.value='';selected.value=task.value.result?.quote;await refresh()})}
async function load(t:any){await safe(async()=>{task.value=await api('/tasks/'+t.id);selected.value=task.value.result?.quote;messages.value=await api('/conversations/'+t.id+'/messages');tab.value='工作台'})}
async function review(){await safe(async()=>{modal.value=await api('/reviews',{quoteId:selected.value.id,version:selected.value.version})})}
let confirmationKey=''
async function commit() {
  if (busy.value || !modal.value) return
  const { quote, reviewId } = modal.value
  await safe(async () => {
    confirmationKey ||= crypto.randomUUID()
    const result = await api('/appointments', {
      quoteId:quote.id, version:quote.version, reviewId, key:confirmationKey,
    })
    if (task.value?.result?.quote?.id === quote.id) { task.value=null; messages.value=[] }
    clearLanding()
    modal.value=null
    confirmationKey=''
    selected.value=null
    quoteResult.value={message:'预约已成功，编号 '+result.id}
    tab.value='预约日历'
    window.scrollTo({top:0})
    await refresh()
  })
}
async function manual(){await safe(async()=>{selected.value=await api('/quotes',{customer:me.value.role==='customer'?me.value.id:customer.value,staff:staff.value,service:service.value,start:start.value+':00+08:00',allowExistingCard:true,queueId:queued.value?.service===service.value&&queued.value?.customer===customer.value?queued.value?.queueId:undefined,
  source:me.value.role==='customer'&&requestedService.value===service.value?source.value||undefined:undefined,
  originAppointment:me.value.role==='customer'&&requestedService.value===service.value?originAppointment.value||undefined:undefined});quoteResult.value={message:'查档完成，请核对方案。'}})}
function scheduleBooking(value:{date:string;staff:string;time:string}){
  if(me.value?.role==='customer'){
    requestedService.value=''
    source.value=''
    originAppointment.value=''
    requestedQuestion.value=value.date?'帮我查 '+value.date+' 的可约时间':'帮我查可约时间'
    selected.value=null
    quoteResult.value=null
    navigate('工作台')
    return
  }
  start.value=value.date+'T'+value.time
  if(value.staff)staff.value=value.staff
  selected.value=null
  quoteResult.value=null
  tab.value='手动预约'
}
async function cancel(){await safe(async()=>{task.value=await api('/tasks/'+task.value.id+'/cancel',{version:task.value.version});selected.value=null;await refresh()})}
async function reply(){await safe(async()=>{await api('/handoffs/'+replyTask.value+'/reply',{text:replyText.value,clientId:crypto.randomUUID(),version:0});replyText.value='';await openReception(replyTask.value);await refresh()})}
onMounted(()=>safe(async()=>{
  mode.value=(await api('/health')).mode
  if(token.value) {
    try { await refresh() } catch(e) { if(!me.value){ token.value='';sessionStorage.removeItem('qiyu.token') };throw e }
  }
}))
</script>

<template>
 <main v-if="switchingRole && !me" class="change-role" role="status"><BrandLogo/>正在切换工作台…</main>
 <main v-else-if="!me && enterGuest" class="browse-guest signup-view">
   <header><BrandLogo/><button class="secondary" @click="enterGuest=false">返回</button></header>
   <GuestEntry :shop="guestShop" :service="requestedService" :busy="busy" @authenticated="receiveGuestToken"/>
   <button v-if="guestShop==='hx'" type="button" class="demo-continue" :disabled="busy" @click="switchRole('DEMO_C1')">用虚构顾客林知夏继续体验</button>
   <p v-if="error" class="error">{{error}}</p>
 </main>
 <main v-else-if="!me && previewOpen" class="browse-guest">
   <header><BrandLogo/><button class="secondary" @click="clearLanding">返回登录</button></header>
   <Concierge :shop="guestShop" :initial-service="requestedService" @login="viewAsGuest"/><button type="button" class="demo-continue" @click="enterGuest=true">已有账号或新客注册</button>
 </main>
 <main v-else-if="!me" class="entry">
   <section class="entry-main">
     <header class="entry-head"><BrandLogo/><span class="demo-label">本机演示</span></header>
     <div class="entry-content">
       <h1>今天，交给栖屿做什么？</h1>
       <p class="entry-hint">体验身份可用在线模型。请只输入虚构内容，操作前可核对。</p>
       <div class="entry-primary">
         <button v-for="r in roleOrder.slice(0,2)" :key="r.id" class="quick-role-card" :disabled="!!switchingRole || busy"
                 @click="switchRole(r.id)" :aria-label="r.label + ' ' + r.name">
           <span class="entry-symbol"><UiIcon :name="r.code==='customer'?'heart':'grid'" :size="23"/></span>
           <span class="entry-purpose">
             <strong>{{r.code==='customer'?'我是顾客':'管理门店'}}</strong>
             <span>{{ r.scope }}</span>
             <small>{{r.label}}　{{r.name}}</small>
           </span>
           <UiIcon name="arrow" :size="20"/>
         </button>
       </div>
       <div class="entry-others" aria-label="其他演示角色">
         <button v-for="r in roleOrder.slice(2)" :key="r.id" class="quick-role-card" :disabled="!!switchingRole || busy"
                 :title="r.scope" @click="switchRole(r.id)"><UiIcon :name="r.icon" :size="17"/>{{r.label}}</button>
       </div>
       <button class="new-guest-button" type="button" @click="enterGuest=true;error=''">新客注册 / 顾客登录</button>
       <button class="peek-catalog" type="button" @click="previewOpen=true;error=''">不登录，先看看护理项目 <UiIcon name="arrow" :size="16"/></button>
  <details class="credential-box"><summary>使用账号密码登录</summary><label>登录方式<select v-model="loginMode" :disabled="busy"><option value="password">账号密码</option><option value="development">开发体验身份</option></select></label><label v-if="loginMode==='password'">登录账号<input v-model="username" autocomplete="username" maxlength="64" placeholder="请输入你的账号" :disabled="busy"></label><label v-else>独立测试账号<select v-model="account" :disabled="busy"><optgroup label="今日虚构体验店"><option value="DEMO_M1">林店长 · 体验店经营端</option><option value="DEMO_F1">周前台 · 体验店前台</option><option value="DEMO_E1">苏棠 · 体验店美容师</option><option value="DEMO_C1">林知夏 · 体验店顾客</option><option value="DEMO_M2">只读同事 · 体验店</option></optgroup><optgroup label="原有验收门店"><option value="M1">林店长 · 经营端</option><option value="C1">林知夏 · 顾客端</option><option value="E1">苏棠 · 美容师端</option><option value="M2">只读同事 · 经营端</option><option value="C2">陈曼婷 · 顾客端</option></optgroup></select></label><label>{{loginMode==='password'?'登录密码':'测试密码'}}<input v-model="password" type="password" autocomplete="current-password" maxlength="128" :disabled="busy" @keyup.enter="!busy&&login()"></label><button class="login-submit" :disabled="busy" @click="login">{{busy?'正在进入…':'登录工作台'}} <UiIcon name="arrow" :size="18"/></button></details><p v-if="error" class="error" role="alert">{{error}}</p>
     </div>
   </section>
   <aside class="entry-photo" aria-label="栖屿美业">
     <div class="entry-quote"><span>QIYU</span><p>让每一次相遇，<br>都有回应。</p></div>
   </aside>
 </main>
 <main v-else-if="forcePassword" class="password-gate"><BrandLogo/><AccountSecurity :token="token" :forced="true" :session-kind="me.sessionKind" @changed="passwordChanged" @logout="logout"/></main>
 <div v-else class="layout" :class="{'nav-is-open':navOpen,'assistant-layout':tab==='栖屿助手'}">
  <div v-if="navOpen" class="nav-backdrop" @click="navOpen=false"></div>
  <aside class="app-sidebar"><BrandLogo/><div class="sidebar-store"><UiIcon name="store" :size="18"/><span>{{workspace?.store.name||'门店工作台'}}<small>{{workspace?.store.sampleData?'虚构体验门店':'本机开发环境'}}</small></span></div><TaskNavigation ref="navigation" :key="me.id" :role="me.role" :tab="tab" :can-visit="canVisit"
     :can-book="!!workspace?.canBook" :human-count="handoffs.length" @choose="navigate"/>
   <div class="identity"><span class="person-initial">{{me.name.slice(0,1)}}</span><span>{{me.name}}<small>{{roleLabel(me.roleCode)}}</small></span><button aria-label="退出登录" :disabled="busy" @click="logout"><UiIcon name="exit" :size="17"/></button></div></aside>
  <div class="workspace"><header class="topbar"><div class="topbar-left"><button class="mobile-menu" aria-label="展开菜单" @click="navOpen=!navOpen"><UiIcon name="menu"/></button><b class="mobile-store-name">{{workspace?.store.name}}</b><span class="desktop-bread">{{workspace?.store.name||'栖屿美业'}}</span><UiIcon class="desktop-mark" name="chevron" :size="14"/><span>{{tab==='工作台'?(me.role==='manager'?'工作台':me.role==='staff'?'今日安排':'选护理'):titleFor(tab)}}</span></div><div class="topbar-right">
      <AssistantDock v-if="tab!=='栖屿助手'" :key="token+tab" :tab="tab" :role="me.role" :token="token" :name="me.name"
       :store-name="workspace?.store.name" @navigate="navigate" @handoff="id=>load({id})" @refresh="!switchingRole&&safe(refresh)"/>
      <button type="button" class="quick-search" aria-label="搜索功能" @click="navigation?.openSearch()"><UiIcon name="search" :size="18"/></button><div class="role-switcher" v-if="me.sessionKind==='development'"><button type="button" class="role-switch-btn" :disabled="!!switchingRole || busy" aria-haspopup="true" :aria-expanded="roleMenuOpen" @click="roleMenuOpen=!roleMenuOpen"><UiIcon name="users" :size="14"/><span>{{switchingRole?'切换中…':roleLabel(me.roleCode)}}</span><i class="switch-caret">⌄</i></button><template v-if="roleMenuOpen"><div class="role-menu-backdrop" @click="roleMenuOpen=false"></div><div class="role-menu" role="menu"><p>免密切换身份</p><button v-for="r in quickRoles" :key="r.id" type="button" role="menuitem" :class="{active:me.id===r.id}" :disabled="!!switchingRole || busy" @click="switchRole(r.id)"><span><b>{{r.label}} · {{r.name}}</b><small>{{r.scope}}</small></span><em v-if="me.id===r.id">当前</em></button></div></template></div><span class="data-badge">{{workspace?.store.sampleData?'模拟数据':'开发环境'}}</span><span v-if="tab!=='栖屿助手'&&me.role!=='customer'" class="mode-badge">{{mode==='stub'?'测试适配器':'真实模型'}}</span><span class="profile-mini" :title="me.name">{{me.name.slice(0,1)}}</span></div></header>
   <div class="workspace-body"><p v-if="quoteResult && tab==='预约日历'" role="status" class="result-note">{{quoteResult.message}}</p><p v-if="error" role="alert" class="error">{{error}}</p>
    <CopilotHome v-if="tab==='栖屿助手'" :key="token" :token="token" :name="me.name" :role="me.role" :store-name="workspace?.store.name" @navigate="navigate" @handoff="id=>load({id})" @refresh="!switchingRole && safe(refresh)"/>
    <div v-if="tab==='工作台' && me.role==='manager'" class="next-links">
      <button v-for="key in ['完工结算','到店处理','团队协作','项目资料','获客追踪'].filter(canVisit)" :key="key" @click="navigate(key)">{{key}}<UiIcon name="chevron" :size="13"/></button>
    </div>
    <div v-if="tab==='营销中心'" class="next-links"><button @click="navigate('获客追踪')" v-if="canVisit('获客追踪')">生成活动入口</button><button @click="navigate('平台分发')">平台分发与回执</button></div>
    <SettlementDesk v-if="tab==='完工结算'&&canVisit(tab)" :key="token" :token="token"/>
    <TeamOps v-if="tab==='团队协作'&&canVisit(tab)" :key="token" :token="token" :role="me.role"/>
    <ServiceProfiles v-if="tab==='项目资料'&&canVisit(tab)" :key="token" :token="token"/>
    <CopilotPolicyPage v-if="tab==='多店 AI 策略'&&canVisit(tab)" :key="token" :token="token"/>
    <PrivacyGovernancePage v-if="tab==='隐私与数据治理'&&canVisit(tab)" :key="token" :token="token"/>
    <DistributionDesk v-if="tab==='平台分发'&&canVisit(tab)" :key="token" :token="token" @busy="busy=$event" @compose="navigate('营销中心')"/>
    <StaffPrepPanel v-if="tab==='到店处理'&&canVisit(tab)" :key="token+'-frontdesk'" :token="token" :role="me.role" />
    <StaffPrepPanel v-if="tab==='工作台'&&me.role==='staff'" :key="token+'-staffprep'" :token="token" :role="me.role" />
    <JourneyPage v-if="['我的护理','到店处理','获客追踪'].includes(tab)&&canVisit(tab)" :key="token+tab"
     :mode="tab==='我的护理'?'mine':tab==='到店处理'?'visits':'campaigns'" :can-publish="!!me.canPublish" :token="token" @rebook="startRebook" @go="navigate" @book="fromQueue"/>
    <BusinessBrief v-if="tab==='经营简报' && perm('analytics.view')" :key="me.id" :token="token"/>
    <Workbench :token="token" :key="me.id" :can-brief="perm('analytics.view')" :can-content="perm('content.view')" :has-conversation="!!task || messages.length>0" v-if="tab==='工作台'&&me.role!=='staff'" :data="workspace" :name="me.name" :role="me.role" :mode="mode" :can-publish="!!me.canPublish" :can-reception="perm('reception.view')" @navigate="navigate" @service="chooseService"><template #guide>
      <div v-if="me.role==='customer'&&(source||originAppointment)" class="panel reception-notice"><span>{{originAppointment?'再约同项目':'来自推广入口'}}　价格和时段以本次查询为准。</span><button class="secondary" @click="clearLanding();selected=null">不带来源重新选</button></div>
      <Concierge v-if="me.role==='customer' && !task?.human"  ref="guide" :token="token" :busy="busy" :initial-service="requestedService" :source="source" :origin-appointment="originAppointment" :initial-question="requestedQuestion" @quote="openGuideQuote" @human="requestHuman"/>
      <div v-else-if="task?.human" class="panel reception-notice"><b>已转人工接待，自动推荐已暂停</b><button class="secondary" :disabled="inboxPending || busy" @click="syncInbox">刷新回复</button><small v-if="inboxError" role="alert">{{inboxError}}</small></div>
    </template><template #composer><div class="composer"><textarea ref="composerText" v-model="text" :placeholder="me.role==='manager'?'试试：查林知夏的权益，帮她安排周五的护理':'告诉我你的护理需求、时间和预算…'" rows="2"></textarea><button :disabled="busy" @click="send">{{busy?'处理中…':'发送'}} <UiIcon name="arrow" :size="17"/></button></div><div class="examples"><button v-for="example in me.role==='manager'?['查林知夏的权益','帮她约周五苏棠做水光','改到下午五点，其他不变']:['我的余额和补水卡还剩多少？','周五六点半能到，七点二十得走，预算 150 元，不办卡。','那就七点半再走，其他不变。']" :key="example" @click="text=example;composerText?.focus()">{{example}}</button><button v-if="task" :disabled="busy" @click="task=null;messages=[];selected=null;quoteResult=null">开始新任务</button></div></template><template #conversation><div v-if="task||messages.length" class="conversation"><article v-for="(m,i) in messages" :key="i" :class="{outgoing:m.actor===me.id}"><small>{{m.actor===me.id?'我':'门店'}}</small><p>{{m.text}}</p></article><article v-if="task?.result" class="answer-card"><p>{{task.result.message}}</p><div v-if="task.result.benefits"><b>{{task.result.benefits.name}}</b> · 余额 ¥{{(task.result.benefits.balanceFen||0)/100}}<p v-for="c in task.result.benefits.cards">次卡余 {{c.remaining}} 次 · 有效至 {{c.validThrough}}</p></div><small>任务 {{task.id.slice(0,8)}} · V{{task.version}} · {{task.status}}</small><button v-if="task.status==='待确认'" class="secondary" @click="cancel">取消草案</button></article><QuoteCard v-if="selected" :quote="selected" :busy="busy" @review="review"/></div></template></Workbench>
    <AccountSecurity v-if="tab==='账号安全'" :key="me.id" :token="token" :session-kind="me.sessionKind" @changed="passwordChanged"/><p v-if="tab==='账号安全'&&accountNotice" class="result-note" role="status">{{accountNotice}}</p><Personnel v-if="tab==='人员管理'&&me.canManageAccess" :key="me.id" :token="token" :actor-id="me.id"/><Audit v-if="tab==='操作审计'&&me.canManageAccess" :key="me.id" :token="token"/>
    <ServiceHistory v-if="tab==='服务历史'" :key="me.id" :token="token" @open="openHistory"/><StoreAccess v-if="tab==='人员权限'&&me.role==='manager'&&me.canManageAccess" :key="me.id" :token="token" :actor-id="me.id"/>
    <CustomerProfile v-if="tab==='我的档案' && me.role==='customer'" :key="me.id" :token="token" :customer-id="me.id" :services="workspace?.options?.services" :today="workspace?.today" @open="openHistory"/>
    <Publishing v-if="tab==='营销中心'&&me.canPublish" :key="me.id" :token="token" :actor-id="me.id" @busy="busy=$event"/>
    <Schedule v-if="tab==='预约日历'||(me.role==='staff'&&tab==='工作台')" :key="me.id+(historySelection?.id||'')" :token="token" :role="me.role" :open-appointment="historySelection" @book="scheduleBooking" @updated="safe(refresh)"/>
    <section v-if="tab==='手动预约'" class="booking-page"><div class="page-heading"><span class="eyebrow">指定到店时间与美容师</span><h1>查档与预约</h1><p v-if="queued" class="result-note">临时到店排队　核对本次排队的顾客、项目和今天的空档后提交。<button class="secondary" @click="unlinkQueue" :disabled="busy">解除排队关联</button></p><p>选择项目与时间，查看真实可约方案后再确认。</p></div><div class="booking-form-layout"><div class="panel form"><label v-if="me.role==='manager'">服务顾客<select v-model="customer" :disabled="busy||!!queued"><option v-for="p in workspace?.options.customers||[]" :key="p.id" :value="p.id">{{p.name}}</option></select></label><label>护理项目<select v-model="service" :disabled="busy||!!queued"><option v-for="s in workspace?.options.services||[]" :key="s.id" :value="s.id">{{s.name}} · {{s.minutes}}分钟 · ¥{{s.priceFen/100}}</option></select></label><label>美容师<select aria-label="美容师" v-model="staff" :disabled="busy"><option v-for="p in availableStaff" :key="p.id" :value="p.id">{{p.name}}</option></select></label><label>到店时间<input v-model="start" :disabled="busy" type="datetime-local"></label><button :disabled="busy||!workspace?.canBook||!staff||!service" @click="manual">查询可约方案 <UiIcon name="arrow" :size="16"/></button><p class="subtle">查询不占位。预约不扣款、不扣次。</p></div><div class="booking-help manual-preview">
       <header><span>预约预览</span><span>{{selected?'已查档':'待查档'}}</span></header>
       <h2>{{bookingItem?.name||'请选择护理项目'}}</h2>
       <p class="selected-price">{{bookingItem ? '¥'+bookingItem.priceFen/100 : '—'}} <span>门店价　{{bookingItem?.minutes||'—'}} 分钟</span></p>
       <dl><div><dt>到店</dt><dd>{{start.replace('T',' ')||'待选'}}</dd></div><div><dt>美容师</dt><dd>{{bookingStaff||'待选'}}</dd></div><div><dt>门店</dt><dd>{{workspace?.store?.name}}</dd></div></dl>
       <p v-if="selected">已核对资源，预计另付 ¥{{selected.extraFen/100}}，请在下方查看核对单。</p>
       <p v-else>实际档期和卡后费用以查档结果为准。明确确认后才会预约。</p></div></div><QuoteCard v-if="selected" :quote="selected" :busy="busy" @review="review"/><p v-if="quoteResult" class="result-note">{{quoteResult.message}}</p></section>
    <section v-if="tab==='任务记录'" class="tasks-page"><div class="page-heading"><span class="eyebrow">站内接待</span><h1>咨询记录</h1><p>查看历史条件，继续未完成的咨询和预约。</p></div><div v-if="!tasks.length" class="panel empty-panel"><UiIcon name="task" :size="36"/><h3>还没有咨询任务</h3><button class="secondary" @click="navigate('工作台')">回到顾问</button></div><article v-for="t in tasks" :key="t.id" class="panel task-record"><UiIcon :name="t.human?'chat':'task'" :size="20"/><span class="status-tag">{{t.status}}</span><small>{{t.human?'人工接待':'服务咨询'}}</small><p>{{t.result.message||'打开任务查看本次沟通进度'}}</p><button class="secondary" @click="load(t)">打开任务 {{t.id.slice(0,8)}} <UiIcon name="arrow" :size="16"/></button></article></section>
    <section v-if="tab==='人工接待'" class="human-page"><div class="page-heading"><span class="eyebrow">门店服务</span><div class="inbox-heading"><h1>人工接待</h1><button type="button" class="secondary" :disabled="inboxPending || busy" @click="syncInbox">{{inboxPending?'刷新中…':'刷新会话'}}</button></div><p>人工接待期间，自动回复已暂停。超时会话优先处理，回复和结案都会留下站内回执。</p><p v-if="inboxError" class="error" role="alert">{{inboxError}}</p></div><SectionMeter :values="inboxCounts" title="当前会话" unit="条"/><div class="human-sla-strip"><strong>人工 SLA</strong><span>超时 {{inboxCounts.find(item=>item.label==='等待超时')?.value||0}} 条</span><span>待认领 {{inboxCounts.find(item=>item.label==='待认领')?.value||0}} 条</span><span>站内回复，不自动外发</span></div>
      <div class="human-layout"><div class="panel chat-queue">
      <div class="chat-tabs"><button v-for="item in [{v:'all',title:'全部'},{v:'free',title:'待接手'},{v:'mine',title:'我的'},{v:'late',title:'超时'}]" :key="item.v" :aria-pressed="chatFilter===item.v" @click="chatFilter=item.v">{{item.title}}</button></div>
      <p v-if="!filteredChats.length" class="subtle">这组会话已处理完毕。</p>
      <button v-for="h in filteredChats" :key="h.id" class="human-thread" :class="{chosen:h.id===replyTask}" :disabled="busy" @click="safe(()=>openReception(h.id))"><span class="inbox-avatar">{{(h.customerName||'客').slice(-1)}}</span><span><b>{{h.customerName || '门店咨询'}}</b><em :class="{overdue:h.overdue}">{{h.overdue?'等待超时':h.status}}</em><small>{{h.ownerName || h.result?.message || h.id.slice(0,12)}}</small></span><UiIcon name="chevron" :size="16"/></button></div><div class="panel">
     <ReceptionTools :key="me.id" :token="token" :thread="inboxTicket" :actor="me.id" :admin="!!me.canManageAccess" :reply="perm('reception.reply')" @updated="assignmentUpdated"/>
     <div class="chat-empty" v-if="!replyTask"><UiIcon name="chat" :size="33"/><h2>{{handoffs.length?'先选择一位顾客':'目前没有待接待的咨询'}}</h2><p>接手后可查看原始需求、回复消息或交给在岗同事。</p></div><article v-for="(m,i) in receptionMessages" v-if="replyTask" :key="i" class="human-message" :class="{self:m.actor===me.id}"><small>{{m.actor===me.id?'我':m.fromGuest?'顾客':'接待同事'}}</small><p>{{m.text}}</p></article><div v-if="inboxTicket && perm('reception.reply') && (!inboxTicket.ownerId || inboxTicket.ownerId===me.id)" class="human-reply"><textarea v-model="replyText" placeholder="向顾客回复进度"></textarea><button :disabled="busy||!replyText.trim()" @click="reply">发送人工回复 <UiIcon name="arrow" :size="16"/></button></div><p v-if="replyTask && !perm('reception.reply')" class="subtle">当前身份可查看会话，无人工回复权限。</p></div></div></section>
    <RoleMaster v-if="tab==='角色与主数据' && perm('masterdata.view')" :key="me.id" :token="token" :can-manage="perm('masterdata.manage')"/>
    <LedgerPage v-if="tab==='交易账本' && perm('ledger.view')" :key="me.id" :token="token" :can-write="perm('ledger.write')"/>
    <WaitlistPage v-if="tab==='候补排班' && perm('waitlist.view')" :key="me.id" :token="token" :can-manage="perm('waitlist.manage')"/>
    <CustomerRetention v-if="tab==='客户经营' && allPerms('customer.read','retention.view')" :key="me.id" :token="token" :can-manage="perm('customer.manage')" :can-view="perm('retention.view')" :services="workspace?.options?.services"/>
    <MarketingPage v-if="tab==='获客内容' && perm('content.view')" :key="me.id" :token="token" :can-manage="perm('content.manage')" :can-view="perm('content.view')"/>
    <AgentWorkflow v-if="tab==='智能体与工作流' && allPerms('agent.view','workflow.view')" :key="me.id" :token="token" :can-manage-agent="perm('agent.manage')" :can-manage-workflow="perm('workflow.manage')"/>
    <AnalyticsPage v-if="tab==='经营分析' && perm('analytics.view')" :key="me.id" :token="token" :can-manage="perm('analytics.manage')"/>

   </div>
  </div>
  <nav class="mobile-bottom-nav" aria-label="移动端导航"><button v-for="item in mobileNav" :key="item.tab" :class="{active:tab===item.tab}" :aria-current="tab===item.tab?'page':undefined" @click="navigate(item.tab)"><UiIcon :name="item.icon" :size="21"/><span>{{item.label}}</span></button></nav>
  <div v-if="modal" class="overlay"><section role="dialog" aria-modal="true" aria-label="预约核对单" class="dialog"><div class="eyebrow">请核对本次安排</div><h2>预约核对单</h2><p>{{workspace?.store.name}}　核对单 5 分钟有效，暂不占位</p><p v-if="error" role="alert" class="error">{{ error }}</p><p>办理人 {{me.name}} · 服务顾客 {{modal.quote.customerName}}</p><h3>{{modal.quote.serviceName}}</h3><p>{{modal.quote.start.slice(0,16).replace('T',' ')}} — {{modal.quote.end.slice(11,16)}}</p><p>美容师 {{modal.quote.staffName}} · 床位 {{modal.quote.bed}}</p><p>标价 ¥{{modal.quote.priceFen/100}} · {{modal.quote.plannedCard?'拟用已有次卡 1 次':'按次付费'}}</p><h2>预计另付 ¥{{modal.quote.extraFen/100}}</h2><p>预约不扣款、不扣次。确认时将重新核对档期和权益。</p><button :disabled="busy" @click="commit">明确确认预约</button><button class="secondary" :disabled="busy" @click="modal=null;confirmationKey='';error=''">返回核对</button></section></div>
 </div>
</template>

<style scoped>
.password-gate{min-height:100vh;padding:38px clamp(20px,6vw,100px);background:#f5f7fc}.password-gate>:first-child{margin-bottom:45px}
.human-sla-strip{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:14px 0 18px;padding:12px 15px;border:1px solid var(--elite-line,#e7e1e4);border-radius:12px;background:#fff;color:var(--color-muted);font-size:12px}.human-sla-strip strong{color:#923b51;font-size:13px}.human-sla-strip span{padding-left:12px;border-left:1px solid var(--elite-line,#e7e1e4)}
@media(max-width:760px){.human-sla-strip{align-items:flex-start;gap:8px}.human-sla-strip span{padding-left:0;border-left:0;width:100%}}
</style>
