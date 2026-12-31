<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api, fen } from './api'

type Profile = { steps: string; includes: string; extras: string; notes: string }
type Service = {
  id: string; name: string; minutes: number; priceFen: number; active: boolean; version: number
  draft: Profile | null; approved: Profile | null; stale: boolean
}
type Catalog = { name: string; editable: boolean; shop: string | null; services: Service[] }
const fields = [
  { key: 'steps', label: '护理流程', hint: '按实际顺序写明各步骤' },
  { key: 'includes', label: '费用包含项', hint: '说明标价包含的项目、耗材与服务' },
  { key: 'extras', label: '另收费项目', hint: '列明可选加项、价格或计费方式，无加项也请注明' },
  { key: 'notes', label: '注意事项', hint: '说明到店准备、适用限制及需与店员确认的事项' },
] as const
const props = defineProps<{ token: string }>()
const catalog = ref<Catalog>()
const service = ref<Service>()
const draft = ref<Profile>({ steps: '', includes: '', extras: '', notes: '' })
const busy = ref(false), notice = ref(''), error = ref('')
const dirty = computed(() => fields.some(({ key }) => draft.value[key] !== (service.value?.draft?.[key] || '')))
const link = computed(() => {
  if (!catalog.value?.shop) return ''
  const url = new URL(window.location.pathname, window.location.origin)
  url.searchParams.set('shop', catalog.value.shop)
  if (service.value?.approved) url.searchParams.set('service', service.value.id)
  return url.toString()
})
let epoch = 0

function select(item?: Service) {
  service.value = item
  draft.value = item?.draft ? { ...item.draft } : { steps: '', includes: '', extras: '', notes: '' }
  error.value = notice.value = ''
}

async function run<T>(call: () => Promise<T>, apply: (result: T) => void) {
  const request = ++epoch
  busy.value = true
  error.value = notice.value = ''
  try {
    const result = await call()
    if (request === epoch) apply(result)
  } catch (cause) {
    if (request === epoch) error.value = cause instanceof Error ? cause.message : '请求失败，请稍后重试。'
  } finally {
    if (request === epoch) busy.value = false
  }
}

function load() {
  if (dirty.value && !window.confirm('刷新将放弃未保存的修改，继续吗？')) return
  return run<Catalog>(() => api(props.token, '/entry/profiles'), data => {
    catalog.value = data
    select(data.services.find(item => item.id === service.value?.id) || data.services[0])
  })
}

watch(() => props.token, () => {
  catalog.value = undefined
  select()
  void load()
}, { immediate: true })
onBeforeUnmount(() => { epoch++ })

function access() {
  const current = catalog.value?.shop
  if (!catalog.value?.editable || !window.confirm(current
    ? '关闭后原门店链接立即失效，已有账号仍能登录。确认关闭？'
    : '开通后，持门店码的访客可注册新账号、浏览已审核的项目。确认开通？')) return
  return run<{ shop: string | null }>(() => api(props.token, '/entry/access', { current, enabled: !current }), data => {
    if (catalog.value) catalog.value.shop = data.shop
    notice.value = data.shop ? '顾客入口已开通。' : '顾客入口已关闭。'
  })
}

function update(action: 'save' | 'approve' | 'withdraw') {
  const item = service.value
  if (!item || busy.value) return
  if (action === 'approve' && !window.confirm('已核对「' + item.name + '」的流程、费用和注意事项，确认公开给顾客？')) return
  if (action === 'withdraw' && !window.confirm('确认撤下「' + item.name + '」的公开说明？草稿将保留。')) return
  const body = action === 'save'
    ? { action, version: item.version, profile: draft.value }
    : { action, version: item.version, confirmed: true }
  return run<Service>(() => api(props.token, '/entry/profiles/' + encodeURIComponent(item.id), body), updated => {
    const list = catalog.value!.services
    list[list.findIndex(row => row.id === updated.id)] = updated
    select(updated)
    notice.value = { save: '草稿已保存，请核对后公开。', approve: '项目资料已公开。', withdraw: '已撤下公开说明。' }[action]
  })
}
</script>

<template>
  <section class="profiles">
    <div class="page-heading">
      <span class="eyebrow">{{ catalog?.name || '门店' }}</span>
      <h1>顾客入口与项目资料</h1>
      <p>访客可凭门店码注册。只公开核对过的项目说明，价格和时长取自本店主数据。</p>
    </div>
    <div class="panel access">
      <div>
        <h2>{{ catalog?.shop ? '门店码　' + catalog.shop : '顾客入口' }}</h2>
        <label v-if="link">{{ service?.approved ? '项目链接' : '门店链接' }}
          <input readonly :value="link" @focus="($event.target as HTMLInputElement).select()">
        </label>
        <p v-else-if="catalog" class="subtle">当前未开放新客注册。</p>
      </div>
      <button v-if="catalog?.editable" type="button" class="secondary" :disabled="busy" @click="access">{{ catalog.shop ? '关闭入口' : '开通入口' }}</button>
      <button type="button" class="secondary" :disabled="busy" @click="load">刷新</button>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>
    <div v-if="catalog?.services.length && service" class="editor">
      <div class="panel catalog">
        <h2>护理项目</h2>
        <button v-for="item in catalog.services" :key="item.id" type="button" :aria-pressed="service.id === item.id"
                :disabled="busy || dirty" @click="select(item)">
          <strong>{{ item.name }}</strong>
          <small>{{ !item.active ? '已下架' : item.stale ? '需要重新核对' : item.approved ? '已公开' : item.draft ? '待核对' : '待填写' }}</small>
        </button>
      </div>
      <form class="panel" @submit.prevent="update('save')">
        <h2>{{ service.name }}</h2>
        <div class="facts">门店标价 ¥{{ fen(service.priceFen) }}　{{ service.minutes }} 分钟</div>
        <p v-if="service.stale" class="subtle">项目基础信息已变化，原说明已隐藏。请重新核对并保存草稿。</p>
        <details v-if="service.approved">
          <summary>查看当前公开说明</summary>
          <p v-for="field in fields" :key="field.key"><b>{{ field.label }}</b>　{{ service.approved[field.key] }}</p>
        </details>
        <label v-for="field in fields" :key="field.key">{{ field.label }}
          <textarea v-model.trim="draft[field.key]" required maxlength="500" rows="2" :disabled="busy" :placeholder="field.hint"/>
        </label>
        <div class="actions">
          <button type="submit" class="secondary" :disabled="busy">保存草稿</button>
          <button v-if="dirty" type="button" class="secondary" :disabled="busy" @click="select(service)">放弃修改</button>
          <button type="button" :disabled="busy || dirty || !service.active || !service.draft" @click="update('approve')">核对并公开</button>
          <button v-if="service.approved" type="button" class="secondary" :disabled="busy || dirty" @click="update('withdraw')">撤下说明</button>
        </div>
        <p v-if="dirty" class="subtle">请先保存草稿或放弃修改，再切换项目。</p>
      </form>
    </div>
    <p v-else-if="catalog" class="subtle">暂未设置护理项目，请先在主数据中维护。</p>
  </section>
</template>

<style scoped>
.profiles { min-width: 0; overflow-wrap: anywhere }
.profiles h2 { font-size: 18px }
.profiles .access, .profiles .actions { display: flex; gap: 12px; align-items: center; flex-wrap: wrap }
.profiles .access { margin-bottom: 18px }
.access > div { flex: 1 1 320px; min-width: 0 }
.access label { margin-bottom: 0 }
.editor { display: grid; grid-template-columns: minmax(180px, 1fr) minmax(0, 3fr); gap: 18px; align-items: start }
.editor .panel { min-width: 0 }
.profiles textarea, .profiles input { width: 100%; box-sizing: border-box; min-width: 0; resize: vertical }
.profiles .catalog button { display: grid; width: 100%; gap: 6px; justify-content: start; background: white; color: #382c31; box-shadow: none; text-align: left; margin-top: 10px; min-height: 56px; white-space: normal }
.profiles .catalog button[aria-pressed=true] { background: #f8edef; color: #863449 }
.profiles small, .facts { font-size: 14px; color: #695e64; font-weight: 400 }
.facts, .editor details, .editor p { margin: 12px 0; line-height: 1.55; font-size: 14px }
.editor summary { cursor: pointer; color: #863449 }
@media (max-width: 760px) {
  .editor { grid-template-columns: 1fr }
  .profiles .catalog button { display: flex; align-items: center; justify-content: space-between; min-height: 42px }
}
</style>
