<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api } from './api'
import UiIcon from './UiIcon.vue'

const props = defineProps<{ shop?: string; service?: string; busy?: boolean }>()
const emit = defineEmits<{ authenticated: [token: string] }>()
const signup = ref(true)
const shop = ref(props.shop || 'hx')
const store = ref('')
const username = ref('')
const password = ref('')
const name = ref('')
const error = ref('')
const pending = ref(false)
const disabled = computed(() => props.busy || pending.value)
let request = 0

async function lookup() {
  const id = ++request
  store.value = ''
  error.value = ''
  pending.value = true
  try {
    const result = await api('', '/entry/store', { shop: shop.value })
    if (request === id) store.value = result.name
  } catch {
    if (request === id) error.value = '未找到开放的门店，请核对门店码或稍后重试。'
  } finally {
    if (request === id) pending.value = false
  }
}

watch(() => props.shop, code => {
  shop.value = code || 'hx'
  void lookup()
}, { immediate: true })
onBeforeUnmount(() => { request++ })

function setMode(register: boolean) {
  signup.value = register
  password.value = ''
  error.value = ''
}

async function submit() {
  if (disabled.value) return
  if (signup.value && !store.value) return lookup()
  const id = ++request
  error.value = ''
  pending.value = true
  try {
    const credentials = { username: username.value, password: password.value }
    const result = signup.value
      ? await api('', '/entry/register', { ...credentials, name: name.value, shop: shop.value })
      : await api('', '/auth/login', credentials)
    if (request === id) emit('authenticated', result.token)
  } catch (cause) {
    if (request === id) error.value = cause instanceof Error ? cause.message : '连接失败，请重试。'
  } finally {
    password.value = ''
    if (request === id) pending.value = false
  }
}
</script>

<template>
  <section class="guest-entry" aria-label="顾客账号">
    <div class="switch">
      <button type="button" :disabled="disabled" :aria-pressed="signup" @click="setMode(true)">新客注册</button>
      <button type="button" :disabled="disabled" :aria-pressed="!signup" @click="setMode(false)">已有账号</button>
    </div>
    <form @submit.prevent="submit">
      <template v-if="signup">
        <div v-if="store" class="shop">
          <strong>{{ store }}</strong>
          <button type="button" :disabled="disabled" @click="store = ''; error = ''">更换门店</button>
        </div>
        <label v-else>门店码
          <input v-model.trim="shop" required maxlength="32" placeholder="请输入门店提供的门店码" :disabled="disabled">
        </label>
        <label v-if="store">昵称
          <input v-model.trim="name" required maxlength="30" placeholder="请使用虚构昵称" :disabled="disabled">
        </label>
      </template>
      <template v-if="!signup || store">
        <label>顾客账号
          <input v-model.trim="username" required autocomplete="username" maxlength="64"
                 pattern="[A-Za-z][A-Za-z0-9._\-]{2,63}" title="以字母开头，可用数字、点、下划线和短横线，共 3 至 64 位"
                 placeholder="字母开头，至少 3 位" :disabled="disabled">
        </label>
        <label>登录密码
          <input v-model="password" type="password" required :minlength="signup ? 12 : 1" maxlength="128"
                 :autocomplete="signup ? 'new-password' : 'current-password'" :placeholder="signup ? '至少 12 位，请勿使用常用密码' : '请输入登录密码'" :disabled="disabled">
        </label>
        <small>{{ signup ? '仅供本机体验。会建立独立档案，不会合并同名顾客的权益。' : '登录后继续使用原账号所属门店的档案。' }}</small>
      </template>
      <p v-if="error" role="alert">{{ error }}</p>
      <button type="submit" :disabled="disabled">
        {{ pending ? '正在核对…' : signup ? (store ? '确认注册并进入' : '核对门店') : '登录并继续' }}
        <UiIcon name="arrow" :size="17"/>
      </button>
      <small v-if="service">进入后，将为您查找所选门店的项目。</small>
    </form>
  </section>
</template>

<style scoped>
.guest-entry { color: #302428; font-size: 14px; text-align: left; min-width: 0; width: 100%; max-width: 520px; margin: 0 auto }
.switch, .shop { display: flex; align-items: center; gap: 6px; justify-content: space-between }
.switch { padding: 4px; background: #f7f3f2; border-radius: 12px }
.guest-entry button { min-height: 40px; padding: 8px 12px; border-radius: 9px; box-shadow: none; font-size: 14px; color: #64585c; background: transparent }
.switch button { flex: 1 }
.switch button[aria-pressed=true] { color: #893549; background: white; font-weight: 650; box-shadow: 0 2px 6px #56334312 }
.shop button { color: #893549; flex: none }
.guest-entry form { display: grid; gap: 14px; margin-top: 12px }
.guest-entry label { display: grid; gap: 6px; margin: 0; min-width: 0; color: #40373b; font-size: 14px }
.guest-entry input { margin: 0; width: 100%; box-sizing: border-box; min-width: 0; font-size: 15px; padding: 11px 12px; border: 1px solid #ded7d7; border-radius: 10px }
.guest-entry small { color: #695f63; font-size: 13px; line-height: 1.55 }
.guest-entry p { margin: 0; color: #972d36; font-size: 14px }
.guest-entry button[type=submit] { min-height: 46px; color: white; background: #923b51; font-size: 16px; gap: 12px }
</style>
