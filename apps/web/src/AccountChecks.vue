<script setup lang="ts">
import {ref,onMounted,onUnmounted} from 'vue'
const props=defineProps<{token:string;canPublish:boolean}>()
const emit=defineEmits<{changed:[]}>()
const accounts=ref<any[]>([]),checks=ref<any[]>([]),busy=ref(false),error=ref(''),selected=ref(''),expected=ref(''),kind=ref('stable_id'),consent=ref(false)
const current=ref<any>(null),image=ref(''),confirmIdentity=ref('')
const status:Record<string,string>={requested:'待执行端打开',claimed:'等待登录与观测',awaiting_review:'待门店核对',confirmed:'已记录人工核实',cancelled:'已取消'}
const abort=new AbortController()
async function api(path:string,data?:any){
 const r=await fetch('/api/publishing'+path,{method:data===undefined?'GET':'POST',signal:abort.signal,headers:{Authorization:'Bearer '+props.token,'Content-Type':'application/json'},body:data===undefined?undefined:JSON.stringify(data)})
 const body=await r.json();if(!r.ok)throw new Error(body.detail?.message||'核实操作未完成');return body
}
async function act(fn:()=>Promise<void>){busy.value=true;error.value='';try{await fn()}catch(e:any){if(e.name!=='AbortError')error.value=e.message}finally{busy.value=false}}
async function load(){accounts.value=await api('/accounts');checks.value=await api('/account-checks')}
async function start(){await act(async()=>{const a=accounts.value.find(x=>x.id===selected.value);if(!a)throw new Error('请选择本店登记账号');await api('/accounts/'+a.id+'/checks',{version:a.version,expectedIdentity:expected.value,identityKind:kind.value,evidenceConsent:consent.value});await load();emit('changed')})}
async function inspect(c:any){await act(async()=>{const r=await fetch('/api/publishing/account-checks/'+c.id+'/evidence',{signal:abort.signal,headers:{Authorization:'Bearer '+props.token}});if(!r.ok)throw new Error('无法读取本机核实证据');if(image.value)URL.revokeObjectURL(image.value);image.value=URL.createObjectURL(await r.blob());current.value=c;confirmIdentity.value=''})}
async function confirm(){await act(async()=>{await api('/account-checks/'+current.value.id+'/confirm',{confirmed:true,observedIdentity:confirmIdentity.value});current.value=null;await load();emit('changed')})}
onMounted(()=>act(load));onUnmounted(()=>{abort.abort();if(image.value)URL.revokeObjectURL(image.value)})
</script>
<template>
 <article class="check-panel"><h2>浏览器观测与人工核实</h2><p>登录由你在专用浏览器完成。显示名核对不等于唯一账号认证；人工核实也不授予自动发布权限。</p><p v-if="error" class="error">{{error}}</p>
  <div v-if="canPublish" class="check-form"><label>登记账号<select v-model="selected"><option value="">选择账号</option><option v-for="a in accounts.filter(x=>x.enabled)" :value="a.id">{{a.label}}</option></select></label><label>标识类型<select v-model="kind"><option value="stable_id">平台稳定账号号</option><option value="display_name">仅显示名称</option></select></label><label>预期账号标识<input v-model="expected" maxlength="100"></label><label class="check-consent"><input type="checkbox" v-model="consent">我同意仅保存页面顶部截图在本机，用于本次账号核对；不包含密码、验证码或二维码。</label><button :disabled="busy||!consent" @click="start">新建核实请求</button></div>
  <button class="secondary" :disabled="busy" @click="act(load)">刷新核实记录</button>
  <section v-for="c in checks" class="check-row"><b>{{status[c.state]||c.state}} · {{c.expectedIdentity}}</b><p>类型：{{c.identityKind==='stable_id'?'账号号':'显示名'}} · 请求到期 {{new Date(c.expires).toLocaleString('zh-CN')}}</p><p v-if="c.state==='requested'||c.state==='claimed'">在已配置PUBLISHER_TOKEN的本机终端运行：<code>python -m app.workers.account_browser --check {{c.id}} --open-login</code></p><p v-if="c.validUntil">人工核实有效至 {{new Date(c.validUntil).toLocaleString('zh-CN')}}</p><button v-if="c.hasEvidence&&canPublish" class="secondary" :disabled="busy" @click="inspect(c)">查看本机核实证据</button></section>
  <div v-if="current" class="overlay"><section role="dialog" aria-label="账号观测核对" class="dialog evidence-dialog"><h2>账号观测核对</h2><p>请确认截图和账号标识匹配。此记录属于人工核实，不是平台API认证。</p><img :src="image" alt="专用浏览器顶部观测截图"><p>页面：{{current.observations.pageUrl}}</p><p>预期：{{current.expectedIdentity}} · 观测：{{current.observations.observedIdentity}}</p><label v-if="current.state==='awaiting_review'">再次输入截图中账号标识<input v-model="confirmIdentity" maxlength="100"></label><button v-if="current.state==='awaiting_review'" :disabled="busy" @click="confirm">明确确认人工核实</button><button class="secondary" @click="current=null">关闭</button><p v-if="error" class="error">{{error}}</p></section></div>
 </article>
</template>
<style scoped>
.check-panel{background:white;padding:24px;border:1px solid #eadfe3;border-radius:15px;margin:18px 0}.check-panel h2{font-size:18px}.check-panel p{font-size:13px;color:var(--color-muted);line-height:1.8;overflow-wrap:anywhere}.check-form{display:grid;gap:12px;grid-template-columns:repeat(3,minmax(0,1fr));margin:22px 0}.check-form label{font-size:13px}.check-consent{grid-column:1/-1;display:flex;align-items:flex-start}.check-consent input{width:18px}.check-row{border-top:1px solid #eee3e8;padding:18px 0}.check-row code{display:block;font-size:12px;background:#f8f3f6;padding:10px;overflow-wrap:anywhere}.evidence-dialog{width:min(850px,95vw);max-width:850px;max-height:90vh;overflow:auto}.evidence-dialog img{width:100%;border:1px solid #eee3e8}.secondary{background:#f2e7ed;color:#995d74}.check-panel>button{margin-bottom:10px}@media(max-width:700px){.check-form{grid-template-columns:1fr}}
</style>
