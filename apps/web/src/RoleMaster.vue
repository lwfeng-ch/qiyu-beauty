<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { api } from './api'

const props = defineProps<{ token: string; canManage: boolean }>()
const loading = ref(false), error = ref(''), notice = ref('')
const roles = ref<any[]>([]), store = ref<any>(null), people = ref<any[]>([])
const services = ref<any[]>([]), rooms = ref<any>(null), skills = ref<any[]>([])
const bundleText = ref(JSON.stringify({
  store: { phone: '', address: '', skillTags: [], rooms: [] },
  people: [],
  services: [],
}, null, 2))
const validation = ref<any>(null), importResult = ref<any>(null)

async function load() {
  loading.value = true; error.value = ''
  try {
    const [r, st, p, s, rm, sk] = await Promise.all([
      api(props.token, '/master-data/role-mappings'),
      api(props.token, '/master-data/store'),
      api(props.token, '/master-data/people'),
      api(props.token, '/master-data/services'),
      api(props.token, '/master-data/rooms'),
      api(props.token, '/master-data/skills'),
    ])
    roles.value = r; store.value = st; people.value = p; services.value = s; rooms.value = rm; skills.value = sk
  } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

async function parseBundle() {
  try { return JSON.parse(bundleText.value) } catch { throw new Error('JSON 格式不正确，请检查引号与逗号') }
}

async function runValidate() {
  error.value = ''; notice.value = ''; validation.value = null
  try { validation.value = await api(props.token, '/master-data/validate', await parseBundle()) }
  catch (e: any) { error.value = e.message }
}

async function runImport() {
  if (!props.canManage) return
  error.value = ''; notice.value = ''; validation.value = null; importResult.value = null
  try {
    importResult.value = await api(props.token, '/master-data/import', await parseBundle())
    notice.value = '主数据导入完成：' + JSON.stringify(importResult.value.counts)
    await load()
  } catch (e: any) { error.value = e.message }
}

onMounted(load)
</script>

<template>
  <section class="master-page">
    <div class="page-heading">
      <span class="eyebrow">P1 · 角色映射与门店主数据</span>
      <h1>角色与主数据</h1>
      <p>统一角色权限点与门店、人员、项目、房间床位、技能标签主数据；导入同值跳过、变化更新，校验失败整单回滚。</p>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>

    <div class="metric-grid">
      <article class="metric-card panel"><span class="metric-heading">门店</span><strong style="font-size:20px">{{ store?.name || '—' }}</strong><span class="subtle">{{ store?.opens }} - {{ store?.closes }} · 步长 {{ store?.step }} 分钟</span></article>
      <article class="metric-card panel"><span class="metric-heading">床位 / 房间</span><strong>{{ (store?.beds || []).length }}<small>{{ (store?.rooms || []).length }} 间房</small></strong><span class="subtle">{{ (store?.beds || []).join('、') || '未配置床位' }}</span></article>
      <article class="metric-card panel"><span class="metric-heading">员工档案</span><strong>{{ people.length }}<small>人</small></strong><span class="subtle">店长 / 前台 / 美容师</span></article>
      <article class="metric-card panel"><span class="metric-heading">在售项目 / 技能</span><strong>{{ services.length }}<small>{{ skills.length }} 项技能</small></strong><span class="subtle">项目目录来自本店资料</span></article>
    </div>

    <div class="panel block">
      <div class="panel-title"><h2>角色映射与权限点</h2><button class="text-button" :disabled="loading" @click="load">刷新</button></div>
      <div class="table-wrap"><table>
        <thead><tr><th>角色编码</th><th>名称</th><th>目标角色</th><th>权限点</th><th>状态</th></tr></thead>
        <tbody><tr v-for="r in roles" :key="r.id">
          <td><code>{{ r.id }}</code></td><td>{{ r.name }}</td><td>{{ r.targetRole }}</td>
          <td class="perms">{{ (r.permissions || []).join(' · ') }}</td>
          <td><span class="status-tag">{{ r.active ? '启用' : '停用' }}</span></td>
        </tr></tbody>
      </table></div>
    </div>

    <div class="panel block">
      <div class="panel-title"><h2>门店与人员</h2><span class="subtle">{{ store?.phone || '未登记电话' }} · {{ store?.address || '未登记地址' }}</span></div>
      <div class="table-wrap"><table>
        <thead><tr><th>编号</th><th>姓名</th><th>角色</th><th>映射</th><th>岗位</th><th>技能</th><th>可服务项目</th><th>状态</th></tr></thead>
        <tbody><tr v-for="p in people" :key="p.id">
          <td><code>{{ p.id }}</code></td><td>{{ p.name }}</td><td>{{ p.role }}</td><td>{{ p.roleCode }}</td>
          <td>{{ p.jobTitle || '—' }}</td><td>{{ (p.skills || []).join('、') || '—' }}</td><td>{{ (p.services || []).join('、') || '—' }}</td>
          <td><span class="status-tag">{{ p.active ? '启用' : '停用' }}</span></td>
        </tr></tbody>
      </table></div>
    </div>

    <div class="two-col">
      <div class="panel block">
        <div class="panel-title"><h2>项目与房间床位</h2></div>
        <div class="chip-row"><span v-for="b in rooms?.beds || []" :key="b" class="chip">床位 {{ b }}</span><span v-if="!(rooms?.beds || []).length" class="subtle">未配置床位</span></div>
        <div v-for="r in rooms?.rooms || []" :key="r.id" class="simple-row"><b>{{ r.name }}</b><small>{{ r.id }} · 床位 {{ (r.bedIds || []).join('、') || '未绑定' }}</small></div>
        <p v-if="!(rooms?.rooms || []).length" class="subtle">还没有登记房间。</p>
        <div class="table-wrap" style="margin-top:14px"><table>
          <thead><tr><th>项目编号</th><th>名称</th><th>价格</th><th>时长</th><th>类别</th><th>编码</th><th>技能标签</th></tr></thead>
          <tbody><tr v-for="s in services" :key="s.id">
            <td><code>{{ s.id }}</code></td><td>{{ s.name }}</td><td>¥{{ ((s.priceFen || 0) / 100).toFixed(2) }}</td><td>{{ s.minutes }} 分钟</td>
            <td>{{ s.category || '—' }}</td><td>{{ s.code || '—' }}</td><td>{{ (s.skillTags || []).join('、') || '—' }}</td>
          </tr></tbody>
        </table></div>
      </div>
      <div class="panel block">
        <div class="panel-title"><h2>技能标签</h2></div>
        <div class="chip-row"><span v-for="k in skills" :key="k.code" class="chip">{{ k.name }} <code>{{ k.code }}</code></span><span v-if="!skills.length" class="subtle">未配置技能标签</span></div>
      </div>
    </div>

    <div class="panel block">
      <div class="panel-title"><h2>主数据校验与导入</h2><span class="subtle">{{ canManage ? '仅店长可导入' : '当前身份只读' }}</span></div>
      <label>主数据包 JSON<textarea v-model="bundleText" rows="14" spellcheck="false" style="font-family:monospace"></textarea></label>
      <div class="button-row"><button :disabled="loading" @click="runValidate">只读校验</button><button class="secondary" :disabled="!canManage || loading" @click="runImport">幂等导入</button></div>
      <p v-if="validation" class="result-note">校验 {{ validation.valid ? '通过' : '未通过' }} · 错误 {{ validation.errors?.length || 0 }} 项 · 提示 {{ validation.warnings?.length || 0 }} 项</p>
      <div v-if="validation && !validation.valid" class="error"><p v-for="(x, i) in validation.errors" :key="i">{{ x.field }}：{{ x.message }}</p></div>
    </div>
  </section>
</template>

<style scoped>
.block{margin-bottom:18px}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:10px 8px;border-bottom:1px solid #f0e9e5;vertical-align:top}th{color:var(--color-muted);font-size:12px;font-weight:600;white-space:nowrap}code{font-size:12px;color:#A8434F;background:#FBF0EE;padding:1px 5px;border-radius:5px;overflow-wrap:anywhere}.perms{min-width:260px;line-height:1.8;font-size:12px;color:#6d5b55}.two-col{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:18px}.chip-row{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}.chip{background:#FBF0EE;color:#A8434F;border-radius:999px;padding:5px 10px;font-size:12px}.simple-row{padding:9px 0;border-bottom:1px solid #f5eeea}.simple-row small{display:block;margin-top:3px}.button-row{display:flex;gap:10px;flex-wrap:wrap}@media(max-width:950px){.two-col{grid-template-columns:1fr}}
</style>
