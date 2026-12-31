<script setup lang="ts">
import {ref,onUnmounted} from 'vue'
const props=defineProps<{token:string;forced?:boolean;sessionKind:string}>()
const emit=defineEmits<{changed:[token:string];logout:[]}>()
const current=ref(''),password=ref(''),confirm=ref(''),busy=ref(false),error=ref('')
let active=true
const controller=new AbortController()
onUnmounted(()=>{active=false;controller.abort();current.value='';password.value='';confirm.value=''})
async function save(){
 if(busy.value)return
 error.value=''
 if(password.value!==confirm.value){error.value='两次新密码不一致';return}
 busy.value=true
 try{
  const r=await fetch('/api/auth/password',{method:'POST',signal:controller.signal,headers:{'Content-Type':'application/json',Authorization:'Bearer '+props.token},body:JSON.stringify({currentPassword:current.value,newPassword:password.value})})
  const d=await r.json()
  if(!r.ok)throw new Error(d.detail?.message||'密码修改未完成')
  if(active){current.value='';password.value='';confirm.value='';emit('changed',d.token)}
 }catch(e:any){if(active&&e.name!=='AbortError')error.value=e.message}finally{if(active)busy.value=false}
}
</script>
<template>
 <section class="security-page"><div class="page-heading"><span class="eyebrow">独立身份，安心协作</span><h1>{{forced?'设置你的新密码':'账号安全'}}</h1><p>{{forced?'首次登录或管理员重置后，请先更换临时密码。':'修改密码后，其他已登录会话会退出。'}}</p></div>
  <form v-if="sessionKind==='password'" class="panel security-form" @submit.prevent="save"><label>当前密码<input v-model="current" type="password" autocomplete="current-password" required maxlength="128" :disabled="busy"></label><label>新密码<input v-model="password" type="password" autocomplete="new-password" required minlength="12" maxlength="128" :disabled="busy"></label><label>再次输入新密码<input v-model="confirm" type="password" autocomplete="new-password" required minlength="12" maxlength="128" :disabled="busy"></label><p class="subtle">使用 12–128 个字符，避免重复使用其他网站的密码。</p><p v-if="error" class="error" role="alert">{{error}}</p><button :disabled="busy">{{busy?'正在更新…':'保存新密码'}}</button></form>
  <div v-else class="panel demo-security"><span class="security-symbol"><svg viewBox="0 0 24 24" width="29" height="29" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M12 3 4 6v5c0 5 4 8 8 10 4-2 8-5 8-10V6zM8 12l3 3 5-6"/></svg></span><h2>当前使用体验身份</h2><p>演示身份无需设置密码。要修改个人密码，请退出后使用独立账号登录。</p><button class="secondary" @click="emit('logout')">退出并返回登录</button></div>
  <button v-if="forced" class="secondary" :disabled="busy" @click="emit('logout')">退出登录</button>
 </section>
</template>
<style scoped>
.security-page{max-width:700px;margin:auto}.security-form{display:grid;gap:18px;max-width:510px}.security-form label{margin:0}.security-form p{margin:0}.security-page>.secondary{margin-top:20px}
</style>
