<script setup lang="ts">
import {computed,nextTick,onMounted,onUnmounted,ref} from 'vue'
import PromoStudio from './PromoStudio.vue'
import AccountChecks from './AccountChecks.vue'
import ManualPublishing from './ManualPublishing.vue'
type Channel='xhs'|'wx'|'dy'
type Asset={id:string;name:string;kind:'image'|'video';mime:string;bytes:number;hash:string}
type Offer={id:string;storeName:string;name:string;minutes:number;priceFen:number}
type Work={id?:string;version:number;createdBy?:string;title:string;caption:string;channels:Channel[];assetIds:string[];assets:Asset[];destinations?:Record<string,string>;offer?:Offer}
type Job={id:string;version:number;createdAt:string;createdBy:string;mode:string;snapshot:{title:string;caption:string;assets:Asset[]};rows:Record<string,{state:string;detail:string;deliveryId?:string;version?:number;accountLabel?:string}>}
type Executor={id:string;name:string;version:number;enabled:boolean;online:boolean;expiresAt:string}
type Account={id:string;channel:Channel;label:string;executorId:string;version:number;enabled:boolean;status:string}
const props=defineProps<{token:string;actorId:string}>()
const emit=defineEmits<{busy:[value:boolean]}>()
const names:Record<string,string>={xhs:'小红书',wx:'视频号',dy:'抖音'}
const blank=():Work=>({version:0,title:'',caption:'',channels:['dy','wx'],assetIds:[],assets:[],destinations:{}})
const work=ref<Work>(blank()),works=ref<Work[]>([]),jobs=ref<Job[]>([]),capability=ref({canPublish:false})
const view=ref('studio'),error=ref(''),notice=ref(''),busy=ref(false),dirty=ref(false),review=ref<any>(null)
const previewUrls=ref<Record<string,string>>({})
const accounts=ref<Account[]>([]),executors=ref<Executor[]>([]),deliveryMode=ref('manual'),executorName=ref('本机素材核验端'),enrollment=ref<any>(null)
const accountForm=ref<any>({id:null,version:0,channel:'xhs',label:'',executorId:'',enabled:true})
const states:Record<string,string>={manual:'待人工发布',local:'本地演练完成',check:'待人工核实',queued:'等待执行端',running:'核验素材中',failed:'核验未完成',blocked:'已阻止',cancelled:'已停止'}
const accountStatus:Record<string,string>={unverified:'待平台核实',manually_checked:'账号已人工核实',name_reviewed:'显示名已人工核对'}
const preflight=ref<any>(null)
const canEdit=computed(()=>capability.value.canPublish&&(!work.value.createdBy||work.value.createdBy===props.actorId))
const studioBusy=ref(false)
const editor=ref<HTMLElement|null>(null)
function studioStatus(value:boolean){studioBusy.value=value;emit('busy',value||busy.value)}
const uploadInput=ref<HTMLInputElement|null>(null)
const controller=new AbortController()
let confirmationKey=''
async function request(path:string,body?:unknown,options?:RequestInit){
 const r=await fetch('/api/publishing'+path,{method:body===undefined?'GET':'POST',signal:controller.signal,...options,headers:{Authorization:'Bearer '+props.token,...(options?.headers||{}),...(body===undefined?{}:{'Content-Type':'application/json'})},body:body===undefined?options?.body:JSON.stringify(body)})
 if(!r.ok){const e=await r.json().catch(()=>({}));throw new Error(e.detail?.message||'操作未完成，请刷新或使用原请求重试')}
 return r.json()
}
async function action(fn:()=>Promise<void>){if(busy.value)return;busy.value=true;emit('busy',true);error.value='';notice.value='';try{await fn()}catch(e:any){if(e.name!=='AbortError')error.value=e.message}finally{busy.value=false;emit('busy',studioBusy.value)}}
async function refresh(){capability.value=await request('/capabilities');if(!capability.value.canPublish && view.value==='studio')view.value='compose';if(capability.value.canPublish)await request('/queue/reconcile',{});works.value=await request('/works');jobs.value=await request('/tasks');accounts.value=await request('/accounts');executors.value=await request('/executors')}
async function preview(asset:Asset){
 if(previewUrls.value[asset.id]||asset.kind==='video')return
 const r=await fetch('/api/publishing/assets/'+asset.id+'/content',{headers:{Authorization:'Bearer '+props.token},signal:controller.signal})
 if(!r.ok)throw new Error('素材预览未读取成功')
 previewUrls.value[asset.id]=URL.createObjectURL(await r.blob())
}
function changed(){dirty.value=true;review.value=null;preflight.value=null;confirmationKey=''}
function modeChanged(){if(deliveryMode.value!=='queued-local')work.value.destinations={};if(deliveryMode.value==='manual')work.value.channels=work.value.channels.filter(ch=>ch==='dy'||ch==='wx');changed()}
async function load(w:Work){await action(async()=>{preflight.value=null;work.value=await request('/works/'+w.id);work.value.destinations ||= {};deliveryMode.value=Object.keys(work.value.destinations).length?'queued-local':work.value.channels.every(ch=>ch==='dy'||ch==='wx')?'manual':'local';dirty.value=false;review.value=null;view.value='compose';for(const a of work.value.assets)await preview(a)})}
function startNew(){work.value=blank();deliveryMode.value='manual';review.value=null;preflight.value=null;dirty.value=false;confirmationKey='';notice.value='';error.value='';view.value='compose'}
async function importPromo(draft:{title:string;caption:string;channel:'dy'|'wx';file:File;offer:Offer}){
 if(!capability.value.canPublish || (dirty.value && !window.confirm('编辑页还有未保存的修改。放弃修改并用推广素材新建作品？')))return
 await action(async()=>{
  const asset:Asset=await request('/assets',undefined,{
   method:'POST',headers:{'X-Filename':encodeURIComponent(draft.file.name)},body:draft.file,
  })
  await preview(asset)
  startNew()
  work.value={...blank(),title:draft.title,caption:draft.caption,channels:[draft.channel],assets:[asset],assetIds:[asset.id],offer:draft.offer}
  changed()
  notice.value='素材已保存，文案可继续编辑。请核对作品和目标平台。'
  await nextTick()
  editor.value?.scrollIntoView({block:'start'})
 })
}
async function uploadFiles(event:Event){
 const files=Array.from((event.target as HTMLInputElement).files||[])
 await action(async()=>{
  for(const file of files){
   const asset:Asset=await request('/assets',undefined,{method:'POST',headers:{'X-Filename':encodeURIComponent(file.name)},body:file})
   if(!work.value.assetIds.includes(asset.id)){work.value.assetIds.push(asset.id);work.value.assets.push(asset)}
   await preview(asset);changed()
  }
  notice.value='素材已保存到服务端。请保存作品并核对。'
 });if(uploadInput.value)uploadInput.value.value=''
}
function removeAsset(id:string){work.value.assets=work.value.assets.filter(a=>a.id!==id);work.value.assetIds=work.value.assetIds.filter(a=>a!==id);changed()}
async function save(){
 const w=work.value
 const destinations=deliveryMode.value==='queued-local'?Object.fromEntries(Object.entries(w.destinations||{}).filter(([ch])=>w.channels.includes(ch as Channel))):{}
 work.value=await request('/works',{id:w.id||null,expectedVersion:w.version,title:w.title,caption:w.caption,assetIds:w.assetIds,channels:w.channels,destinations,offer:w.offer})
 dirty.value=false;review.value=null;confirmationKey='';await refresh()
}
async function saveClick(){await action(async()=>{await save();notice.value='作品已保存，版本 V'+work.value.version})}
async function openReview(){await action(async()=>{
 if(dirty.value||!work.value.id)await save()
 review.value=await request('/works/'+work.value.id+'/reviews',{version:work.value.version})
 confirmationKey=crypto.randomUUID()
})}
async function confirm(){await action(async()=>{
 const r=review.value
 const result:Job=await request('/tasks',{workId:r.work.id,version:r.work.version,reviewId:r.reviewId,key:confirmationKey,confirm:true,mode:deliveryMode.value})
 review.value=null;notice.value=(deliveryMode.value==='manual'?'人工交接资料已保存，可下载发布资料包：':deliveryMode.value==='queued-local'?'任务已排队，等待独立执行端核验素材：':'本地演练任务已保存：')+result.id+'。没有向任何平台提交。';view.value='records';await refresh()
})}
async function registerExecutor(){await action(async()=>{enrollment.value=await request('/executors',{name:executorName.value});await refresh()})}
async function toggleExecutor(e:Executor){await action(async()=>{await request('/executors/'+e.id,{version:e.version,enabled:!e.enabled});await refresh()})}
async function rotateExecutor(e:Executor){await action(async()=>{enrollment.value=await request('/executors/'+e.id+'/rotate',{version:e.version});await refresh()})}
async function saveAccount(){await action(async()=>{await request('/accounts',accountForm.value);accountForm.value={id:null,version:0,channel:'xhs',label:'',executorId:'',enabled:true};await refresh();notice.value='登记已保存，仍需在真实平台核实身份。'})}
function editAccount(a:Account){accountForm.value={id:a.id,version:a.version,channel:a.channel,label:a.label,executorId:a.executorId,enabled:a.enabled}}
async function resolveRow(row:any,actionName:string){await action(async()=>{await request('/deliveries/'+row.deliveryId+'/resolve',{version:row.version,action:actionName});await refresh()})}
async function inspectPreflight(){await action(async()=>{if(dirty.value||!work.value.id)await save();preflight.value=await request('/works/'+work.value.id+'/preflight',{version:work.value.version})})}
onMounted(()=>action(refresh))
onUnmounted(()=>{controller.abort();Object.values(previewUrls.value).forEach(URL.revokeObjectURL);emit('busy',false)})
</script>

<template>
 <section class="publishing">
  <header class="publish-head">
    <h1>做推广</h1>
    <div class="publish-commands">
      <button class="refresh" aria-label="刷新" title="刷新" :disabled="busy || studioBusy" @click="action(refresh)">
        <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2 6M20 5v6h-6"/></svg>
      </button>
      <button v-if="capability.canPublish" class="new-work" :disabled="busy || studioBusy" @click="startNew">＋ 新作品</button>
    </div>
  </header>
  <nav class="publish-tabs" aria-label="营销工作台" :inert="busy || studioBusy">
    <button v-if="capability.canPublish" :disabled="busy" :class="{active:view==='studio'}" @click="view='studio'">推广制作</button>
    <button :class="{active:view==='compose'}" @click="view='compose'">准备作品</button>
    <button :class="{active:view==='library'}" @click="view='library'">作品库 <span>{{works.length}}</span></button>
    <button :class="{active:view==='records'}" @click="view='records'">发布记录 <span>{{jobs.length}}</span></button>
    <button :class="{active:view==='accounts'}" @click="view='accounts'">账号与执行端</button>
  </nav>
  <p v-if="view!=='studio'" class="publishing-scope">本页的资料包由运营人员在对应平台上传。演练不会外发，授权账号的发布状态请在「平台分发」查看。</p>
  <p v-if="error" class="error" role="alert">{{error}}</p><p v-if="notice" class="publish-success" role="status">{{notice}}</p>
  <p v-if="!capability.canPublish" class="publish-mode">当前账号可查看本店作品和任务，没有制作或确认权限。</p>
  <PromoStudio v-if="capability.canPublish" v-show="view==='studio'" :key="actorId" :token="token" :disabled="busy" @busy="studioStatus" @edit="importPromo"/>
  <div ref="editor" v-if="view==='compose'" class="publish-grid">
   <article class="publish-card"><div class="publish-heading"><h2>作品与素材</h2><small>{{work.id?'V'+work.version:'新作品'}}{{dirty?' · 未保存修改':''}}</small></div>
    <p v-if="work.offer" class="publish-hint">{{work.offer.storeName}}　{{work.offer.name}}　{{work.offer.minutes}} 分钟　¥{{work.offer.priceFen/100}}。保存和确认时将核对在售资料。</p>
    <div class="asset-list"><div v-for="asset in work.assets" :key="asset.id" class="asset-row"><img v-if="previewUrls[asset.id]" :src="previewUrls[asset.id]" :alt="asset.name"><div v-else class="asset-icon">{{asset.kind==='video'?'视频':'图片'}}</div><div><b>{{asset.name}}</b><small>{{(asset.bytes/1024).toFixed(1)}} KB · 已保存</small></div><button v-if="canEdit" :disabled="busy" class="secondary" @click="removeAsset(asset.id)">移除</button></div><p v-if="!work.assets.length" class="empty-assets">选择本机成品图片或视频，文件将保存在本机发布服务。</p></div>
    <label class="publish-upload">上传成品图片或视频<input ref="uploadInput" :disabled="busy||!canEdit" type="file" multiple accept=".png,.jpg,.jpeg,.webp,.mp4,.mov,.webm" @change="uploadFiles"></label>
    <p class="publish-hint">一组图片或一个视频。图片最多9张、每张20 MB；视频单个1 GB。扩展名和实际文件格式都会检查。</p>
    <label>作品标题 <small>{{Array.from(work.title).length}}/20</small><input v-model="work.title" :disabled="busy||!canEdit" @input="changed" placeholder="例如：给自己一段护理时光"></label>
    <label>正文 <small>{{Array.from(work.caption).length}}/1000</small><textarea v-model="work.caption" :disabled="busy||!canEdit" @input="changed" rows="8" placeholder="介绍护理内容、门店特点及咨询方式"></textarea></label>
    <section v-if="preflight" class="publish-mode"><b>发布前检查</b><p v-for="c in preflight.checks">{{c.ok?'通过':'待处理'}} · {{c.name}}：{{c.detail}}</p><p>{{preflight.reason}}；当前不会公开发布。</p></section><div class="publish-actions"><button :disabled="busy||!canEdit" class="secondary" @click="saveClick">保存草稿</button><button :disabled="busy||!canEdit" class="secondary" @click="inspectPreflight">发布前检查</button><button :disabled="busy||!canEdit" @click="openReview">预览并核对 →</button></div>
   </article>
   <aside class="publish-side"><article class="publish-card"><h2>目标平台</h2><label>处理方式<select v-model="deliveryMode" :disabled="busy||!canEdit" @change="modeChanged"><option value="manual">人工发布交接（抖音、视频号）</option><option value="local">服务端本地核对</option><option value="queued-local">独立执行端队列演练</option></select></label><div v-for="(name,channel) in names" :key="channel" v-show="deliveryMode!=='manual'||channel!=='xhs'"><label class="publish-platform"><input type="checkbox" v-model="work.channels" :value="channel" :disabled="busy||!canEdit" @change="changed"><b>{{name}}</b><span>未连接真实账号</span></label><select v-if="deliveryMode==='queued-local'&&work.channels.includes(channel as Channel)" v-model="work.destinations![channel]" :disabled="busy||!canEdit" @change="changed"><option value="">选择本店登记账号</option><option v-for="a in accounts.filter(a=>a.channel===channel&&a.enabled)" :value="a.id">{{a.label}} · 待平台核实</option></select></div><p class="publish-hint">队列模式需要为每个平台选择登记账号。登记不等于平台登录验证，执行端只核验本地素材。</p></article><article class="publish-card"><h2>每一步都有依据</h2><p class="publish-hint">预览绑定作品版本和素材指纹。修改后需重新核对；已确认任务保留原始文件快照。</p><p class="publish-hint">重复提交同一请求会返回原任务。演练结果不代表任何平台已经接收或审核通过。</p></article></aside>
  </div>
  <section v-if="view==='library'" class="publish-library"><p v-if="!works.length">还没有作品，先准备一份成品。</p><article v-for="item in works" :key="item.id" class="publish-card"><small>V{{item.version}} · {{item.createdBy}}</small><h2>{{item.title||'未命名作品'}}</h2><p>{{item.caption.slice(0,100)}}</p><p class="publish-hint">{{item.assets.length}} 份素材 · {{item.channels.map(ch=>names[ch]).join('、')}}</p><button class="secondary" :disabled="busy" @click="load(item)">打开作品</button></article></section>
  <section v-if="view==='records'"><p v-if="!jobs.length">尚无发布任务。保存并核对作品后，可以进行本地演练。</p><article v-for="job in jobs" :key="job.id" class="publish-card publish-job"><div class="publish-heading"><div><small>{{new Date(job.createdAt).toLocaleString('zh-CN')}} · V{{job.version}} · {{job.createdBy}}</small><h2>{{job.snapshot.title}}</h2></div><span class="publish-local">{{job.mode==='manual'?'人工发布交接':job.mode==='queued-local'?'执行端队列演练':'本地演练'}}</span></div><div class="publish-results"><div v-for="(row,channel) in job.rows" :key="channel"><b>{{names[channel]}}</b><span>{{states[row.state]||row.state}}</span><small>{{row.accountLabel}}</small><p>{{row.detail}}</p><button v-if="capability.canPublish&&row.deliveryId&&['failed','cancelled'].includes(row.state)" class="secondary" :disabled="busy" @click="resolveRow(row,'retry')">重新排队</button><button v-if="capability.canPublish&&row.deliveryId&&['queued','blocked','check','failed'].includes(row.state)" class="secondary" :disabled="busy" @click="resolveRow(row,'cancel')">{{row.state==='check'?'核对后停止此项':'停止此项'}}</button></div></div><template v-if="job.mode==='manual'"><ManualPublishing v-for="(_,channel) in job.rows" :key="job.id+channel" :token="token" :job-id="job.id" :channel="String(channel)" :can-publish="capability.canPublish"/></template><details><summary>查看确认快照与任务编号</summary><p class="publish-caption">{{job.snapshot.caption}}</p><p>{{job.snapshot.assets.map(a=>a.name).join('、')}}</p><small>{{job.id}}</small></details></article></section>
  <section v-if="view==='accounts'" class="publish-grid"><article class="publish-card"><h2>本店平台账号登记</h2><p class="publish-hint">这些是人工登记，尚未在平台验证。相同真实账号的不同别名不会自动合并。</p><div v-for="a in accounts" class="asset-row"><div><b>{{names[a.channel]}} · {{a.label}}</b><small>{{a.enabled?'启用':'停用'}} · {{accountStatus[a.status]}} · V{{a.version}}</small></div><button v-if="capability.canPublish" class="secondary" :disabled="busy" @click="editAccount(a)">修改</button></div><template v-if="capability.canPublish"><label>平台<select v-model="accountForm.channel" :disabled="busy||!!accountForm.id"><option v-for="(name,ch) in names" :value="ch">{{name}}</option></select></label><label>登记名称<input v-model="accountForm.label" maxlength="80" placeholder="例如：湖滨店小红书"></label><label>处理执行端<select v-model="accountForm.executorId"><option value="">选择执行端</option><option v-for="e in executors.filter(e=>e.enabled)" :value="e.id">{{e.name}}</option></select></label><label class="publish-platform"><input type="checkbox" v-model="accountForm.enabled">启用此登记</label><button :disabled="busy" @click="saveAccount">保存账号登记</button></template></article><div><article class="publish-card"><h2>本机执行端</h2><p class="publish-hint">独立进程从队列领取任务并校验素材，不打开平台、不提交内容。凭据14天有效。</p><div v-for="e in executors" class="asset-row"><div><b>{{e.name}}</b><small>{{e.enabled?(e.online?'近期在线':'尚未连接或离线'):'已停用'}} · V{{e.version}}</small></div><button v-if="capability.canPublish" class="secondary" :disabled="busy" @click="toggleExecutor(e)">{{e.enabled?'停用':'启用'}}</button><button v-if="capability.canPublish" class="secondary" :disabled="busy" @click="rotateExecutor(e)">换凭据</button></div><template v-if="capability.canPublish"><label>执行端名称<input v-model="executorName" maxlength="60"></label><button :disabled="busy" @click="registerExecutor">登记新执行端</button></template></article><article v-if="enrollment" class="publish-card"><h2>请保存一次性凭据</h2><p class="publish-hint">此处只显示一次，关闭后无法查回。仅填入本机PUBLISHER_TOKEN环境变量，不发给他人或写入仓库。</p><textarea readonly :value="enrollment.token" aria-label="执行端一次性凭据"/><p class="publish-hint">激活Conda环境后运行：<code>python -m app.workers.publisher --once</code>。每次处理一个平台执行项。</p><button class="secondary" @click="enrollment=null">已保存，隐藏凭据</button></article></div></section>
  <AccountChecks v-if="view==='accounts'" :token="token" :can-publish="capability.canPublish" @changed="action(refresh)"/>
  <div v-if="review" class="overlay"><section role="dialog" aria-modal="true" aria-label="发布前核对" class="dialog publish-review"><h2>发布前核对</h2><p class="publish-mode">{{deliveryMode==='manual'?'人工发布交接 · 仅保存资料包，需自行在官方后台提交':'本地演练 · 不公开发布'}}</p><h3>{{review.work.title||'未填写标题'}}</h3><p class="publish-caption">{{review.work.caption}}</p><p>平台：{{review.work.channels.map((ch:string)=>names[ch]).join('、')||'未选择'}}</p><div v-if="deliveryMode==='queued-local'" class="publish-caption"><b>本次处理账号与执行端（均未验证平台登录）</b><p v-for="(route,ch) in review.work.routes">{{names[ch]}}：{{route.label}} · 账号 V{{route.accountVersion}}<br>执行端：{{route.executorName}} · V{{route.executorVersion}}</p></div><p>素材：{{review.work.assets.map((a:Asset)=>a.name).join('、')||'未上传'}}</p><p>版本 V{{review.work.version}} · 核对人 {{review.actor}}</p><p class="publish-hint">核对单10分钟内有效。{{review.warnings.join(' ')}}</p><ul v-if="review.problems.length" class="error"><li v-for="p in review.problems">{{p}}</li></ul><button :disabled="busy||!review.reviewId" @click="confirm">{{deliveryMode==='manual'?'明确确认并准备资料包':'明确确认并本地演练'}}</button><button :disabled="busy" class="secondary" @click="review=null">返回编辑</button><p v-if="error" class="error">{{error}}</p></section></div>
 </section>
</template>

<style scoped>
.publish-heading{display:flex;align-items:center;justify-content:space-between;gap:18px}.publish-heading h1{margin:10px 0}.publish-heading p,.publish-hint{color:var(--color-muted);font-size:13px;line-height:1.8}.eyebrow{color:#a94e69;font-size:13px;letter-spacing:2px}.publish-mode{padding:14px 18px;background:#fff2dc;border:1px solid #f0dfc6;border-radius:12px;font-size:13px;color:#887042}.publish-tabs{display:flex;gap:10px;border-bottom:1px solid #eadde3;margin:24px 0}.publish-tabs button{background:none;color:var(--color-muted);border-radius:0;border-bottom:2px solid transparent}.publish-tabs button.active{color:#a94e69;border-color:#a94e69}.publish-grid{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:22px}.publish-card{background:white;padding:25px;border:1px solid #eadfe3;border-radius:15px;margin-bottom:18px;min-width:0}.publish-card h2{font-size:18px;margin:0 0 18px}.publish-card label{font-size:13px}.publish-card label small{font-weight:400}.publish-side{min-width:0}.publish-platform{display:flex;gap:10px;align-items:center;padding:15px 0;border-bottom:1px solid #f1e8ec;margin:0}.publish-platform input{width:17px;accent-color:#a94e69}.publish-platform span{font-size:11px;color:var(--color-muted);margin-left:auto}.publish-upload{border:1px dashed #d8a9b9;background:#fef8fa;padding:16px;border-radius:10px;margin:18px 0}.publish-upload input{font-size:12px}.asset-row{display:flex;align-items:center;gap:12px;margin-bottom:10px;border:1px solid #eee5e9;padding:10px;border-radius:10px}.asset-row img,.asset-icon{width:60px;height:60px;object-fit:cover;border-radius:6px;background:#f5edf1;flex-shrink:0}.asset-icon{display:grid;place-items:center;font-size:12px}.asset-row div:not(.asset-icon){flex:1;min-width:0}.asset-row b{font-size:12px;overflow-wrap:anywhere}.asset-row small{display:block;margin-top:6px;font-size:11px}.asset-row button{padding:8px;font-size:12px}.empty-assets{padding:30px 10px;color:var(--color-muted);text-align:center;font-size:13px}.publish-actions{display:flex;gap:10px;justify-content:flex-end}.secondary{background:#f2e7ed;color:#995d74}.publish-success{background:#eaf5ed;padding:14px;border-radius:10px;color:#4c7758;overflow-wrap:anywhere}.publish-library{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}.publish-results{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:15px 0}.publish-results>div{border:1px solid #eadde3;border-radius:10px;padding:15px}.publish-results span{display:block;color:#3d6b4b;font-size:12px;margin-top:10px}.publish-results p{font-size:12px;color:var(--color-muted)}.publish-local{color:#4f815d;background:#edf6ed;border-radius:8px;padding:7px 10px;font-size:12px}.publish-job summary{cursor:pointer;color:var(--color-cta);font-size:13px}.publish-caption{white-space:pre-wrap;overflow-wrap:anywhere;background:#faf5f7;padding:15px;border-radius:10px;max-height:220px;overflow:auto}.publish-review{width:min(620px,94vw);max-width:620px;max-height:90vh;overflow:auto}.publish-review .error{font-size:13px}.publish-job small{overflow-wrap:anywhere}@media(max-width:1100px){.publish-grid{grid-template-columns:1fr}.publish-side{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.publish-results{grid-template-columns:1fr}}@media(max-width:650px){.publish-side,.publish-library{display:block}.publish-card{padding:17px}.publish-heading{align-items:flex-start}.publish-heading h1{font-size:24px}.publish-tabs{gap:0;overflow:auto}.publish-tabs button{font-size:12px;padding:12px}.publish-heading>button{font-size:12px;white-space:nowrap}}
.publish-tabs{flex-wrap:wrap;margin:16px 0}
.publish-tabs button{white-space:nowrap}
.publish-grid{scroll-margin-top:95px}
.publish-mode{color:#674f22;margin:12px 0}
@media(max-width:650px){.publish-tabs button{padding:10px 8px}.publish-actions{flex-wrap:wrap}}

.publishing{color:#231f22;--studio-berry:#923b51;--studio-rule:#e7e5e8}
.publish-head,.publish-commands{display:flex;align-items:center;justify-content:space-between;gap:10px}
.publish-head h1{font-size:clamp(24px,2vw,31px);font-weight:650;line-height:1.35;letter-spacing:-.3px}
.publish-commands button{height:39px;padding:0 15px;border-radius:10px;font-size:14px}
.publish-commands .refresh{background:transparent;color:#57525c;padding:0 9px}
.publish-commands .new-work{background:white;color:#362f35;border:1px solid #dedce0;box-shadow:0 1px 2px #261f2710}
.publishing .publish-tabs{margin:15px 0 22px;gap:clamp(17px,2.35vw,36px);flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;border-color:var(--studio-rule)}
.publish-tabs::-webkit-scrollbar{display:none}
.publishing .publish-tabs button{background:transparent;color:#67636c;font-weight:500;padding:11px 1px 14px;box-shadow:none;gap:6px;flex:none;font-size:14px}
.publishing .publish-tabs button.active{color:var(--studio-berry);font-weight:650;border-bottom-color:currentColor}
.publishing .publish-tabs button:hover{color:var(--studio-berry);transform:none}
.publishing .publish-tabs span{color:#68616a;background:#eceaee;font-size:12px;padding:1px 6px;border-radius:7px}
.publishing-scope{font-size:13px;color:#625d64;margin-bottom:16px}
.publishing .publish-card{border-color:var(--studio-rule);border-radius:16px}
.publishing .publish-hint{line-height:1.7;margin:10px 0 14px;color:#68646a}
.publishing .publish-grid .publish-card h2{color:#241f22}
.publishing .publish-actions button,.publishing .publish-review button{border-radius:10px;background:var(--studio-berry);background-image:none;box-shadow:none}
.publishing .publish-actions .secondary,.publishing .publish-review .secondary{background:#f6f3f5;color:#5a4551}
.publishing .publish-mode{background:#f5f1f3;color:#54494e;border:0}
.publishing .publish-success{margin-bottom:12px}
@media(max-width:650px){
  .publishing .publish-tabs{margin:9px -1px 15px;gap:17px}
  .publishing .publish-tabs button{font-size:13px;padding:10px 0}
  .publish-commands button{height:36px;padding:0 12px;font-size:13px}
  .publish-commands .refresh{padding:0 6px}
  .publish-commands{gap:6px}
}
@media(max-width:450px){
  .publishing .publish-tabs{gap:8px;justify-content:space-between}
  .publishing .publish-tabs button span{display:none}
}
@media(max-width:355px){
  .publishing .publish-tabs button{font-size:12px}
  .publishing .publish-tabs{gap:5px}
}
</style>
