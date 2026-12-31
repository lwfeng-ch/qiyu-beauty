<script lang="ts">
export type Skill = { code: string; name: string }
export type Room = { id: string; name: string; bedIds: string[] }
export type Service = { id: string; name: string; active: boolean; code?: string; category?: string; priceFen: number; minutes: number; skillTags: string[] }
export type Person = { id: string; name: string; active: boolean; role: string; roleCode: string; jobTitle?: string; skills: string[]; services: string[] }
export type Role = { id: string; name: string; permissions: string[]; active: boolean; targetRole: string }
export type Shop = { id: string; name: string; opens: string; closes: string; step: number; phone?: string; address?: string; status: string; beds: string[]; rooms: Room[]; skillTags: Skill[] }
export type EditorKind = 'service' | 'staff' | 'shop' | 'room' | 'skill' | 'advanced'
export type MasterData = { shop: Shop; services: Service[]; people: Person[]; roles: Role[] }
</script>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, newKey } from './api'
import UiIcon from './UiIcon.vue'

type Entry = Record<string,unknown>
type Change = { target: string; key: string; old: string; next: string }
type Check = { valid: boolean; errors: { field: string; message: string }[]; warnings: string[] }

const props = defineProps<{ mode: EditorKind; id: string; data: MasterData; token: string; canManage: boolean }>()
const emit = defineEmits<{ close: []; imported: [message: string] }>()
const { shop, services, people, roles } = props.data
const service = services.find(s => s.id === props.id)
const staff = people.find(p => p.id === props.id)
const room = shop.rooms.find(r => r.id === props.id)
const skill = shop.skillTags.find(k => k.code === props.id)
const titles = { service: '服务项目', staff: '员工服务范围', shop: '门店资料', room: '房间', skill: '技能标签', advanced: '高级批量导入' }
const title = (props.mode === 'advanced' ? '' : props.id ? '修改' : '新增') + titles[props.mode]
const generated = newKey(props.mode).slice(0,18).toLowerCase()
const form = ref({
  id: props.id || generated, name: service?.name || skill?.name || room?.name || '',
  price: service ? (service.priceFen / 100).toFixed(2) : '', minutes: service?.minutes ?? 60,
  code: service?.code || '', category: service?.category || '', active: service?.active ?? true,
  skills: [...(staff?.skills || service?.skillTags || [])], services: [...(staff?.services || [])],
  jobTitle: staff?.jobTitle || '', bedIds: [...(room?.bedIds || [])],
  phone: shop.phone || '', address: shop.address || '', status: shop.status,
})
const raw = ref('{\n  "store": {},\n  "people": [],\n  "services": []\n}')
const validation = ref<Check>(), busy = ref(false), error = ref(''), approved = ref('')
const fieldTitles: Record<string,string> = {
  name:'名称', priceFen:'价格', minutes:'时长', active:'销售状态', code:'项目编码', category:'分类', skillTags:'所需技能',
  jobTitle:'岗位', roleCode:'岗位权限', skills:'掌握技能', services:'可服务项目', phone:'电话', address:'地址', status:'门店状态', bedIds:'绑定床位',
}
function toggle(list: string[], key: string) {
  const i = list.indexOf(key)
  if (i < 0) list.push(key)
  else list.splice(i,1)
}
function bedOwner(bed: string) {
  return shop.rooms.find(r => r.id !== props.id && r.bedIds?.includes(bed))?.name
}
function display(key: string, value: unknown) {
  if (value == null || value === '') return '未填写'
  if (key === 'priceFen' && typeof value === 'number') return '¥' + (value/100).toFixed(2)
  if (key === 'minutes') return value + ' 分钟'
  if (key === 'active' && typeof value === 'boolean') return value ? '在售' : '下架'
  if (key === 'status') return value === 'active' ? '营业' : '暂停'
  if (key === 'roleCode') return roles.find(r => r.id === value)?.name || String(value)
  if (Array.isArray(value)) return value.map(v => key === 'services' ? services.find(s=>s.id===v)?.name || v :
    key === 'bedIds' ? v : shop.skillTags.find(s=>s.code===v)?.name || v).join('、') || '无'
  return String(value)
}
function record(value: unknown): Entry {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('请检查主数据包中的对象格式')
  return value as Entry
}
function rows(value: unknown) {
  if (value == null) return []
  if (!Array.isArray(value)) throw new Error('人员、项目、房间和技能清单需要使用数组格式')
  return value.map(record)
}
function build(): Entry {
  const f = form.value
  if (props.mode === 'advanced') return record(JSON.parse(raw.value))
  if (props.mode === 'shop') return { store: { phone: f.phone.trim(), address: f.address.trim(), status: f.status } }
  if (props.mode === 'staff') return { people: [{ id: props.id, jobTitle: f.jobTitle.trim(), skills: f.skills, services: f.services }] }
  if (!f.name.trim()) throw new Error('请填写名称')
  if (!f.id.trim()) throw new Error('请填写编号')
  if (props.mode === 'room') return { store: { rooms: [{ id: f.id.trim(), name: f.name.trim(), bedIds: f.bedIds }] } }
  if (props.mode === 'skill') return { store: { skillTags: [{ code: f.id.trim(), name: f.name.trim() }] } }
  if (!/^\d+(\.\d{1,2})?$/.test(f.price.trim()) || Number(f.price) > 1_000_000) throw new Error('价格为 0 至 100 万元，最多两位小数')
  if (!Number.isInteger(f.minutes) || f.minutes < 1 || f.minutes > 600) throw new Error('时长为 1 至 600 分钟的整数')
  if (service?.code && !f.code.trim()) throw new Error('已有项目编码不能清空，可改为新编码')
  const [yuan, fraction = ''] = f.price.trim().split('.')
  const priceFen = Number(yuan)*100 + Number(fraction.padEnd(2,'0'))
  return { services: [{ id: f.id.trim(), name: f.name.trim(), priceFen, minutes: f.minutes, active: f.active,
    ...(f.code.trim() ? { code: f.code.trim() } : {}), category: f.category.trim(), skillTags: f.skills }] }
}

const preview = computed(() => {
  const changes: Change[] = []
  try {
    const data = build()
    function compare(target: string, before: Entry | undefined, item: Entry, keys: string[]) {
      if (before && !props.id && props.mode !== 'advanced') throw new Error('编号已存在，请更换编号或从列表选择修改')
      for (const key of keys) {
        const next = item[key]
        const old = before?.[key]
        if (next == null || JSON.stringify(next) === JSON.stringify(old) || (old == null && next === '')) {
          // 可视化编辑仅提交差异，房间与技能按接口约定整条更新。
          if (props.mode !== 'advanced' && props.mode !== 'room' && props.mode !== 'skill') delete item[key]
          continue
        }
        changes.push({ target, key: fieldTitles[key] || key, old: before ? display(key,old) : '新增', next: display(key,next) })
      }
    }
    const st = data.store == null ? {} : record(data.store)
    if (Object.keys(st).length) compare(shop.name, shop, st, ['phone','address','status'])
    for (const s of rows(st.skillTags)) {
      const old = shop.skillTags.find(k=>k.code===s.code)
      compare('技能 · ' + s.code, old, s, ['name'])
    }
    for (const r of rows(st.rooms)) {
      const old = shop.rooms.find(room=>room.id===r.id)
      compare('房间 · ' + r.id, old, { bedIds: [], ...r }, ['name','bedIds'])
    }
    for (const p of rows(data.people)) {
      const old = people.find(staff=>staff.id===p.id)
      compare('员工 · ' + (old?.name || p.id), old, p, ['jobTitle','skills','services','roleCode'])
    }
    for (const s of rows(data.services)) {
      const old = services.find(svc=>svc.id===s.id)
      compare('项目 · ' + (old?.name || s.id), old, s, ['name','priceFen','minutes','active','code','category','skillTags'])
    }
    return { json: JSON.stringify(data), changes, issue: '' }
  } catch (e) {
    return { json: '', changes: [], issue: e instanceof SyntaxError ? '请检查 JSON 的括号、引号与逗号' : (e as Error).message }
  }
})
watch(() => preview.value.json, () => { approved.value = error.value = ''; validation.value = undefined })
async function check() {
  if (busy.value || !preview.value.json) return
  busy.value = true
  error.value = approved.value = ''
  validation.value = undefined
  const input = preview.value.json
  try {
    const result = await api(props.token, '/master-data/validate', JSON.parse(input))
    if (preview.value.json !== input) return
    validation.value = result
    if (result.valid) approved.value = input
  } catch (e) { error.value = (e as Error).message }
  finally { busy.value = false }
}
async function apply() {
  if (!props.canManage || busy.value || !approved.value || approved.value !== preview.value.json || !preview.value.changes.length) return
  busy.value = true
  error.value = ''
  try {
    const result = await api(props.token, '/master-data/import', JSON.parse(approved.value))
    emit('imported', '已导入本店资料，核对的 ' + preview.value.changes.length + ' 项差异已提交。' +
      (result.counts.unchanged ? '同值跳过 ' + result.counts.unchanged + ' 条。' : ''))
  } catch (e) { error.value = (e as Error).message }
  finally { busy.value = false }
}
</script>
<template>
  <div class="studio-block studio-stack editor">
    <div class="studio-head"><h2>{{ title }}{{ staff ? ' · ' + staff.name : '' }}</h2><button class="studio-alt" :disabled="busy" @click="emit('close')">取消</button></div>
    <div class="edit-grid">
      <fieldset class="studio-stack" :disabled="busy">
        <template v-if="mode==='advanced'">
          <label>主数据包 JSON<textarea v-model="raw" class="studio-code" rows="13" spellcheck="false"></textarea></label>
          <small>批量修改按编号合并。房间需提供完整床位清单，未填会清空该房间的绑定。权限变更须经服务端复核。</small>
        </template>
        <template v-else-if="mode==='shop'">
          <div class="studio-fields">
            <label>门店电话<input v-model="form.phone" type="tel" maxlength="30"></label>
            <label>门店状态<select v-model="form.status"><option value="active">营业</option><option value="paused">暂停</option></select></label>
          </div>
          <label>门店地址<input v-model="form.address" maxlength="200"></label>
          <small>此处可更新联系方式和门店状态。营业时间、预约间隔和床位清单只读。</small>
        </template>
        <template v-else-if="mode==='staff'">
          <label>岗位名称<input v-model="form.jobTitle" placeholder="例如 护理师" maxlength="40"></label>
          <div class="studio-stack">
            <h3>可服务项目</h3>
            <div class="studio-row">
              <button v-for="s in services" :key="s.id" class="studio-choice" :aria-pressed="form.services.includes(s.id)" @click="toggle(form.services,s.id)">{{ s.name }}{{ s.active ? '' : ' · 下架' }}</button>
              <small v-if="!services.length">暂无项目</small>
            </div>
            <small>未指定项目时，不按项目清单限制排班。实际可约时段仍由预约系统校验。</small>
          </div>
        </template>
        <template v-else>
          <div class="studio-fields">
            <label>{{ titles[mode] }}名称<input v-model="form.name" :maxlength="mode==='service'?80:60" :placeholder="mode==='service'?'例如 舒缓护理':''"></label>
            <label>{{ mode==='skill'?'技能编码':'编号' }}<input v-model="form.id" :readonly="!!id" :maxlength="mode==='service'?40:32"></label>
          </div>
          <small v-if="!id">已自动生成编号，可以修改，保存后固定。{{ mode==='skill' ? '技能编码仅支持小写字母、数字、下划线和连字符。' : '' }}</small>
          <template v-if="mode==='service'">
            <div class="studio-fields">
              <label>项目价格（元）<input v-model="form.price" inputmode="decimal" placeholder="0.00"></label>
              <label>服务时长（分钟）<input v-model.number="form.minutes" type="number" min="1" max="600" step="1"></label>
            </div>
            <div class="studio-fields">
              <label>项目分类<input v-model="form.category" maxlength="40" placeholder="选填"></label>
              <label>项目编码<input v-model="form.code" maxlength="32" placeholder="选填"></label>
            </div>
            <div class="studio-row"><span class="studio-caption">销售状态</span>
              <button v-for="state in [true,false]" :key="String(state)" :aria-pressed="form.active===state" class="studio-choice" @click="form.active=state">{{ state ? '在售' : '下架' }}</button>
            </div>
          </template>
          <template v-if="mode==='room'">
            <h3>分配现有床位</h3>
            <div class="studio-row">
              <button v-for="b in shop.beds" :key="b" :aria-pressed="form.bedIds.includes(b)" class="studio-choice" :disabled="!!bedOwner(b)" @click="toggle(form.bedIds,b)">
                {{ b }}{{ bedOwner(b) ? ' · 已分给'+bedOwner(b) : '' }}
              </button>
              <small v-if="!shop.beds.length">本店暂无床位</small>
            </div>
          </template>
        </template>
        <div v-if="mode==='staff' || mode==='service'" class="studio-stack studio-cut">
          <h3>{{ mode==='staff' ? '员工技能' : '项目所需技能' }}</h3>
          <div class="studio-row">
            <button v-for="s in shop.skillTags" :key="s.code" class="studio-choice" :aria-pressed="form.skills.includes(s.code)" @click="toggle(form.skills,s.code)">{{ s.name }}</button>
            <small v-if="!shop.skillTags.length">暂无技能。可先在「技能标签」中新增。</small>
          </div>
        </div>
      </fieldset>
      <aside class="studio-stack diff">
        <div class="studio-head"><h3>变更预览</h3><span class="studio-tag warm">{{ preview.changes.length }} 项差异</span></div>
        <p v-if="preview.issue" class="studio-muted">{{ preview.issue }}</p>
        <p v-else-if="!preview.changes.length" class="studio-muted">尚无差异，编辑后将在此对照新旧内容。</p>
        <div v-else class="diff-list">
          <div v-for="(change,i) in preview.changes" :key="i">
            <small>{{ change.target }} · {{ change.key }}</small>
            <div><span>{{ change.old }}</span><UiIcon name="arrow" :size="15"/><b>{{ change.next }}</b></div>
          </div>
        </div>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <div v-if="validation" :class="validation.valid?'result-note':'error'" role="status">
          校验{{ validation.valid ? '通过' : '未通过' }}
          <p v-for="(e,i) in validation.errors" :key="i">{{ e.field }} · {{ e.message }}</p>
          <p v-for="(w,i) in validation.warnings" :key="i">{{ w }}</p>
        </div>
        <div class="studio-row">
          <button class="studio-alt" :disabled="busy || !preview.json || (mode!=='advanced' && !preview.changes.length)" @click="check">只读校验</button>
          <button v-if="canManage" class="studio-btn" :disabled="busy || !approved || approved!==preview.json || !preview.changes.length" @click="apply">确认导入</button>
        </div>
        <small>{{ canManage ? '核对差异并校验通过后，点击确认才会写入本店。任何修改都需要重新校验。' : '当前身份仅可校验，无法导入。' }}</small>
      </aside>
    </div>
  </div>
</template>
<style scoped>
.editor.studio-block { border-color: #ceb2bc; scroll-margin-top: 20px }
.edit-grid { display: grid; grid-template-columns: minmax(0,1.4fr) minmax(285px,1fr); gap: 22px; align-items: start }
fieldset { padding: 0; margin: 0; min-width: 0; border: 0 }
input[readonly] { color: var(--muted); background: #f6f6f8 }
.diff { padding: 16px; border-radius: 13px; border: 1px solid var(--line); background: #faf9fb; min-width: 0 }
.diff-list { max-height: 320px; overflow-y: auto }
.diff-list > div { border-top: 1px solid var(--line); padding: 8px 0 }
.diff-list > div > div { display: grid; grid-template-columns: minmax(0,1fr) 15px minmax(0,1fr); align-items: center; gap: 9px; font-size: 13px; margin-top: 3px }
.diff-list b { color: var(--sage) }
@container studio (max-width: 740px) {
  .edit-grid { grid-template-columns: minmax(0,1fr) }
  .diff { padding: 12px }
}
</style>
