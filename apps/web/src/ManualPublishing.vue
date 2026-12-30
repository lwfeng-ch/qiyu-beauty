<script setup lang="ts">
import {onMounted,onUnmounted,ref} from 'vue'
type Receipt={id:string;revision:number;state:'submitted'|'failed';url:string;note:string;reportedBy:string;reportedAt:string;source:string;platformVerified:boolean}
const props=defineProps<{token:string;jobId:string;channel:string;canPublish:boolean}>()
const entries=ref<Receipt[]>([]),busy=ref(false),error=ref(''),notice=ref('')
const state=ref('submitted'),url=ref(''),note=ref(''),confirmed=ref(false)
const abort=new AbortController()
let key=crypto.randomUUID()
const platforms:Record<string,{name:string;url:string}>={dy:{name:'抖音',url:'https://creator.douyin.com/'},wx:{name:'视频号',url:'https://channels.weixin.qq.com/platform'}}
const base=()=>'/api/publishing/tasks/'+props.jobId+'/manual/'+props.channel
async function request(path:string,body?:unknown){
 const response=await fetch(base()+path,{method:body===undefined?'GET':'POST',signal:abort.signal,headers:{Authorization:'Bearer '+props.token,...(body===undefined?{}:{'Content-Type':'application/json'})},body:body===undefined?undefined:JSON.stringify(body)})
 if(!response.ok){const data=await response.json().catch(()=>({}));throw new Error(data.detail?.message||'操作未完成')}
 return response
}
async function act(fn:()=>Promise<void>){if(busy.value)return;busy.value=true;error.value='';notice.value='';try{await fn()}catch(e:any){if(e.name!=='AbortError')error.value=e.message}finally{busy.value=false}}
async function load(){entries.value=await (await request('/receipts')).json()}
function edited(){key=crypto.randomUUID();confirmed.value=false}
async function download(){await act(async()=>{const response=await request('/package');const link=document.createElement('a');const objectUrl=URL.createObjectURL(await response.blob());link.href=objectUrl;link.download='栖屿-'+platforms[props.channel].name+'-'+props.jobId.slice(0,8)+'.zip';link.click();setTimeout(()=>URL.revokeObjectURL(objectUrl),60000);notice.value='资料包已交给浏览器下载；尚未向平台提交。'})}
async function report(){await act(async()=>{await request('/receipts',{revision:entries.value[0]?.revision||0,requestKey:key,state:state.value,url:url.value,note:note.value,confirmed:confirmed.value});await load();key=crypto.randomUUID();confirmed.value=false;notice.value='人工报告已保存；平台状态尚未核验。'})}
onMounted(()=>act(load));onUnmounted(()=>abort.abort())
</script>

<template>
 <section v-if="platforms[channel]" class="manual-handoff">
  <h3>{{platforms[channel].name}} · 人工发布交接</h3>
  <p>下载已核对版本的素材、文案和清单，在官方后台自行提交。此处不自动发布。</p>
  <div class="manual-actions"><button :disabled="busy||!canPublish" @click="download">下载发布资料包</button><a :href="platforms[channel].url" target="_blank" rel="noopener noreferrer">打开官方后台 ↗</a><button class="secondary" :disabled="busy" @click="act(load)">刷新报告</button></div>
  <p v-if="error" class="error" role="alert">{{error}}</p><p v-if="notice" class="notice" role="status">{{notice}}</p>
  <details v-if="canPublish"><summary>填写或更正人工处理结果</summary><div class="manual-form">
   <label>处理结果<select v-model="state" @change="edited"><option value="submitted">我已在平台提交</option><option value="failed">未提交成功</option></select></label>
   <label>作品链接（可选，仅保存不访问）<input v-model="url" maxlength="1000" placeholder="平台HTTPS链接" @input="edited"></label>
   <label>说明<textarea v-model="note" maxlength="1000" rows="2" @input="edited"/></label>
   <label class="confirm-label"><input v-model="confirmed" type="checkbox">我确认这是本人核对后填写的结果；不代表平台已审核通过。</label>
   <button :disabled="busy||!confirmed" @click="report">保存人工报告</button>
  </div></details>
  <p v-if="!entries.length">尚无人填写报告。</p>
  <ol v-else class="reports"><li v-for="entry in entries" :key="entry.id"><b>{{entry.state==='submitted'?'用户报告已提交':'用户报告未提交成功'}}</b> · V{{entry.revision}}<small>用户填报 · 平台未核验 · {{entry.reportedBy}} · {{new Date(entry.reportedAt).toLocaleString('zh-CN')}}</small><p v-if="entry.note">{{entry.note}}</p><span v-if="entry.url">{{entry.url}}</span></li></ol>
 </section>
</template>

<style scoped>
.manual-handoff{border:1px solid #eadde3;border-radius:12px;padding:18px;margin:12px 0;background:#fffcfd}.manual-handoff h3{margin:0 0 10px}.manual-handoff p,.manual-handoff small{color:var(--color-muted);font-size:13px;line-height:1.7}.manual-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.manual-actions a{color:#995d74}.manual-form{display:grid;gap:10px;margin-top:14px}.manual-form label{font-size:13px}.confirm-label{display:flex;gap:8px;align-items:flex-start}.confirm-label input{width:auto}.reports{padding-left:20px}.reports li{padding:10px 0;overflow-wrap:anywhere}.reports small{display:block}.reports span{font-size:12px}.notice{color:#4c7758!important}.secondary{background:#f2e7ed;color:#995d74}summary{cursor:pointer;margin-top:14px;color:#995d74}
</style>
