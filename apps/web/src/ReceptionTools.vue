<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api } from './api'
type Agent = { id:string; name:string; roleCode:string; canReply:boolean }
type Ticket = { id:string; version:number; ownerId:string|null; ownerName:string|null; overdue:boolean; customerName:string }
const props=defineProps<{token:string; admin:boolean; actor:string; reply:boolean; thread?:Ticket}>()
const emit=defineEmits<{updated:[closed:boolean]}>()
const agents=ref<Agent[]>([]), to=ref(''), note=ref(''), error=ref(''), busy=ref(false)
const receivers=computed(()=>agents.value.filter(x=>x.canReply&&x.id!==props.thread?.ownerId))
const canManage=computed(()=>props.admin||props.thread?.ownerId===props.actor)
watch(()=>props.thread?.id,()=>{to.value='';note.value='';error.value=''})
async function reload(){agents.value=await api(props.token,'/reception/staff')}
async function run(fn:()=>Promise<void>){
 if(busy.value)return
 busy.value=true;error.value=''
 try{await fn()}catch(e){error.value=e instanceof Error?e.message:'请刷新后重试'}
 finally{busy.value=false}
}
function assign(action:'claim'|'transfer'|'close'){
 const thread=props.thread
 if(!thread)return
 const message=action==='close'?'确认发送结案说明并结束人工接待？':action==='transfer'?'确认转派给 '+receivers.value.find(p=>p.id===to.value)?.name+' ？':'确认接手这次咨询？'
 if(!window.confirm(message))return
 void run(async()=>{
  await api(props.token,'/handoffs/'+thread.id+'/assign',{action,expectedOwner:thread.ownerId??null,confirmed:true,version:thread.version,
    target:action==='transfer'?to.value:null,note:action==='close'?note.value:''})
  emit('updated',action==='close');note.value='';to.value=''
 })
}
function delegate(p:Agent){
 if(!window.confirm('确认'+(p.canReply?'撤回':'授予')+p.name+'的接待回复权限？收银和代约权限保持不变。'))return
 void run(async()=>{
  await api(props.token,'/reception/staff/'+p.id,{confirmed:true,enabled:!p.canReply})
  await reload()
  emit('updated',false)
 })
}
onMounted(()=>run(reload))
</script>
<template>
<div class="reception-tools">
 <details v-if="admin"><summary>安排值班前台</summary>
   <p>仅调整人工回复权限。正在值班的同事可刷新页面读取新权限。</p>
   <div v-for="p in agents.filter(agent=>agent.roleCode==='front_desk')" :key="p.id" class="tool-row">
    <b>{{p.name}}</b><span>{{p.canReply?'可接待并回复':'仅查看'}}</span>
    <button class="secondary" :disabled="busy" @click="delegate(p)">{{p.canReply?'撤回回复权':'允许回复'}}</button>
   </div>
 </details>
 <p v-if="error" class="error" role="alert">{{error}}</p>
 <template v-if="thread">
  <div class="tool-row">
   <b>{{thread.customerName}}</b><span>{{thread.ownerName?'由'+thread.ownerName+'接待':'等待认领'}}</span>
   <span v-if="thread.overdue" class="late">超过 3 分钟未回复</span>
   <button v-if="reply&&!thread.ownerId" :disabled="busy" @click="assign('claim')">我来接待</button>
  </div>
  <div v-if="reply&&canManage" class="tool-row">
    <template v-if="receivers.length">
      <select v-model="to" aria-label="转派给"><option value="">选择接待人</option><option v-for="p in receivers" :key="p.id" :value="p.id">{{p.name}}</option></select>
      <button class="secondary" :disabled="!to||busy" @click="assign('transfer')">转派</button>
    </template>
    <details><summary>结束接待</summary><label>结案说明（顾客可见）<input v-model.trim="note" maxlength="280"></label>
    <button :disabled="busy||!note" @click="assign('close')">确认结案</button></details>
  </div>
 </template>
</div>
</template>
<style scoped>
.reception-tools{display:grid;gap:12px;margin-bottom:12px}
.tool-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap;color:#594955;font-size:14px}
.tool-row b{font-size:16px}.tool-row select{max-width:180px;padding:8px}.tool-row button{font-size:13px;padding:8px 13px}
.reception-tools details{padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:#fbf9fa;font-size:13px;max-width:100%}
.reception-tools details[open]{flex-basis:100%}
.reception-tools summary{cursor:pointer;color:#80304b;font-weight:600}
details[open] summary{margin-bottom:10px}.reception-tools p{font-size:13px;margin:8px 0}.late{color:#a74136}
</style>
