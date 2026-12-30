<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { api, newKey } from './api'

const props = defineProps<{ token: string; canManageAgent: boolean; canManageWorkflow: boolean }>()
const loading = ref(false), error = ref(''), notice = ref('')
const agents = ref<any[]>([]), workflows = ref<any[]>([]), runs = ref<any[]>([])
const agentForm = ref({ name: '', kind: 'reception', systemPrompt: '', actions: [] as string[] })
const ACTION_OPTIONS = [
  { code: 'reply_customer', label: '回复顾客' },
  { code: 'create_appointment_draft', label: '生成预约草稿（待确认）' },
  { code: 'send_followup_draft', label: '生成随访草稿（待确认）' },
  { code: 'record_publish', label: '记录发布（待确认）' },
  { code: 'escalate_human', label: '转人工接待' },
]
const KIND_LABELS: Record<string, string> = { reception: '接待', followup: '随访', reminder: '提醒', custom: '自定义' }
const newWf = ref({ name: '预约接待流程', nodesText: '', edgesText: '' })
const editForm = ref({ name: '', nodesText: '', edgesText: '' })
const selected = ref<any>(null)
const validation = ref<any>(null)
const runInput = ref('{"intent":"book"}')
const runResult = ref<any>(null)
const runKey = ref('')

async function load() {
  loading.value = true; error.value = ''
  try {
    const [a, w] = await Promise.all([api(props.token, '/agents'), api(props.token, '/workflows')])
    agents.value = a; workflows.value = w
    if (selected.value) selected.value = workflows.value.find((x: any) => x.id === selected.value.id) || selected.value
  } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

async function act(fn: () => Promise<void>) {
  error.value = ''; notice.value = ''
  loading.value = true
  try { await fn() } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

function toggleAction(code: string) {
  const list = agentForm.value.actions
  const i = list.indexOf(code)
  if (i >= 0) list.splice(i, 1); else list.push(code)
}

async function createAgent() { await act(async () => {
  const f = agentForm.value
  const a = await api(props.token, '/agents', { name: f.name, kind: f.kind, systemPrompt: f.systemPrompt || null, actions: f.actions.slice(), requestKey: newKey('ag') })
  notice.value = '智能体档案已创建：' + a.id + '（规则档案，不接真实模型）'
  agentForm.value = { name: '', kind: f.kind, systemPrompt: '', actions: [] }
  await load()
}) }

async function toggleAgent(a: any, active: boolean) { await act(async () => {
  await api(props.token, `/agents/${a.id}/update`, { active })
  notice.value = active ? '智能体已启用' : '智能体已停用'
  await load()
}) }

async function archiveAgent(a: any) { await act(async () => {
  await api(props.token, `/agents/${a.id}/archive`, { note: '归档' })
  notice.value = '智能体已归档'
  await load()
}) }

function fillTemplate() {
  const agent = agents.value.find((a: any) => a.status === 'active') || agents.value[0]
  const agentId = agent ? agent.id : '请先创建智能体'
  newWf.value.name = newWf.value.name || '预约接待流程'
  newWf.value.nodesText = JSON.stringify([
    { id: 't1', type: 'trigger', label: '顾客咨询触发' },
    { id: 'c1', type: 'condition', label: '是否预约意向', config: { field: 'intent', op: 'eq', value: 'book' } },
    { id: 'a1', type: 'action', label: '生成预约草稿待确认', agentId: agentId, action: 'create_appointment_draft', config: { note: '工作流建议' } },
    { id: 'r1', type: 'reply', label: '回复文案', text: '已记录您的预约意向，稍后由门店同事为您确认。' },
  ], null, 2)
  newWf.value.edgesText = JSON.stringify([
    { from: 't1', to: 'c1' },
    { from: 'c1', to: 'a1', label: 'true' },
    { from: 'c1', to: 'r1', label: 'false' },
    { from: 'a1', to: 'r1' },
  ], null, 2)
}

function parseCanvas(nodesText: string, edgesText: string) {
  let nodes: any, edges: any
  try { nodes = JSON.parse(nodesText || '[]') } catch { throw new Error('节点 JSON 格式不正确') }
  try { edges = JSON.parse(edgesText || '[]') } catch { throw new Error('连线 JSON 格式不正确') }
  if (!Array.isArray(nodes) || !Array.isArray(edges)) throw new Error('nodes 与 edges 都必须是数组')
  return { nodes: nodes, edges: edges }
}

async function fetchRuns(wid: string) {
  try { runs.value = await api(props.token, `/workflows/${wid}/runs`) } catch { runs.value = [] }
}

function selectWorkflow(w: any) {
  selected.value = w
  validation.value = null; runResult.value = null; runKey.value = ''
  editForm.value = { name: w.name, nodesText: JSON.stringify(w.nodes || [], null, 2), edgesText: JSON.stringify(w.edges || [], null, 2) }
  fetchRuns(w.id)
}

async function createWorkflow() { await act(async () => {
  const canvas = parseCanvas(newWf.value.nodesText, newWf.value.edgesText)
  const w = await api(props.token, '/workflows', { name: newWf.value.name, nodes: canvas.nodes, edges: canvas.edges, requestKey: newKey('wf') })
  notice.value = '工作流草稿已创建：' + w.id + '（请先校验再发布）'
  await load()
  selectWorkflow(w)
}) }

async function validateWorkflow() { if (!selected.value) return; await act(async () => {
  validation.value = await api(props.token, `/workflows/${selected.value.id}/validate`, {})
}) }

async function updateWorkflow() { if (!selected.value) return; await act(async () => {
  validation.value = null
  const canvas = parseCanvas(editForm.value.nodesText, editForm.value.edgesText)
  const w = await api(props.token, `/workflows/${selected.value.id}/update`, { name: editForm.value.name, nodes: canvas.nodes, edges: canvas.edges })
  notice.value = '草稿已保存（修改后回到草稿，已发布快照仍可运行）'
  await load(); selectWorkflow(w)
}) }

async function publishWorkflow() { if (!selected.value) return; await act(async () => {
  const w = await api(props.token, `/workflows/${selected.value.id}/publish`, { note: '发布当前画布' })
  notice.value = '工作流已发布 v' + w.version + '（运行只基于已发布快照）'
  await load(); selectWorkflow(w)
}) }

async function archiveWorkflow() { if (!selected.value) return; await act(async () => {
  const w = await api(props.token, `/workflows/${selected.value.id}/archive`, { note: '归档工作流' })
  notice.value = '工作流已归档'
  await load(); selectWorkflow(w)
}) }

async function runWorkflow() { if (!selected.value) return; await act(async () => {
  let input: any
  try { input = JSON.parse(runInput.value || '{}') } catch { throw new Error('运行输入 JSON 格式不正确') }
  if (typeof input !== 'object' || input === null || Array.isArray(input)) throw new Error('运行输入必须是 JSON 对象')
  const key = runKey.value || newKey('run')
  const result = await api(props.token, `/workflows/${selected.value.id}/runs`, { input: input, requestKey: key })
  runKey.value = ''
  runResult.value = result
  notice.value = '已生成确定性运行轨迹：步骤 ' + (result.steps || []).length + ' 步，待确认动作 ' + (result.pendingActions || []).length + ' 项（未执行任何写操作，不外发）'
  await load(); fetchRuns(selected.value.id)
}) }

onMounted(load)
</script>

<template>
  <section class="agent-page">
    <div class="page-heading">
      <span class="eyebrow">P5 · 智能体与工作流画布</span>
      <h1>智能体与工作流</h1>
      <p>规则/模板型智能体与确定性工作流运行：不调用真实模型、不执行写操作、不自动外发，只产出步骤轨迹与待人工确认动作清单。</p>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>

    <div class="panel block">
      <div class="panel-title"><h2>智能体档案</h2><span class="subtle">{{ canManageAgent ? '店长可创建与维护，前台只读' : '当前身份只读' }}</span><button class="text-button" :disabled="loading" @click="load">刷新</button></div>
      <template v-if="canManageAgent">
        <div class="form-grid">
          <label>名称<input v-model="agentForm.name" maxlength="80" placeholder="例如：接待智能体"></label>
          <label>类型<select v-model="agentForm.kind"><option v-for="(label, key) in KIND_LABELS" :key="key" :value="key">{{ label }}</option></select></label>
          <label>角色设定（仅作展示与模板引用）<input v-model="agentForm.systemPrompt" maxlength="500"></label>
        </div>
        <p class="subtle" style="margin-bottom:6px">动作白名单（可多选，仅作为待确认动作名，不会自动执行）：</p>
        <div class="chip-row">
          <button v-for="opt in ACTION_OPTIONS" :key="opt.code" type="button" class="chip-btn" :class="{ on: agentForm.actions.includes(opt.code) }" :disabled="loading" @click="toggleAction(opt.code)">{{ opt.label }} <code>{{ opt.code }}</code></button>
        </div>
        <button :disabled="loading || !agentForm.name.trim()" @click="createAgent">创建智能体档案</button>
      </template>
      <div class="table-wrap" style="margin-top:12px"><table>
        <thead><tr><th>编号</th><th>名称</th><th>类型</th><th>动作白名单</th><th>角色设定</th><th>状态</th><th>版本</th><th>操作</th></tr></thead>
        <tbody><tr v-for="a in agents" :key="a.id">
          <td><code>{{ a.id }}</code></td>
          <td><b>{{ a.name }}</b></td>
          <td>{{ KIND_LABELS[a.kind] || a.kind }}</td>
          <td><small>{{ (a.actions || []).join('、') || '—' }}</small></td>
          <td><small>{{ a.systemPrompt || '—' }}</small></td>
          <td><span class="status-tag">{{ a.status }}</span></td>
          <td>{{ a.revision }}</td>
          <td>
            <template v-if="canManageAgent && a.status !== 'archived'">
              <button class="secondary" type="button" :disabled="loading" @click="toggleAgent(a, a.status !== 'active')">{{ a.status === 'active' ? '停用' : '启用' }}</button>
              <button class="secondary" type="button" :disabled="loading" @click="archiveAgent(a)">归档</button>
            </template>
            <span v-else class="subtle">—</span>
          </td>
        </tr></tbody>
      </table></div>
      <p v-if="!agents.length" class="subtle">还没有智能体档案。</p>
    </div>

    <div class="panel block">
      <div class="panel-title"><h2>工作流画布</h2><span class="subtle">节点 trigger / condition / action / reply；校验重复 ID、动作白名单、从触发器可达与环检测</span></div>
      <template v-if="canManageWorkflow">
        <div class="form-grid">
          <label>工作流名称<input v-model="newWf.name" maxlength="80"></label>
          <div class="btn-cell"><button class="secondary" type="button" :disabled="loading" @click="fillTemplate">填入示例画布</button></div>
        </div>
        <div class="two-col">
          <label>节点 JSON（nodes）<textarea v-model="newWf.nodesText" rows="9" spellcheck="false" style="font-family:monospace"></textarea></label>
          <label>连线 JSON（edges，使用 from / to / label）<textarea v-model="newWf.edgesText" rows="9" spellcheck="false" style="font-family:monospace"></textarea></label>
        </div>
        <button :disabled="loading || !newWf.name.trim()" @click="createWorkflow">新建工作流草稿</button>
      </template>
      <div class="table-wrap" style="margin-top:12px"><table>
        <thead><tr><th>编号</th><th>名称</th><th>状态</th><th>版本</th><th>已发布版本</th><th>节点数</th><th>操作</th></tr></thead>
        <tbody><tr v-for="w in workflows" :key="w.id" :class="{ selected: selected && selected.id === w.id }" @click="selectWorkflow(w)">
          <td><code>{{ w.id }}</code></td>
          <td><b>{{ w.name }}</b></td>
          <td><span class="status-tag">{{ w.status }}</span></td>
          <td>{{ w.version }}</td>
          <td>{{ w.published ? 'v' + w.publishedVersion : '—' }}</td>
          <td>{{ (w.nodes || []).length }}</td>
          <td><button class="secondary" type="button" :disabled="loading" @click.stop="selectWorkflow(w)">打开</button></td>
        </tr></tbody>
      </table></div>
      <p v-if="!workflows.length" class="subtle">还没有工作流。可先「填入示例画布」再新建。</p>
    </div>

    <div v-if="selected" class="panel block">
      <div class="panel-title"><h2>编辑与运行：{{ selected.name }}</h2><span class="subtle">{{ selected.id }} · 状态 {{ selected.status }} · 当前版本 v{{ selected.version }} · 已发布 {{ selected.published ? 'v' + selected.publishedVersion : '未发布' }}</span></div>
      <template v-if="canManageWorkflow">
        <label>名称<input v-model="editForm.name" maxlength="80"></label>
        <div class="two-col">
          <label>节点 JSON<textarea v-model="editForm.nodesText" rows="9" spellcheck="false" style="font-family:monospace"></textarea></label>
          <label>连线 JSON<textarea v-model="editForm.edgesText" rows="9" spellcheck="false" style="font-family:monospace"></textarea></label>
        </div>
        <div class="button-row">
          <button class="secondary" type="button" :disabled="loading" @click="validateWorkflow">校验画布</button>
          <button class="secondary" type="button" :disabled="loading" @click="updateWorkflow">保存草稿</button>
          <button type="button" :disabled="loading || selected.status === 'archived'" @click="publishWorkflow">发布当前画布</button>
          <button class="secondary" type="button" :disabled="loading || selected.status === 'archived'" @click="archiveWorkflow">归档</button>
        </div>
        <template v-if="validation">
          <p class="result-note">校验{{ validation.valid ? '通过' : '未通过' }} · 错误 {{ (validation.errors || []).length }} 项 · 提示 {{ (validation.warnings || []).length }} 项</p>
          <div v-if="!validation.valid" class="error"><p v-for="(e, i) in (validation.errors || [])" :key="i">{{ e.field }}：{{ e.message }}</p></div>
          <p v-for="(w, i) in (validation.warnings || [])" :key="'w' + i" class="subtle">{{ w.message || w }}</p>
        </template>
        <div class="run-box">
          <h3>确定性运行（stub，不写业务表、不外发）</h3>
          <label>输入 JSON（条件节点按字段判定；例如 intent 为 book 命中预约意向分支）<textarea v-model="runInput" rows="3" spellcheck="false" style="font-family:monospace"></textarea></label>
          <button :disabled="loading || selected.status === 'archived'" @click="runWorkflow">运行工作流</button>
          <p class="subtle">运行只基于最近一次发布的快照；未发布、智能体停用或动作越界会被服务端拒绝（409）。</p>
          <template v-if="runResult">
            <p class="result-note">运行 {{ runResult.id }} · 版本 v{{ runResult.workflowVersion }} · 状态 {{ runResult.status }}</p>
            <div class="two-col">
              <div>
                <h4>步骤轨迹</h4>
                <div v-for="(s, i) in (runResult.steps || [])" :key="i" class="simple-row">
                  <b>{{ s.nodeId }} · {{ s.type }} · {{ s.outcome }}</b>
                  <small>{{ s.label || '' }}<span v-if="s.type === 'condition'">（{{ s.field }} {{ s.op }} {{ s.expected }} → 实际 {{ s.actual }}）</span></small>
                </div>
              </div>
              <div>
                <h4>待人工确认动作（不会自动执行）</h4>
                <div v-for="(a, i) in (runResult.pendingActions || [])" :key="'pa' + i" class="simple-row">
                  <b>{{ a.action }}（{{ a.agentName || a.agentId }}）</b>
                  <small>{{ a.status }} · {{ JSON.stringify(a.params) }}</small>
                </div>
                <p v-if="!(runResult.pendingActions || []).length" class="subtle">本次运行没有待确认动作。</p>
                <h4>回复输出</h4>
                <div v-for="(o, i) in (runResult.outputs || [])" :key="'o' + i" class="simple-row"><small>{{ o.text }}</small></div>
                <p v-if="!(runResult.outputs || []).length" class="subtle">本次运行没有回复输出。</p>
              </div>
            </div>
          </template>
        </div>
      </template>
      <p v-else class="subtle">当前身份只读，可查看画布内容与运行记录。</p>
      <template v-if="!canManageWorkflow">
        <div class="two-col">
          <label>节点 JSON（只读）<textarea v-model="editForm.nodesText" rows="9" spellcheck="false" style="font-family:monospace" disabled></textarea></label>
          <label>连线 JSON（只读）<textarea v-model="editForm.edgesText" rows="9" spellcheck="false" style="font-family:monospace" disabled></textarea></label>
        </div>
      </template>
      <h3 style="margin:16px 0 6px">运行记录（{{ runs.length }}）</h3>
      <div class="table-wrap"><table>
        <thead><tr><th>运行号</th><th>版本</th><th>步骤</th><th>待确认动作</th><th>状态</th><th>时间</th></tr></thead>
        <tbody><tr v-for="r in runs" :key="r.id" @click="runResult = r">
          <td><code>{{ r.id }}</code></td>
          <td>v{{ r.workflowVersion }}</td>
          <td>{{ (r.steps || []).length }}</td>
          <td>{{ (r.pendingActions || []).length }}</td>
          <td><span class="status-tag">{{ r.status }}</span></td>
          <td>{{ (r.createdAt || '').slice(0, 19).replace('T', ' ') }}</td>
        </tr></tbody>
      </table></div>
      <p v-if="!runs.length" class="subtle">还没有运行记录。</p>
    </div>
  </section>
</template>

<style scoped>
.agent-page{display:grid;gap:16px}.block{padding:18px}.two-col{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px}.two-col label{margin-bottom:0}.form-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;align-items:end}.btn-cell{margin-bottom:19px}.chip-row{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}.chip-btn{background:#FBF3EF;color:#8a5a4e;border:1px solid #ead8d2;border-radius:999px;padding:6px 10px;font-size:12px}.chip-btn.on{background:#C25B6B;color:#fff;border-color:var(--color-cta)}.chip-btn code{background:rgba(255,255,255,.35);color:inherit}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:9px 7px;border-bottom:1px solid #f0e9e5;vertical-align:top}th{color:var(--color-muted);font-size:12px;font-weight:600;white-space:nowrap}code{font-size:12px;color:#A8434F;background:#FBF0EE;padding:1px 5px;border-radius:5px;overflow-wrap:anywhere}tbody tr{cursor:pointer}tbody tr.selected{background:#FBF3EF}.button-row{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:10px}.simple-row{padding:8px 0;border-bottom:1px solid #f5eeea}.simple-row small{display:block;margin-top:3px;line-height:1.7;overflow-wrap:anywhere}.run-box{margin-top:16px;padding-top:14px;border-top:1px dashed #ead8d2}.run-box h3{font-size:15px;margin-bottom:8px}h4{font-size:13px;margin:10px 0 4px;color:#6d5b55}@media(max-width:950px){.two-col{grid-template-columns:1fr}.form-grid{grid-template-columns:1fr}}
</style>
