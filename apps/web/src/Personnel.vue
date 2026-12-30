<script setup lang="ts">
import {ref,onMounted,onUnmounted} from 'vue'
const props=defineProps<{token:string;actorId:string}>()
const people=ref<any[]>([]),action=ref(''),person=ref<any>(null),review=ref<any>(null),busy=ref(false),error=ref(''),notice=ref('')
const username=ref(''),name=ref(''),role=ref('staff'),password=ref(''),reason=ref('')
const labels:Record<string,string>={create:'新增人员账号',open:'开通已有人员账号',enable:'启用人员',disable:'停用人员',reset:'重置密码'}
let active=true,key=''
const controller=new AbortController()
onUnmounted(()=>{active=false;controller.abort();password.value=''})
async function api(path:string,body?:unknown){const r=await fetch('/api'+path,{method:body?'POST':'GET',signal:controller.signal,headers:{'Content-Type':'application/json',Authorization:'Bearer '+props.token},body:body?JSON.stringify(body):undefined});const d=await r.json();if(!r.ok)throw new Error(d.detail?.message||'人员操作未完成');return d}
async function act(fn:()=>Promise<void>){if(busy.value)return;busy.value=true;error.value='';try{await fn()}catch(e:any){if(active&&e.name!=='AbortError')error.value=e.message}finally{if(active)busy.value=false}}
async function load(){const d=await api('/personnel');if(active)people.value=d.people}
function begin(kind:string,p:any=null){action.value=kind;person.value=p;review.value=null;username.value='';name.value='';role.value='staff';password.value='';reason.value='';error.value='';notice.value='';key=''}
function close(){action.value='';person.value=null;review.value=null;password.value='';key=''}
function prepare(){return act(async()=>{const body:any={kind:action.value,reason:reason.value};if(person.value)body.version=person.value.version;if(action.value==='create'){body.username=username.value;body.name=name.value;body.role=role.value}if(action.value==='open')body.username=username.value;if(['create','open','reset'].includes(action.value))body.password=password.value;const d=await api(person.value?'/personnel/'+person.value.id+'/reviews':'/personnel/reviews',body);password.value='';if(active){review.value=d;key=crypto.randomUUID()}})}
function confirm(){return act(async()=>{await api('/personnel/reviews/'+review.value.id+'/confirm',{requestKey:key});if(active){notice.value=labels[action.value]+'已完成';close();await load()}})}
onMounted(()=>act(load))
</script>
<template>
 <section><div class="page-heading"><span class="eyebrow">让每一位伙伴，各司其职</span><h1>人员管理</h1><p>管理本店人员账号与启停状态。业务权限在「人员权限」中单独设置。</p></div><p v-if="error" role="alert" class="error">{{error}}</p><p v-if="notice" role="status" class="result-note">{{notice}}</p>
  <div class="panel"><div class="personnel-toolbar"><h2>本店伙伴 <small>{{people.length}} 位</small></h2><button :disabled="busy" @click="begin('create')">新增人员账号</button></div>
   <div v-for="p in people" :key="p.id" class="personnel-row"><div class="personnel-name"><b>{{p.name}}</b><small>{{p.username||'尚未开通密码账号'}} · {{p.role==='manager'?'管理人员':'美容师'}}</small></div><span class="status-tag" :class="{inactive:!p.active}">{{p.active?'在用':'已停用'}}</span><span v-if="p.mustChangePassword" class="subtle">待改密</span><div v-if="!p.isAccessAdmin&&p.id!==actorId" class="personnel-actions"><button class="secondary" :disabled="busy" @click="begin(p.active?'disable':'enable',p)">{{p.active?'停用':'启用'}}</button><button v-if="!p.username" class="secondary" :disabled="busy" @click="begin('open',p)">开通账号</button><button v-if="p.username" class="secondary" :disabled="busy" @click="begin('reset',p)">重置密码</button></div><span v-else class="subtle">授权管理员</span></div>
   <p class="subtle">停用或重置密码会使旧会话失效，历史业务记录保留。新账号默认没有代约及服务处理权限。</p>
  </div>
  <div v-if="action" class="overlay"><section class="dialog" role="dialog" aria-modal="true" :aria-label="labels[action]+'核对'"><h2>{{review?'请核对本次操作':labels[action]}}</h2>
   <form v-if="!review" @submit.prevent="prepare"><template v-if="action==='create'"><label>姓名<input v-model="name" required maxlength="60" :disabled="busy"></label><label>登录账号<input v-model="username" required minlength="3" maxlength="64" pattern="[a-zA-Z][a-zA-Z0-9._-]{2,63}" autocomplete="off" :disabled="busy"></label><label>岗位<select v-model="role" :disabled="busy"><option value="staff">美容师</option><option value="manager">管理人员</option></select></label></template><p v-else>{{person.name}} · {{person.username||person.id}}</p><label v-if="action==='open'">登录账号<input v-model="username" required minlength="3" maxlength="64" pattern="[a-zA-Z][a-zA-Z0-9._-]{2,63}" autocomplete="off" :disabled="busy"></label><label v-if="action==='create'||action==='open'||action==='reset'">临时密码<input v-model="password" required type="password" minlength="12" maxlength="128" autocomplete="new-password" :disabled="busy"></label><p v-if="action==='create'||action==='open'||action==='reset'" class="subtle">请通过店内授权渠道交给本人，首次登录必须改密；核对单不展示密码。</p><label>操作原因<textarea v-model="reason" required maxlength="300" :disabled="busy"></textarea></label><button :disabled="busy">生成核对单</button></form>
   <template v-else><p>{{labels[action]}}：{{review.person.name||person?.name}} · {{review.person.username||person?.username||person?.id}}</p><p v-if="action==='create'">岗位：{{role==='staff'?'美容师':'管理人员'}}；业务权限默认关闭。</p><p v-if="action==='disable'||action==='reset'">确认后，该人员现有登录会话将失效。</p><p>原因：{{review.reason}}</p><button :disabled="busy" @click="confirm">明确确认{{labels[action]}}</button></template><button class="secondary" :disabled="busy" @click="close">取消</button><p v-if="error" role="alert" class="error">{{error}}</p>
  </section></div>
 </section>
</template>
<style scoped>
.personnel-toolbar{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:16px}.personnel-toolbar h2{margin:0}.personnel-toolbar small{font-size:13px;color:var(--color-muted);font-weight:400}.personnel-row{display:flex;align-items:center;gap:16px;padding:20px 0;border-top:1px solid #edf0f6}.personnel-name{flex:1}.personnel-name small{display:block;margin-top:6px;color:var(--color-muted);font-size:12px}.personnel-actions{display:flex;gap:8px}.inactive{background:#f1f2f4;color:#6a7381}.dialog label{margin:16px 0}.dialog>button{margin-top:12px}@media(max-width:600px){.personnel-row{flex-wrap:wrap;gap:12px}.personnel-name{min-width:55%}.personnel-actions{width:100%}.personnel-toolbar{align-items:flex-start}.personnel-toolbar h2{font-size:18px}}
</style>
