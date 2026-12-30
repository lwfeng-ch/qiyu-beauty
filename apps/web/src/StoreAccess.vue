<script setup lang="ts">
import {ref,onMounted,onUnmounted} from 'vue'
const props=defineProps<{token:string;actorId:string}>()
const data=ref<any>(null),person=ref<any>(null),allowed=ref(false),reason=ref(''),review=ref<any>(null),busy=ref(false),error=ref(''),notice=ref('')
let active=true,key=''
const controller=new AbortController()
onUnmounted(()=>{active=false;controller.abort()})
async function api(path:string,body?:unknown){const r=await fetch('/api'+path,{method:body?'POST':'GET',signal:controller.signal,headers:{'Content-Type':'application/json',Authorization:'Bearer '+props.token},body:body?JSON.stringify(body):undefined});const result=await r.json();if(!r.ok)throw new Error(result.detail?.message||'权限操作未完成');return result}
async function act(fn:()=>Promise<void>){busy.value=true;error.value='';try{await fn()}catch(e:any){if(active&&e.name!=='AbortError')error.value=e.message}finally{if(active)busy.value=false}}
async function load(){const result=await api('/store-access');if(active)data.value=result}
function begin(p:any){person.value=p;allowed.value=!p.canBook;reason.value='';review.value=null;notice.value=''}
function prepare(){return act(async()=>{const result=await api('/store-access/'+person.value.id+'/reviews',{version:person.value.version,canBook:allowed.value,reason:reason.value});if(active){review.value=result;key=crypto.randomUUID()}})}
function confirm(){return act(async()=>{await api('/store-access/reviews/'+review.value.id+'/confirm',{requestKey:key});if(active){person.value=null;review.value=null;notice.value='权限已更新，后续业务提交将按最新权限校验。';await load()}})}
onMounted(()=>act(load))
</script>
<template>
 <section class="access-page"><div class="page-heading"><span class="eyebrow">权责清晰，协作安心</span><h1>人员权限</h1><p>管理本店其他管理人员的代约、服务处理与护理记录写入权限。</p></div>
  <p v-if="error" role="alert" class="error">{{error}}</p><p v-if="notice" role="status" class="result-note">{{notice}}</p>
  <div v-if="data" class="panel"><div class="access-title"><h2>{{data.canManage?'本店管理人员':'我的权限'}}</h2><button class="text-button" :disabled="busy" @click="act(load)">刷新权限</button></div><p v-if="!data.canManage" class="subtle">当前身份没有授权管理权限。</p>
   <div v-for="p in data.people" :key="p.id" class="access-row"><div><b>{{p.name}}</b><small>{{p.id}} · V{{p.version}}</small></div><span class="status-tag">{{p.canBook?'可代约及处理服务':'只读'}}</span><span v-if="p.isAccessAdmin" class="subtle">授权管理员</span><button v-else-if="data.canManage&&p.id!==actorId" class="secondary" :disabled="busy" @click="begin(p)">调整权限</button></div>
   <p class="subtle">此处不更改账号角色、授权管理员资格或营销发布权限。</p>
  </div>
  <div v-if="person" class="overlay"><section class="dialog" role="dialog" aria-modal="true" aria-label="人员权限核对"><h2>{{review?'请核对权限调整':'调整人员权限'}}</h2><p>{{person.name}} · {{person.id}}</p>
   <template v-if="!review"><label class="access-toggle"><input v-model="allowed" type="checkbox" :disabled="busy">允许代约、服务处理和护理记录写入</label><label>调整原因<textarea v-model="reason" maxlength="500" :disabled="busy"></textarea></label><button :disabled="busy||!reason.trim()||allowed===person.canBook" @click="prepare">生成权限核对单</button></template>
   <template v-else><p>{{review.before.canBook?'可处理服务':'只读'}} → {{review.after.canBook?'可处理服务':'只读'}}</p><p>原因：{{review.reason}}</p><button :disabled="busy" @click="confirm">明确确认权限调整</button><button class="secondary" :disabled="busy" @click="review=null">返回修改</button></template>
   <button class="secondary" :disabled="busy" @click="person=null;review=null">取消</button><p v-if="error" class="error">{{error}}</p>
  </section></div>
 </section>
</template>
<style scoped>
.access-title{display:flex;align-items:center;justify-content:space-between;margin-bottom:20px}.access-row{display:flex;align-items:center;gap:20px;padding:18px 0;border-top:1px solid #edf0f6}.access-row>div{flex:1}.access-row small{display:block;font-size:11px;margin-top:5px}.access-row b{font-size:14px}.access-toggle{display:flex;align-items:center;gap:9px;margin-top:22px}.access-toggle input{width:16px}@media(max-width:600px){.access-row{gap:12px;flex-wrap:wrap}.access-row>div{flex-basis:45%}}
</style>
