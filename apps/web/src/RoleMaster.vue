<script setup lang="ts">
import { computed, ref, onMounted, nextTick } from 'vue'
import { api, fen } from './api'
import StudioPanel from './StudioPanel.vue'
import UiIcon from './UiIcon.vue'
import MasterEditor, { type MasterData, type EditorKind } from './MasterEditor.vue'

const props = defineProps<{ token: string; canManage: boolean }>()
const data = ref<MasterData>()
const loading = ref(false), error = ref(''), notice = ref('')
const search = ref(''), active = ref('all')
const editor = ref<{ mode: EditorKind; id: string }>()
const editAnchor = ref<HTMLElement>()
const tabs = [
  { id:'service', name:'服务项目', icon:'bag' },
  { id:'staff', name:'服务人员', icon:'users' },
  { id:'room', name:'房间床位', icon:'grid' },
  { id:'skill', name:'技能标签', icon:'spark' },
  { id:'role', name:'角色权限', icon:'settings' },
] as const
type Tab = typeof tabs[number]['id']
const tab = ref<Tab>('service')
const permissionNames: Record<string,string> = {
  reception:'接待', customer:'顾客', appointment:'预约', schedule:'排班', care:'护理', masterdata:'门店资料', access:'访问权限',
  publish:'发布', ledger:'账本', waitlist:'候补', retention:'留存', content:'内容', agent:'智能体', workflow:'工作流', analytics:'经营分析',
}
const verbs: Record<string,string> = { view:'查看', read:'读取', reply:'回复', write:'登记', manage:'管理' }
const roleNames: Record<string,string> = { manager:'管理端', staff:'员工端', customer:'顾客端' }
function permission(code: string) {
  const [domain,action] = code.split('.')
  return permissionNames[domain] && verbs[action] ? permissionNames[domain] + ' · ' + verbs[action] : code
}
const shop = computed(() => data.value?.shop)
const counts = computed(() => ({
  service: data.value?.services.length || 0, staff: data.value?.people.length || 0, role: data.value?.roles.length || 0,
  skill: shop.value?.skillTags.length || 0, room: shop.value?.rooms.length || 0,
}))
const saleCount = computed(() => data.value?.services.filter(s=>s.active).length || 0)
const filtered = computed(() => data.value?.services.filter(s =>
  (active.value==='all' || (active.value==='sale')===s.active)
  && [s.name,s.id,s.code,s.category].some(v=>v?.toLowerCase().includes(search.value.trim().toLowerCase()))) || [])
const unassigned = computed(() => shop.value?.beds.filter(b=>!shop.value?.rooms.some(r=>r.bedIds?.includes(b))) || [])
function skill(code: string) { return shop.value?.skillTags.find(k=>k.code===code)?.name || code }
function service(id: string) { return data.value?.services.find(s=>s.id===id)?.name || id }
function role(id: string) { return data.value?.roles.find(r=>r.id===id)?.name || id }
async function load(message = '') {
  loading.value = true
  notice.value = message
  error.value = ''
  editor.value = undefined
  try {
    const [roles, store, people, services, rooms, skills] = await Promise.all(
      ['role-mappings','store','people','services','rooms','skills'].map(path => api(props.token, '/master-data/'+path)))
    data.value = { roles, people, services, shop: { ...store, ...rooms, skillTags: skills } }
    if (message) { search.value = ''; active.value = 'all' }
  } catch (e) {
    error.value = (e as Error).message
    data.value = undefined
  }
  finally { loading.value = false }
}
async function edit(mode: EditorKind, id = '') {
  if (editor.value || loading.value) return
  notice.value = ''
  editor.value = { mode, id }
  await nextTick()
  editAnchor.value?.scrollIntoView({ block:'start' })
}
onMounted(() => load())
</script>

<template>
  <StudioPanel class="master-page">
    <div class="studio-head">
      <div><h1>门店与项目</h1><p>管理本店的服务目录、人员技能和房间床位。{{ canManage ? '导入前逐项核对差异。' : '当前身份只读。' }}</p></div>
      <div class="studio-row">
        <button class="studio-alt" :disabled="loading || !!editor" @click="load()">刷新</button>
        <button v-if="canManage" class="studio-btn" :disabled="loading || !!editor || !data" @click="edit('service')"><UiIcon name="plus" :size="16"/>新增项目</button>
      </div>
    </div>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <template v-if="data && shop">
      <div class="store-banner">
        <div class="studio-stack">
          <div class="studio-row">
            <UiIcon name="store" :size="24"/><h2>{{ shop.name }}</h2>
            <span class="state">{{ shop.status==='active' ? '营业' : '暂停' }}</span>
            <button v-if="canManage" class="edit-store" :disabled="!!editor || loading" @click="edit('shop',shop.id)">编辑资料</button>
          </div>
          <div class="studio-row"><UiIcon name="clock" :size="15"/>{{ shop.opens }} – {{ shop.closes }}<span>·</span> 每 {{ shop.step }} 分钟可约</div>
          <p>{{ shop.phone || '未登记电话' }} · {{ shop.address || '未登记地址' }}</p>
        </div>
        <div class="store-stats">
          <div><strong>{{ saleCount }}</strong>在售项目</div><div><strong>{{ counts.staff }}</strong>员工档案</div><div><strong>{{ shop.beds.length }}</strong>现有床位</div>
        </div>
      </div>
      <div v-if="editor" ref="editAnchor" class="edit-anchor">
        <MasterEditor :mode="editor.mode" :id="editor.id" :data="data" :can-manage="canManage" :token="token" @close="editor=undefined" @imported="load" />
      </div>
      <div v-else class="studio-stack studio-block">
        <div class="section-nav">
          <button v-for="t in tabs" :key="t.id" class="nav-item" :aria-pressed="tab===t.id" @click="tab=t.id">
            <UiIcon :name="t.icon" :size="17"/>{{ t.name }}<span>{{ counts[t.id] }}</span>
          </button>
        </div>
        <template v-if="tab==='service'">
          <div class="studio-head">
            <div class="studio-row">
              <button v-for="(label,key) in {all:'全部',sale:'在售',off:'下架'}" :key="key" class="studio-choice" :aria-pressed="active===key" @click="active=key">{{ label }}</button>
            </div>
            <label class="lookup"><UiIcon name="search" :size="16"/><input v-model="search" aria-label="搜索服务项目" type="search" placeholder="项目名称、分类或编号"></label>
          </div>
          <div class="catalog">
            <article v-for="s in filtered" :key="s.id" class="item">
              <div class="studio-head">
                <small>{{ s.category || '未分类' }} · {{ s.code || s.id }}</small>
                <span class="studio-tag" :class="{ live:s.active }">{{ s.active ? '在售' : '已下架' }}</span>
              </div>
              <h3>{{ s.name }}</h3>
              <div class="studio-row price"><strong>¥{{ fen(s.priceFen) }}</strong><UiIcon name="clock" :size="15"/>{{ s.minutes }} 分钟</div>
              <div class="studio-row">
                <span v-for="k in s.skillTags" :key="k" class="studio-tag warm">{{ skill(k) }}</span>
                <small v-if="!s.skillTags.length">未指定技能</small>
              </div>
              <div class="studio-head studio-cut card-foot">
                <small>编号 {{ s.id }}</small>
                <button v-if="canManage" class="studio-link" :aria-label="'编辑项目 '+s.name" @click="edit('service',s.id)">编辑项目 <UiIcon name="chevron" :size="13"/></button>
              </div>
            </article>
          </div>
          <p v-if="!filtered.length" class="studio-muted">{{ counts.service ? '没有匹配的项目，请调整搜索词或筛选条件。' : '暂无服务项目。' }}</p>
        </template>
        <template v-if="tab==='staff'">
          <div class="catalog">
            <article v-for="p in data.people" :key="p.id" class="item">
              <div class="studio-row">
                <span class="initial">{{ p.name?.slice(0,1) }}</span>
                <div><h3>{{ p.name }}</h3><small>{{ role(p.roleCode) }} · {{ p.jobTitle || roleNames[p.role] }}</small></div>
                <span class="studio-tag" :class="{live:p.active}">{{ p.active?'启用':'停用' }}</span>
              </div>
              <div class="studio-row"><small>技能</small>
                <span v-for="k in p.skills" :key="k" class="studio-tag warm">{{ skill(k) }}</span>
                <small v-if="!p.skills.length">未指定</small>
              </div>
              <p class="studio-muted">可服务项目 · {{ p.services.map(service).join('、') || '未指定' }}</p>
              <div class="studio-head studio-cut card-foot">
                <small>{{ p.id }}</small>
                <button v-if="canManage" class="studio-link" :aria-label="'维护技能 '+p.name" @click="edit('staff',p.id)">维护技能 <UiIcon name="chevron" :size="13"/></button>
              </div>
            </article>
          </div>
          <p v-if="!counts.staff" class="studio-muted">暂无员工档案。</p>
        </template>
        <template v-if="tab==='room'">
          <div class="studio-head"><h2>床位分配</h2><button v-if="canManage" class="studio-alt" @click="edit('room')">新增房间</button></div>
          <div class="catalog">
            <article v-for="r in shop.rooms" :key="r.id" class="item">
              <div class="studio-head"><h3>{{ r.name }}</h3><small>{{ r.id }}</small></div>
              <div class="studio-row"><span v-for="b in r.bedIds" :key="b" class="bed">{{ b }}</span><small v-if="!r.bedIds?.length">暂无床位</small></div>
              <button v-if="canManage" class="studio-alt" @click="edit('room',r.id)">编辑房间</button>
            </article>
            <article class="item"><h3>尚未分配 · {{ unassigned.length }}</h3><div class="studio-row"><span v-for="b in unassigned" :key="b" class="bed open">{{ b }}</span></div></article>
          </div>
        </template>
        <template v-if="tab==='skill'">
          <div class="studio-head"><h2>技能标签</h2><button v-if="canManage" class="studio-alt" @click="edit('skill')">新增技能</button></div>
          <div v-for="k in shop.skillTags" :key="k.code" class="studio-head studio-cut">
            <div><b>{{ k.name }}</b><p>{{ k.code }}</p></div>
            <small>{{ data.people.filter(p=>p.skills.includes(k.code)).length }} 人掌握 · {{ data.services.filter(s=>s.skillTags.includes(k.code)).length }} 个项目需要</small>
            <button v-if="canManage" class="studio-link" @click="edit('skill',k.code)">编辑技能</button>
          </div>
          <p v-if="!counts.skill" class="studio-muted">暂无技能。添加后可以在项目和服务人员中选择。</p>
        </template>
        <template v-if="tab==='role'">
          <details v-for="r in data.roles" :key="r.id" class="role-card">
            <summary>{{ r.name }} · {{ roleNames[r.targetRole] }} · {{ r.permissions.length }} 项权限 · {{ r.active?'启用':'停用' }}</summary>
            <div class="studio-row">
              <span v-for="p in r.permissions" :key="p" class="studio-tag" :title="p">{{ permission(p) }}</span>
            </div>
            <small>角色编码 {{ r.id }}</small>
          </details>
        </template>
        <div class="studio-head studio-cut"><small>同值跳过，校验失败整单回滚。</small><button class="studio-link" @click="edit('advanced')">高级 JSON 校验{{ canManage ? '与导入' : '' }}</button></div>
      </div>
    </template>
  </StudioPanel>
</template>
<style scoped>
.store-banner { display:flex; justify-content:space-between; gap:20px; padding:24px; border-radius:16px; background:linear-gradient(120deg,#352330,#563040); color:#fff; box-shadow:0 8px 24px #3523301c }
.store-banner h2 { color:#fff; font-size:20px }.store-banner p { color:#efdfe5; font-size:13px }.store-banner svg { color:#f5c4d0 }.state { padding:4px 9px; border-radius:8px; background:#286854; font-size:12px }.edit-store { min-height:32px; padding:5px 10px; background:#ffffff1c; border:1px solid #ffffff4d; font-size:12px }
.store-stats { display:flex; align-items:center; gap:22px; align-self:end; font-size:12px; color:#e9d6dd }.store-stats div { display:grid; gap:3px; text-align:center }.store-stats strong { font-size:23px; line-height:1; color:#fff }
.section-nav { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:6px; border-bottom:1px solid var(--line); padding-bottom:14px }.nav-item { background:transparent; color:var(--muted); min-width:0; border-radius:10px; padding:10px 5px; font-size:13px; justify-content:center; position:relative }.nav-item span { margin-left:4px; font-size:11px; color:var(--berry) }.nav-item[aria-pressed=true] { color:var(--berry); background:#fcf3f5; font-weight:600 }.nav-item[aria-pressed=true]::after { content:''; position:absolute; bottom:-15px; height:2px; left:20%; right:20%; background:var(--berry) }
.lookup { display:flex; align-items:center; gap:6px; background:#faf9fb; border:1px solid var(--line); border-radius:10px; padding:4px 9px; margin:0; width:min(100%,260px) }.lookup input { padding:6px 2px; border:0; background:transparent; outline:0; min-width:0 }
.catalog { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr)); gap:12px }.item { min-width:0; border:1px solid var(--line); border-radius:13px; padding:15px; background:#fff }.item h3 { margin:10px 0 6px; overflow-wrap:anywhere }.price { color:var(--muted); margin-bottom:12px }.price strong { color:var(--berry); font-size:20px; margin-right:3px }.card-foot { align-items:center; margin-top:12px; padding-top:10px }
.initial { display:flex; align-items:center; justify-content:center; flex:none; width:36px; height:36px; border-radius:50%; background:#f8e8ee; color:var(--berry); font-size:16px; font-weight:700 }.bed { display:inline-flex; padding:5px 9px; border-radius:8px; background:#eaf6f1; color:var(--sage); font-size:12px }.bed.open { background:#f9f3e9; color:#865128 }
.role-card { border-top:1px solid var(--line); padding:14px 0 }.role-card summary { list-style:none; display:flex; cursor:pointer; color:var(--ink); font-weight:600; font-size:14px }.role-card summary::after { content:'＋'; margin-left:auto; color:var(--berry) }.role-card[open] summary::after { content:'－' }.role-card > .studio-row { margin:12px 0 8px }
.edit-anchor { scroll-margin-top:18px }
@container studio (max-width:650px) {
  .store-banner { display:grid; padding:18px; gap:15px }.store-stats { justify-content:space-between; gap:8px }.store-stats strong { font-size:20px }
  .section-nav { grid-template-columns:repeat(5,minmax(0,1fr)); overflow:hidden }.nav-item { padding:9px 1px; font-size:11px; flex-direction:column; gap:3px }.nav-item span { margin:0 }.nav-item[aria-pressed=true]::after { bottom:-15px }
  .lookup { width:100% }.catalog { grid-template-columns:minmax(0,1fr) }
}
</style>
