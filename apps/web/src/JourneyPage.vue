<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { api, fen, newKey } from './api'
import UiIcon from './UiIcon.vue'
import WalkinQueue from './WalkinQueue.vue'
import AttributionPanel from './AttributionPanel.vue'

const props = defineProps<{ token: string; canPublish: boolean; mode: 'campaigns' | 'mine' | 'visits' }>()
const emit = defineEmits<{
  rebook:[service:string, appointment:string]
  go:[tab:string]
  book:[item:{customer:string;service:string;queueId:string}]
}>()
const working = ref(false), error=ref(''), notice=ref('')
const data=ref<any>(null)
const recallCandidates=ref<any[]>([])
const recallDrafted=ref<Record<string, boolean>>({})
const form=ref({service:'',name:'',channel:'store',versionLabel:'首版',days:30})
const cost=ref('0'), contact=ref('service'), target=ref<any>()
const comment=ref(''), rating=ref(5)
const exception=ref('absent'), reason=ref(''), summary=ref(''), aftercare=ref(''), actualStart=ref(''),actualEnd=ref('')
const channelNames = {store:'店内展示',dy:'抖音',wx:'视频号',xhs:'小红书',moment:'朋友圈'}
const costValid = computed(()=>/^\d{1,7}(\.\d{1,2})?$/.test(cost.value))
const config = {
  mine: ['我的护理','查看下一次安排、评价已完成服务，或再约一次。'],
  visits: ['到店处理','逾期预约由店长核实，未到与补录分开留痕。'],
  campaigns:['获客追踪','每个门店、渠道、项目和作品版本使用独立的来源链接。'],
}
async function read() {
  data.value=await api(props.token,props.mode==='visits'?'/visit-desk':'/journey/'+props.mode)
  if (props.mode==='mine') contact.value=data.value.denied?'deny':data.value.allowMarketing?'allow':'service'
  if (props.mode==='campaigns'&&!form.value.service) form.value.service=Object.keys(data.value.services)[0]||''
  if (props.mode==='campaigns') {
    const recall=await api(props.token,'/retention/recall-candidates').catch(()=>({items:[]}))
    recallCandidates.value=recall.items||[]
  }
}
async function run(fn:()=>Promise<void>) {
  if(working.value)return
  error.value=notice.value=''
  working.value=true
  try { await fn() } catch(e){ error.value=e instanceof Error?e.message:'请刷新后重试' }
  finally { working.value=false }
}
function refresh(){void run(read)}
function save(prompt:string,url:string,payload:Record<string,unknown>,done:string,after?:()=>void) {
  if(!window.confirm(prompt))return
  void run(async()=>{
    await api(props.token,url,{...payload,confirmed:true})
    notice.value=done
    target.value=null
    await read()
    after?.()
  })
}
function campaignUrl(item:any) {
  const u=new URL(location.pathname,location.origin)
  u.searchParams.set('shop',data.value.shop)
  u.searchParams.set('service',item.service)
  u.searchParams.set('src',item.id)
  return u.href
}
function copy(item:any) {
  void run(async()=>{
    await navigator.clipboard.writeText(campaignUrl(item))
    notice.value='已复制入口。仅在允许的渠道使用，当前本机地址不对外开放。'
  })
}
function create() {
  if(!costValid.value||!form.value.service)return
  const item={...form.value,costFen:Math.round(Number(cost.value)*100),key:newKey('source')}
  save('核对项目、渠道及成本后生成独立链接？不会自动发布。','/journey/campaigns',item,'活动已创建，可复制入口。')
}
function draftRecall(item:any) {
  if (recallDrafted.value[item.customer]) return
  save('确认生成「'+item.name+'」的站内复约草稿？不会自动外发。',
       '/retention/recall-draft/'+item.customer,
       {note:'由门店经营台生成，发送前请再次核对联系许可。'},
       '复约草稿已生成。',
       ()=>{ recallDrafted.value={...recallDrafted.value,[item.customer]:true} })
}
function open(item:any){
  target.value=item
  exception.value=item.ended?'absent':'late'
  reason.value=comment.value=summary.value=aftercare.value=''
  actualStart.value=item.start.slice(0,16)
  actualEnd.value=(item.end||'').slice(0,16)
  rating.value=5
}
function resolve(){
  const item=target.value
  const itemLabel=exception.value==='late'?'登记迟到并到店':exception.value==='backfill'?'补录已完成的服务并发布公开摘要':'标记未到店并释放档期'
  const details = exception.value==='backfill'?{actualStart:actualStart.value+':00+08:00',actualEnd:actualEnd.value+':00+08:00',summary:summary.value,aftercare:aftercare.value}:{}
  save('确认给'+item.customerName+'的'+item.serviceName+itemLabel+'？不会扣款或扣次。','/visit-desk/'+item.id,
      {action:exception.value,reason:reason.value,version:item.appointmentVersion,...details},'处理结果已记入服务记录。')
}
onMounted(refresh)
</script>
<template>
 <section class="journey">
  <header class="j-title"><div><h1>{{config[mode][0]}}</h1><p>{{config[mode][1]}}</p></div>
   <button class="secondary" :disabled="working" @click="refresh">刷新</button>
  </header>
  <p v-if="error" class="error" role="alert">{{error}}</p>
  <p v-if="notice" role="status" class="result-note">{{notice}}</p>
  <p v-if="working&&!data" role="status">正在读取门店记录…</p>
  <template v-if="data && mode==='mine'">
   <div class="j-banner">
    <span>下次到店</span>
    <h2 v-if="data.upcoming.length">{{data.upcoming[0].start.slice(0,16).replace('T',' ')}}　{{data.upcoming[0].name}}</h2>
    <h2 v-else>暂时没有预约</h2>
    <button @click="emit('go',data.upcoming.length?'预约日历':'工作台')">{{data.upcoming.length?'查看我的预约':'选一项护理'}} <UiIcon name="arrow"/></button>
   </div>
   <article class="panel">
    <h2>做过的护理</h2><p v-if="!data.items.length">完成护理后，可在这里评价和再次预约。</p>
    <div v-for="item in data.items" :key="item.id" class="j-item">
     <div class="j-flex"><div><b>{{item.name}}</b><p>{{item.start}}　{{item.staff}} {{item.repeat?'　复约':''}}</p></div>
     <div class="j-row"><button v-if="!item.feedback" class="secondary" @click="open(item)">评价服务</button>
       <button @click="emit('rebook',item.service,item.id)">再约同项目</button></div></div>
     <p v-if="item.feedback">{{item.feedback.rating}} 分　{{item.feedback.comment}}</p>
     <form v-if="target?.id===item.id" @submit.prevent="save('确认将本次评价提交给门店？','/journey/feedback/'+item.id,{rating,comment},'感谢反馈。')">
       <label>本次体验评分<select v-model.number="rating"><option v-for="i in 5" :key="i" :value="i">{{i}} 分</option></select></label>
       <label>给店长的反馈<input maxlength="260" v-model.trim="comment" placeholder="可选，请不要填写隐私信息"></label>
       <button :disabled="working">确认提交评价</button><button type="button" class="secondary" @click="target=null">取消</button>
     </form>
    </div>
   </article>
   <article class="panel"><h2>联系偏好</h2>
    <form class="j-flex" @submit.prevent="save('确认更新本人的门店联系偏好？','/journey/contact',{choice:contact},'联系偏好已更新。')">
      <select aria-label="联系偏好" v-model="contact"><option value="service">仅必要服务联系</option><option value="allow">同意门店营销联系</option><option value="deny">拒绝门店随访及营销联系</option></select>
      <button :disabled="working">保存偏好</button>
    </form>
   </article>
  </template>
  <template v-if="data && mode==='campaigns'">
   <div class="j-banner"><span>统计范围　当前门店全部有效历史记录</span><h2>已建立 {{data.items.length}} 个活动　来源不明 {{data.unknown}} 笔预约</h2>
     <p>按最终确认的入口归属。有效预约排除已取消，改期沿用原编号。新客按本店首次实际到店计算，净收只统计关联订单。</p></div>
   <form class="panel" v-if="canPublish&&data.shop" @submit.prevent="create">
     <h2>创建项目入口</h2>
     <div class="j-fields"><label>活动名称<input v-model.trim="form.name" required maxlength="60" placeholder="例如 周五晚间护理"></label>
       <label>项目<select v-model="form.service" required><option v-for="(title,key) of data.services" :key="key" :value="key">{{title}}</option></select></label>
       <label>渠道<select v-model="form.channel"><option v-for="(title,key) in channelNames" :key="key" :value="key">{{title}}</option></select></label>
       <label>作品版本<input required maxlength="60" v-model.trim="form.versionLabel"></label>
       <label>成本（元）<input type="text" inputmode="decimal" v-model="cost" required></label>
       <label>有效天数<input type="number" min="1" max="365" step="1" v-model.number="form.days" required></label></div>
     <button :disabled="working||!form.name||!form.service||!costValid">核对并生成链接</button>
   </form>
   <p v-else-if="canPublish" class="panel">请先在「项目资料」打开本店顾客入口。</p>
   <article v-for="c in data.items" :key="c.id" class="panel">
    <div class="j-flex"><div><h2>{{c.name}}　{{c.channel}}</h2><p>{{c.serviceName}}　{{c.versionLabel}}　成本 ¥{{fen(c.costFen)}}　{{c.status==='active'?'有效至 '+c.until:c.status==='stopped'?'已停用':'已过期或已下架'}}</p></div>
     <div v-if="canPublish&&c.status==='active'" class="j-row">
      <button @click="copy(c)" :disabled="working">复制入口</button>
      <button class="secondary" :disabled="working" @click="save('确认停用该来源？既有统计仍保留。','/journey/campaigns/'+c.id+'/stop',{},'已停用')">停用</button></div></div>
    <div class="j-facts"><div v-for="(value,label) of {'有效预约':c.scheduled,'到店':c.arrived,'新客':c.new,'无关联订单':c.unmatched,'净收':'¥'+fen(c.netFen),'每位新客成本':c.costPerNewFen==null?'—':'¥'+fen(c.costPerNewFen)}" :key="label"><small>{{label}}</small><b>{{value}}</b></div></div>
    <input v-if="canPublish&&c.status==='active'" readonly aria-label="活动入口" :value="campaignUrl(c)" @focus="($event.target as HTMLInputElement).select()">
   </article>
   <AttributionPanel v-if="canPublish" :token="token" />
   <article v-if="canPublish&&recallCandidates.length" class="panel recall-panel">
    <div class="j-flex"><div><h2>AI 复约候选</h2><p>仅展示已完成服务且允许营销联系的顾客。生成的是站内草稿，不会自动发送。</p></div><span class="status-tag">{{recallCandidates.length}} 位</span></div>
    <div v-for="item in recallCandidates" :key="item.customer" class="j-item">
     <div class="j-flex"><div><b>{{item.name}} · {{item.serviceName}}</b><p>{{item.completedAt.slice(0,16).replace('T',' ')}}　建议 {{item.dueDate}} 复约</p><div class="recall-badges"><span class="status-tag">已完成服务</span><span class="status-tag recall-allowed">允许营销联系</span><span class="status-tag">站内草稿</span></div></div><button :disabled="working||recallDrafted[item.customer]" @click="draftRecall(item)">{{recallDrafted[item.customer]?'已生成草稿':'生成草稿'}}</button></div>
    </div>
   </article>
  </template>
  <template v-if="data && mode==='visits'">
    <WalkinQueue :token="token" @book="emit('book',$event)"/>
    <div class="panel">
     <h2>已到开始时间，尚未到店登记</h2>
     <p v-if="!data.length">没有待核验的预约。</p>
     <div v-for="a in data" :key="a.id" class="j-item">
      <div class="j-flex"><div><b>{{a.customerName}}　{{a.serviceName}}</b><p>{{a.start.slice(0,16).replace('T',' ')}} – {{a.end.slice(11,16)}}　{{a.staffName}}</p></div>
       <button class="secondary" @click="open(a)">核实情况</button></div>
      <form v-if="target?.id===a.id" @submit.prevent="resolve">
       <label>处理方式<select v-model="exception"><option v-if="!a.ended" value="late">迟到，登记已到店</option><option v-if="a.ended" value="absent">确认未到，不扣款不扣次</option><option v-if="a.ended" value="backfill">服务已完成，补录真实服务记录</option></select></label>
       <template v-if="exception==='backfill'"><div class="j-fields">
        <label>实际开始<input type="datetime-local" v-model="actualStart" required></label><label>实际结束<input type="datetime-local" v-model="actualEnd" required></label></div>
        <label>公开护理摘要<input required maxlength="500" v-model.trim="summary"></label><label>公开护理建议<input maxlength="500" v-model.trim="aftercare"></label>
       </template>
       <label>处理依据<input v-model.trim="reason" maxlength="220" required placeholder="仅记录真实原因，补录须在原预约时段内"></label>
       <button :disabled="working||!reason">核对后处理</button><button type="button" class="secondary" @click="target=null">取消</button>
      </form>
     </div>
    </div>
  </template>
 </section>
</template>
<style scoped>
.journey{display:grid;gap:20px;min-width:0}
.journey>*{min-width:0}
.j-title,.j-flex,.j-row{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.j-title,.j-flex{justify-content:space-between}
.journey h2{font-size:18px}.journey b{font-size:15px}.journey p{color:var(--color-muted);font-size:14px;margin-top:5px;overflow-wrap:anywhere}
.j-banner{background:linear-gradient(103deg,#322430,#633246);color:white;padding:25px;border-radius:18px;display:grid;gap:10px;justify-items:start}
.j-banner span,.j-banner p{color:#f3e6ee;font-size:14px}.j-banner h2{font-size:clamp(19px,2vw,25px);color:white}
.j-banner button{color:#653949;background:#fff;border-radius:10px}
.j-item{padding:18px 0;border-bottom:1px solid var(--border)}
.j-item:last-child{padding-bottom:0;border-bottom:0}
.j-fields,.j-facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:13px;margin:18px 0}
.j-fields label{margin:0}.j-flex select{flex:1;min-width:min(100%,210px)}
.j-facts{grid-template-columns:repeat(6,minmax(0,1fr));gap:14px;background:#f7f7f9;padding:16px;border-radius:10px}
.j-facts b{display:block;overflow-wrap:anywhere;font-size:19px}
.journey form:not(.panel){margin-top:16px}.journey form button+button{margin-left:10px}
@media(max-width:760px){.j-facts{grid-template-columns:repeat(2,minmax(0,1fr))}.journey .panel{padding:16px}.journey{gap:14px}}
.recall-badges{display:flex;gap:6px;flex-wrap:wrap;margin-top:9px}.recall-badges .status-tag{font-size:11px;padding:3px 7px}.recall-allowed{background:#edf7f1;color:#2d6e58}
</style>
